# Functional Feature Catalog

**Target Audience:** Technical Panel, Developers, QA.

This document catalogs every functional capability implemented in `local_transcript_studio` (`v0.1.0`), including inputs, outputs, workflow rules, and edge-case behavior.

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
- **OOM Adaptive Splitting:**
  - Catches exceptions containing `'out of memory'`, `'memory allocation'`, `'metal error'`, or `'insufficient memory'`.
  - Unloads the model, runs `gc.collect()` and `mlx.core.clear_cache()`, and recursively splits the chunk in half down to a `15s` minimum core duration.

---

## 6. Attribution, Flagging & Verification (`verify` stage)

- **Word-Level Speaker Attribution (`studio/logic.py:annotate`):**
  - For each word (or segment if no word timestamps exist), finds the `exclusive` diarization speaker with maximum temporal overlap.
  - Consecutive words with different speakers split the segment into separate turns.
  - Marks `speaker_uncertain` if `< 50%` of the interval is covered by the winning speaker, or if the runner-up speaker has `>= 50%` of the winner's overlap.
- **Simultaneous Overlap Detection:**
  - Checks `regular` diarization tracks for pairs of distinct speakers whose intervals simultaneously overlap with the turn (`min(z.end, t.end, u.end) > max(z.start, t.start, u.start)`), populating `overlap_speakers` and adding the `overlap` flag.
- **Quality Flags:**
  - `speaker_uncertain`, `overlap`, `chunk_boundary_review`, `recognition_uncertain` (`avg_logprob < -0.8` or `compression_ratio > 2.4`), `low_word_probability` (any word `< 0.45`), `coarse_timing` (`timing == 'chunk'`), `moss_unparsed_speaker`, `model_no_timestamps`, `integrated_speaker_disagreement` (MOSS chunk speaker mapped to global diarization disagrees with attributed speaker), `no_vad_overlap`, `secondary_disagreement` (`maximum` mode similarity `< 0.85`).
- **Uncovered Speech Detection:**
  - `uncovered(speech, rows, minimum=1.5)` finds VAD speech intervals `>= 1.5s` with no transcript coverage (`speech_without_text`).
- **Verification Modes:**
  - `fast`: No verification model run.
  - `balanced`: Re-transcribes turns with critical flags (`recognition_uncertain`, `low_word_probability`, `no_vad_overlap`, `speaker_uncertain`, `integrated_speaker_disagreement`) plus uncovered speech gaps.
  - `accuracy` (default): Re-transcribes **any** flagged turn plus uncovered speech gaps, in `<= 25s` local clips (`±0.35s` padding), optionally denoised (`--denoise-verify` using FFmpeg `afftdn=nf=-25`).
  - `maximum`: Runs a complete second ASR pass with `--verify-backend` (must differ from `--backend`), compares temporally overlapping text via `SequenceMatcher` ratio (`< 0.85` flags `secondary_disagreement`), and records alternatives without overwriting primary text.

---

## 7. Optional Supplemental Analysis Stages

All optional stages skip gracefully with explicit status in `quality_report.json` (`disabled`, `no_speech`, `model_not_prepared`, `failed`, or `done`):

| Stage | `--analysis` | Model / Library | Behavior & Guardrails |
| :--- | :--- | :--- | :--- |
| `prosody` | `acoustic`, `full` | `praat-parselmouth` | Computes `rms_dbfs`, `pitch_median_hz` (60–500 Hz), and `words_per_second` for non-overlapping, speaker-certain turns `>= 0.25s` (capped at 30s). Flags relative cues only if speaker has `>= 5` valid turns (`±6 dB` RMS, `±35%` pitch/rate vs. speaker median). |
| `events` | `acoustic`, `full` | `yamnet` (TFHub) | 0.96s frames / 0.48s hops in 30s audio windows; detects 14 sound classes (e.g., `Laughter`, `Sigh`, `Cough`, `Applause`, `Music`) at score `>= 0.35`. Merges consecutive identical events within `0.12s`. Always attributed to `UNKNOWN`. |
| `emotion` | `full` | `emotion2vec_plus_base` (FunASR, CPU) | Runs on non-overlapping, speaker-certain turns between `1.5s` and `30s`. Sets `possible_expression` only if top score `>= 0.65` and margin over second-best `>= 0.20`. |
| `context` | `full` | `Qwen3-4B-Instruct-2507-4bit` (`mlx-lm`) | Processes turns in batches of 20. Requests JSON-only `cleaned` text and `observations` citing turn IDs. Validates IDs against the batch; malformed JSON sets `parse_error: true` without crashing. |

---

## 8. Exports & Interactive Review (`studio/exporters.py`, `app.py`)

- **Generated Files:** `transcript.verbatim.txt`, `transcript.cleaned.txt`, `transcript.enriched.txt`, `transcript.srt`, `transcript.vtt`, `transcript.html`, `transcript.json`, `raw_primary.json`, `speakers.rttm`, `acoustic_events.json`, `conversation_analysis.md`, `quality_report.json`.
- **Manual Review (`app.py`):**
  - Loads `transcript.json` + `transcript.enriched.txt` (pre-populating any existing `manual_corrections.json`).
  - Validates that every turn ID is present, unique, and string-typed before saving `manual_corrections.json` and `transcript.corrected.txt`. Raw transcripts remain untouched.
