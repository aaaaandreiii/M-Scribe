# Functional Feature Catalog

**Target Audience:** Technical Panel, Developers, QA.

This document catalogs every functional capability implemented in `local_transcript_studio` (`v0.2.0`), including inputs, outputs, workflow rules, and edge-case behavior.

---

## 1. Model Preparation (`setup_models.py`)

- **Purpose:** Online-only setup script to download and pin model revisions to `models/<name>/`.
- **Supported Model Keys:**
  - `whisper`: `mlx-community/whisper-large-v3-mlx`
  - `turbo`: `mlx-community/whisper-large-v3-turbo`
  - `moss`: `kuotient/MOSS-Transcribe-Diarize-MLX-8bit`
  - `qwen`: `mlx-community/Qwen3-ASR-1.7B-8bit`
  - `diar`: `pyannote/speaker-diarization-community-1`
  - `llm`: `mlx-community/Qwen3-4B-Instruct-2507-4bit`
  - `emotion`: `emotion2vec/emotion2vec_plus_base`
  - `yamnet`: `https://tfhub.dev/google/yamnet/1` (via `tensorflow_hub`)
  - `all`: Resolves all keys above.
- **Behavior & Edge Cases:**
  - Reads `HF_TOKEN` or `HUGGINGFACE_TOKEN` from environment for gated Hugging Face repos (`pyannote`).
  - Queries `HfApi().model_info(repo).sha` and calls `snapshot_download(..., revision=rev)` to pin the exact commit hash.
  - Writes `.studio-model.json` (`{"repo": ..., "revision": ...}`) inside each model folder.
  - Skips already-prepared models unless `--refresh` is passed (which unlinks the marker and re-downloads).
  - Accepts **no recording paths** (strictly separated from transcription).

---

## 2. Audio Ingestion & Preprocessing (`studio/pipeline.py`, `studio/common.py`)

- **Supported Batch Extensions:** `.m4a`, `.wav`, `.mp3`, `.mp4`, `.mov`, `.mkv`, `.flac`, `.ogg`, `.aac`, `.webm`, `.m4v`.
- **Input Validation:**
  - Accepts either a single regular local file or `--batch DIRECTORY` (mutually exclusive).
  - Computes SHA-256 `fingerprint(source)` to create a deterministic job directory: `<output>/<stem>-<sha256[:12]>/`.
  - Acquires an exclusive non-blocking file lock (`.job.lock` via `fcntl.flock(LOCK_EX | LOCK_NB)`) to prevent concurrent writes to the same job directory.
- **FFmpeg Extraction:**
  - Runs `ffmpeg -nostdin -hide_banner -loglevel error -y -protocol_whitelist file,pipe -i <source> -map 0:a:0 -vn -ac 1 -ar 16000 -c:a pcm_s16le audio.tmp.wav`, then atomically renames to `audio.wav`.
  - **Edge Case:** Only the first audio stream (`0:a:0`) is extracted and mixed to mono 16 kHz PCM; multi-track Zoom recordings are not ingested as separate tracks.
  - **Edge Case:** Raises `RuntimeError('Audio stream is empty')` if `duration(audio.wav) <= 0`.

---

## 3. Voice Activity Detection (`vad` stage)

- **Digital Silence Fast Path:** Streams `audio.wav` in 30-second blocks; if all PCM frames are zero, immediately returns `[]` without loading PyTorch or Silero VAD.
- **Silero VAD Inference:**
  - Loads `silero-vad` with `onnx=True`.
  - Processes 300-second windows with 2-second context overlap (`[start-2, start+302]`), clamping results to `[start, start+300]`.
  - Parameters: `sampling_rate=16000`, `threshold=vad_threshold` (default `0.35`, valid `(0, 1)`), `min_speech_duration_ms=150`, `min_silence_duration_ms=250`, `speech_pad_ms=120`.
  - Merges adjacent speech regions separated by `<= 0.12s`.

---

## 4. Speaker Diarization (`diar` stage)

- **Empty Speech Fast Path:** If VAD returns `[]`, returns `{"regular": [], "exclusive": [], "speaker_count": 0}`.
- **Pyannote Community-1:**
  - Runs `Pipeline.from_pretrained(model_path('diar'))` on the full `audio.wav` to maintain global speaker clusters.
  - Device selection: `cpu` (default) or `mps` (raises `RuntimeError` if `torch.backends.mps.is_available()` is false).
  - Hard speaker bounds: `--min-speakers` and `--max-speakers` (must be `>= 1` and `min <= max` if provided).
  - Extracts both `regular` (`speaker_diarization`, allows overlaps) and `exclusive` (`exclusive_speaker_diarization`) timelines.
  - Normalizes speaker labels chronologically to `SPEAKER_01`, `SPEAKER_02`, etc.

---

## 5. Chunked ASR & Adaptive OOM Recovery (`asr` stage)

- **Chunking (`studio/logic.py:chunks`):**
  - Target chunk size: `min(chunk_seconds, engine_cap)` where `engine_cap` is `30s` for `qwen`, `120s` for `moss`, `300s` for `whisper`/`turbo`.
  - Padding: `0s` for `qwen`, otherwise `min(padding, target * 0.15)` (default `padding=5s`).
  - Seeks silence gaps `>= 0.35s` within `min(15, target * 0.2)` seconds of the ideal boundary to split cleanly between utterances.
  - Skips chunks whose `[core_start, core_end]` does not intersect any VAD speech region.
- **Language & Hotwords:**
  - `--language`: `taglish` (default; auto-detect for Whisper/Qwen), `auto`, `tl`, `en`.
  - `--whisper-tagalog`: Forces `language='tl'` on Whisper/Turbo when `--language taglish`.
  - `--hotwords`: Comma-separated string passed as `hotwords` list to MOSS, or raw `initial_prompt` to Whisper/Turbo.
- **Word & Segment Ownership (`studio/logic.py:own`):**
  - Words are owned by a chunk if their midpoint `(start + end) / 2` falls in `[core_start, core_end)`.
  - Segments without word timestamps are owned if their segment midpoint falls in `[core_start, core_end)`; if the segment extends outside `[core_start, core_end]`, it receives the `chunk_boundary_review` flag.
- **OOM Adaptive Splitting & Progress:**
  - Catches exceptions containing `'out of memory'`, `'memory allocation'`, `'metal error'`, or `'insufficient memory'`.
  - Unloads the model, runs `gc.collect()` and `mlx.core.clear_cache()`, and recursively splits the chunk in half down to a `15s` minimum core duration.
  - Emits `Progress <completed>/<total>` after each completed chunk.

---

## 6. Attribution, Flagging & Verification (`verify` stage)

- **Word-Level Speaker Attribution (`studio/logic.py:annotate`):**
  - For each word (or segment if no word timestamps exist), finds the `exclusive` diarization speaker with maximum temporal overlap.
  - Consecutive words with different speakers split the segment into separate turns.
  - Marks `speaker_uncertain` if `< 50%` of the interval is covered by the winning speaker, or if the runner-up speaker has `>= 50%` of the winner's overlap.
- **Simultaneous Overlap Detection:**
  - Checks `regular` diarization tracks for pairs of distinct speakers whose intervals simultaneously overlap with the turn (`min(z.end, t.end, u.end) > max(z.start, t.start, u.start)`), populating `overlap_speakers` and adding the `overlap` flag.
- **Quality Flags:**
  - `speaker_uncertain`, `overlap`, `chunk_boundary_review`, `recognition_uncertain` (`avg_logprob < -0.8` or `compression_ratio > 2.4`), `low_word_probability` (any word `< 0.45`), `coarse_timing` (`timing == 'chunk'`), `moss_unparsed_speaker`, `model_no_timestamps`, `integrated_speaker_disagreement`, `no_vad_overlap`, `secondary_disagreement`.
- **Verification Modes & Checkpoint Validation:**
  - `fast`: No verification model run.
  - `balanced`: Re-transcribes turns with critical flags plus uncovered speech gaps (`>= 1.5s`).
  - `accuracy` (default): Re-transcribes **any** flagged turn plus uncovered speech gaps, in `<= 25s` local clips (`±0.35s` padding), optionally denoised (`--denoise-verify` using FFmpeg `afftdn=nf=-25`).
  - `maximum`: Runs a complete second ASR pass with `--verify-backend` (must differ from `--backend`), compares temporally overlapping text via `SequenceMatcher` ratio (`< 0.85` flags `secondary_disagreement`), and records alternatives without overwriting primary text.
  - **v0.2.0 Hardening:** Validates cached verification items (`turn_id`, `start`, `end`, `text` type) and quarantines malformed items as `.invalid-<ns>`. Calls `mlx.core.clear_cache()` (best effort) after each completed verification clip.

---

## 7. Checkpoint Validation, Early Publish & Optional Analysis

- **Stage Checkpoint Validation (`studio/pipeline.py`):** Verifies cached `result.json` shape (`dict` for `diar`/`verify`/`asr-*`, `list` for others) and quarantines corrupt files as `result.invalid-<ns>.json` before recomputing. Stage signature remains pinned to `'0.1.0'` for backward-compatible resume.
- **Parent-Exit Watcher (`studio/worker.py`):** Workers monitor `os.getppid()` and send `SIGTERM` to themselves if the parent process exits unexpectedly.
- **Early Core Transcript:** When `transcript.json` does not already exist in the job folder, `pipeline.py` exports the core transcript immediately after `verify` (`Core transcript ready`) before running optional analysis stages.
- **Optional Stages:** All skip gracefully with explicit status in `quality_report.json` (`disabled`, `no_speech`, `model_not_prepared`, `failed`, or `done`):
  - `prosody` (`praat-parselmouth`): Relative `rms_dbfs`, `pitch_median_hz`, `words_per_second` for speakers with `>= 5` valid turns.
  - `events` (`yamnet`): 14 non-speech sound classes at score `>= 0.35`, always attributed to `UNKNOWN`.
  - `emotion` (`emotion2vec_plus_base`, CPU): `possible_expression` on certain, non-overlapping turns `1.5s`–`30s` when top score `>= 0.65` and margin `>= 0.20`.
  - `context` (`Qwen3-4B-Instruct-2507-4bit`, `mlx-lm`): 20-turn batches outputting JSON `cleaned` text and `observations` citing turn IDs.

---

## 8. Durable Supervisor & Local Web Studio (`studio/supervisor.py`, `app.py`, `web/`)

- **Job Supervisor (`studio/supervisor.py`):**
  - Owns a single active recording job in `.studio-state/job.json` independently of browser tabs.
  - Persists state transitions (`idle`, `starting`, `running`, `pausing`, `paused`, `completed`, `failed`, `interrupted`), `stage`, and `completed`/`total` progress.
  - **Bounded Crash Retry:** Automatically retries once (`attempt=1`) if a worker exits with explicit signal `-9`, `-11`, or `-6` (`failed (exit -(?:9|11|6))`).
  - **Pause/Resume:** Sends `SIGINT` to the child `transcribe.py` process group and resumes cleanly from saved checkpoints.
- **Local Web UI (`app.py` + `web/`):**
  - Standard-library `ThreadingHTTPServer` bound to `127.0.0.1:7860` (no Gradio).
  - Supports browser file upload (up to `20 GiB` into `.studio-state/recordings/<hex>/`) or direct local file path entry (avoids copying; recommended for resuming legacy jobs).
  - Paginated transcript reader (`80` turns/page), text search, speaker filter, review-flag filter, byte-range `audio.wav` playback (`Accept-Ranges: bytes`), and per-passage auto-save with optimistic concurrency (`previous` check) & undo.
  - Exports all original machine files plus on-the-fly `transcript.corrected.txt` merged from `manual_corrections.json`.
