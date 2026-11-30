# Local Transcript Studio — 0.1.0 (implementation preview)

Accuracy-first local Taglish transcription for Apple Silicon M4, 16 GB unified memory, 1–3 hour recordings and typically 4–6 speakers. This is a separate project; the original `ffmpeg_to_transcript.py` is not modified. The source code is implemented, but the actual model inference path is **not yet validated on macOS/Metal**. Do not use its output as a verified transcript until you complete the benchmark and listening checks below.

## 1. Installation on your Mac

Use native Apple Silicon Python (not Rosetta). Python 3.12 is the proposed starting point; dependencies are not a verified lockfile yet. If you already have compatible FFmpeg and Python, skip installing them. With Homebrew installed:

```bash
brew install ffmpeg python@3.12
cd /path/to/local_transcript_studio
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip freeze > installed-versions.txt
python transcribe.py --doctor
```

Check `uname -m` reports `arm64`; do not install these packages into the environment for your existing WhisperX script. If installation fails, preserve the error and `python --version`, `sw_vers`, `uname -m` rather than changing versions randomly. Pyannote 4 requires compatible PyTorch/TorchCodec and FFmpeg; consult its installation instructions if the decoder cannot load. No cloud API or paid service is required by this design. You need sufficient local SSD space (30–50 GB planning allowance, not a measured minimum).

### Download models (internet allowed only here)

1. Create/sign into a Hugging Face account. Accept the conditions at https://huggingface.co/pyannote/speaker-diarization-community-1. Use `hf auth login` and a read-only token, or the `HF_TOKEN` environment variable. Do not put tokens in project files or screenshots.
2. For the first test, download only the core models:

```bash
python setup_models.py --models whisper diar moss
```

3. Add the other benchmark candidates and contextual model:

```bash
python setup_models.py --models turbo qwen llm
```

4. Optional experimental audio analysis: install and prepare separately if compatible (these dependencies may conflict with the core environment; use a separate copy/venv for troubleshooting, or skip them):

```bash
python -m pip install -r requirements-experimental.txt
python setup_models.py --models yamnet emotion
python -m pip freeze > installed-versions.txt
```

The setup program records the resolved Hugging Face commit hash in each model directory. It does not download any recording. `--refresh` explicitly fetches the current revision, rather than silently updating. The MOSS model is a third-party MLX conversion; review its model card, license, and files before use. It is not an official Apple or OpenMOSS release. No remote custom code execution is explicitly requested. Third-party packages and model loaders still require trust/review. The model revisions are recorded, not cryptographically verified against an independently trusted manifest. Use `python setup_models.py --help` to see model names.

## 2. First offline smoke test

Disconnect Wi-Fi/Ethernet and disable VPN connectivity. Keep recordings and output outside iCloud/Dropbox/OneDrive synced folders. The CLI sets offline flags, blocks Python socket/DNS audit events, uses local model paths, and restricts FFmpeg input protocols to local files and pipes. This is **not an OS-enforced network sandbox**: native code, subprocesses, browser requests, or other apps could bypass the Python guard. Use actual network isolation for sensitive work. The GUI allows loopback connections only in Python and binds to localhost; do not expose it to a network or untrusted local users.

```bash
python -m unittest discover -s tests -v
python transcribe.py /path/to/short_taglish.m4a --mode fast --analysis none
```

The first command exercises orchestration and logic but does not run MLX inference. The second is your first real ASR and diarization test. Start with 1–2 minutes before attempting three hours. Default primary backend is **Whisper Large V3 MLX, provisionally**, not a benchmark winner; MOSS 8-bit is the lead challenger. `--mode fast` disables verification, so it is useful for a smoke test. CPU diarization is the conservative default; test `--diar-device mps` separately if you want faster execution. If MPS fails, rerun with CPU.

## 3. Benchmark on representative private recordings

Create a JSON reference with checked, time-aligned speaker turns, including meaningful fillers and code switches. Example `reference.example.json` is fictional. Add a `diarization.regular` array to a reference object if you have separate precise speech intervals (including overlapping speech); otherwise reference turn intervals are used for DER. Use short excerpts for manual labeling, including clean Zoom, noisy phone, multiple speakers, overlap and noise-only. Never upload those recordings here. For timing comparisons, use a fresh benchmark folder or clear previous benchmark checkpoints.

```bash
python benchmark.py excerpt.m4a --reference my_reference.json --backends moss whisper turbo qwen --output benchmark_results.json
# Compare actual output of your original WhisperX script, if available:
python benchmark.py --reference my_reference.json --hypothesis /path/to/original/audio.json --output baseline_results.json
```

The utility calculates normalized WER, concatenated minimum-permutation speaker WER (cpWER), DER (no collar, overlap included), count, and elapsed wall time. On a reference with no words or speech, WER/DER are undefined (`null`), but false alarm seconds and hypothesis word counts are reported. WER on overlap depends on ordering; DER against approximate segment boundaries is approximate. The original WhisperX baseline uses its available segment speaker labels; original word-level attribution may differ. Timing includes setup and checkpoint reuse. The log reports worker peak RSS (not total unified memory); use Activity Monitor for total memory pressure. Benchmark actual audio, not just the example JSON. Listen to discrepancies and check names/Filipino particles. No automatic selection or claim of superiority is made.

## 4. CLI usage

```bash
# Default: accuracy + full analysis (optional stages skip with explicit status if unavailable)
python transcribe.py meeting.m4a
# MOSS as primary, with Whisper verification:
python transcribe.py meeting.m4a --backend moss --verify-backend whisper
# Explicit Tagalog Whisper language hint for Taglish comparison:
python transcribe.py meeting.m4a --whisper-tagalog
# Maximum: two complete passes, temporal comparison; no automatic overwrite
python transcribe.py meeting.m4a --mode maximum --backend whisper --verify-backend moss
# Add conservative denoising to selected rechecks only:
python transcribe.py meeting.m4a --denoise-verify
# Optional expected speaker bounds (these are hard bounds, NOT soft hints)
python transcribe.py meeting.m4a --min-speakers 4 --max-speakers 6
# Resume automatically, or explicitly:
python transcribe.py meeting.m4a --resume
# Batch folder; sequential jobs
python transcribe.py --batch ./recordings/
# Smaller chunks for memory pressure:
python transcribe.py meeting.m4a --chunk-seconds 45 --diar-device cpu
# No second recognizer, useful for diagnostic runs:
python transcribe.py meeting.m4a --verify-backend none --analysis acoustic
```

`--mode balanced` checks the more obvious recognition and attribution warnings, while `accuracy` also checks other flagged turns and uncovered speech. `maximum` compares complete alternative transcription segments by temporal overlap; the match is coarse when segment boundaries differ. `--analysis none` disables supplemental analysis; `acoustic` adds prosody and optional YAMNet; `full` additionally attempts emotion and local LLM. `--hotwords 'term, name'` supplies a model-dependent vocabulary prompt for Whisper/MOSS. Taglish/auto lets Whisper and Qwen detect language rather than forcing translation. MOSS uses its default language behavior; explicit `tl`/`en` are not enforced by MOSS. Qwen Filipino language hints depend on backend support. For hard-coded Tagalog comparison use `--whisper-tagalog`. Qwen no-word timing is marked coarse.

**Resume:** same input content and relevant parameters reuse per-stage and per-chunk checkpoints. Completed stages stored atomically; SQLite indexes status; the model revision and package versions influence cache identity. `--restart` discards matching checkpoints for the requested stages. Changing settings may create new checkpoint variants and replace current exports in the same recording directory; keep a copy of a prior export if comparing settings. Benchmark mode uses separate folders per backend. Do not edit the working audio or checkpoints. Model workers run sequentially; recognized ASR allocation failures trigger chunk splitting, but fatal OS kills and whole-file diarization OOM require a manual retry. Changing chunk size changes ASR checkpoint identity. `Ctrl+C` requests cancellation; rerun to resume.

## 5. Local graphical interface

```bash
python app.py
```

Open http://127.0.0.1:7860 in a browser while offline. Choose a recording, or expand **Use existing local file path** (recommended when resuming an older job). Click **Transcribe**. The local server owns the job independently of browser requests; keep the terminal running. Refresh or reopen the tab to reconnect. Pause saves completed checkpoints; an in-flight inference may need repeating. Use **Processing details** for diagnostic information. Recents opens completed transcripts, with paginated dialogue, audio playback, search, review flags, inline edits, and export. Corrected TXT is generated from the separate correction data; other exports are original machine outputs. Browser selection copies the file to `.studio-state/recordings`; path entry avoids copying. The local server is single-user, bound to loopback, with origin and mutation-token checks; it is not an OS sandbox. See `PATCH_NOTES.md` for installation, recovery and remaining limitations.

## 6. Files produced

Each job is stored under `output/<filename stem>-<content hash prefix>/`.

- `transcript.verbatim.txt`: machine-recognized text with speaker labels and timestamps. It cannot guarantee true verbatim speech, especially stutters and low-volume speech.
- `transcript.cleaned.txt`: conservative filler removal or local LLM edits, **unverified**; always compare with verbatim text.
- `transcript.enriched.txt`: review flags, possible acoustic/emotion cues, missed-speech regions.
- `transcript.json`, `raw_primary.json`: structured data, model context segments, primary and optional secondary results, metadata, uncertainty flags.
- `transcript.srt`, `transcript.vtt`: subtitles; simultaneous turns may overlap.
- `transcript.html`: local interactive playback/search/filter.
- `speakers.rttm`: regular diarization intervals, including overlaps.
- `acoustic_events.json`, `conversation_analysis.md`, `quality_report.json`: optional events, contextual findings, coverage, alternatives, stage status.
- `manual_corrections.json`, `transcript.corrected.txt`: created by saving manual review edits; no automatic reapplication to new runs. Review IDs may change when settings change.
- `audio.wav`: decoded mono working audio. Treat as sensitive. `processing.log`, `jobs.sqlite`, `checkpoints/`: local resumable state, also sensitive. Delete job directory to remove these copies (ordinary deletion is not secure erasure).

## 7. Deliberate limitations and remaining validation

- This is a working code preview with logic tests, not a validated production release. MLX, Silero VAD on non-silent speech, Pyannote inference, YAMNet, emotion2vec+ and local LLM inference were not executed in the creation environment. Dependencies may need adjustment on macOS. No real Taglish WER/DER or three-hour M4 performance results exist yet. Model availability/API compatibility were checked against published documentation; runtime behavior must be smoke-tested.
- Exact digital silence has a deterministic fast path. Non-speech noise depends on VAD and can be falsely detected; weak speech can be missed. The tool does not claim no hallucinations on every recording. Raw ASR text may contain invented words.
- Current audio preparation uses the first audio stream mixed to mono; separate-track ingestion/reconciliation is not implemented. If Zoom gives individual participant recordings, process separately for now; do not interpret them as an automatically merged meeting. Keep the original multichannel recording.
- Whole-recording Pyannote provides global clusters. MOSS chunk labels are mapped against the global timeline for disagreement flags, not treated as identity. No names or cross-recording enrollment. Speaker bounds are hard only if explicitly supplied. True simultaneous word recovery/source separation is **not implemented**; overlap and rechecks are present, but overlapping voices may remain unintelligible.
- Whisper uses native word timestamps; external language-aware forced alignment is **not implemented**. MOSS segment timing and Qwen coarse timing are preserved without inventing word-level timestamps. Boundaries can lose/duplicate text, especially where segments span chunks; flagged for review. Chunk defaults shortened to 120 seconds (MOSS cap), Qwen 30 seconds and no overlap padding, rather than the originally proposed five minutes, to reduce memory and coarse boundary duplication.
- Model verification preserves candidates, rather than adjudicating correctness or automatically inserting them. Noise reduction may damage speech. Only a few quality heuristics are implemented; a lack of flags does not prove accuracy. The benchmark is a utility, not actual model selection. The local LLM cleans and annotates small batches with referenced turn IDs, but semantic fidelity and interpretations are not guaranteed; it does not generate a verified global meeting summary. No automatic emotion or sarcasm truth claims. Prosody is relative to the attributed speaker's recorded audio; it can be distorted by noise and gain control. Emotion/event scores are not calibrated probabilities. Optional stages explicitly report unavailable/failed rather than fabricate results.
- Memory management is sequential isolation and adaptive retry for recognized ASR errors, not system-wide memory-pressure monitoring or guaranteed automatic recovery. Whole-file diarization is the principal endurance risk. No pause/resume button beyond stop + restart. GUI startup tested on Linux, not all interactions or Mac browser compatibility. Separate correction files do not regenerate subtitles.
- Offline flags and Python socket guard were tested; native code/network isolation needs a real network-denied test on your Mac. Model and package licenses need your review for intended deployment. This project makes no claim that all third-party models are commercially unrestricted.

## 8. Recommended order for acceptance

1. Install core dependencies, prepare Whisper/diar/MOSS, run doctor and tests.
2. Run a one-minute real Taglish clip in `fast` mode with network disconnected. Verify diarization and text; test `--backend moss` independently.
3. Benchmark labeled excerpts against your current WhisperX results; select a default locally. Compare memory pressure and elapsed time, not model size alone.
4. Run a one-hour and then three-hour recording; interrupt/resume and inspect word/speaker boundaries. If a worker dies, retry with smaller chunks or CPU diarization.
5. Add optional event/emotion/context models separately and verify their annotations by listening. Check optional stage statuses in `quality_report.json`.
6. Validate GUI job execution, cancellation, playback, review and export on Mac. Keep original script as fallback until acceptance criteria are met.

## References for backend integration

- MLX Whisper: https://github.com/ml-explore/mlx-examples/tree/main/whisper
- MLX Audio API: https://neywa-labs.github.io/mlx-audio/getting-started/quickstart-python/
- MOSS 8-bit conversion: https://huggingface.co/kuotient/MOSS-Transcribe-Diarize-MLX-8bit
- Qwen ASR: https://huggingface.co/mlx-community/Qwen3-ASR-1.7B-8bit
- Pyannote Community-1 offline use: https://huggingface.co/pyannote/speaker-diarization-community-1
- Silero: https://github.com/snakers4/silero-vad
- Emotion model: https://huggingface.co/emotion2vec/emotion2vec_plus_base
- YAMNet: https://tfhub.dev/google/yamnet/1
- Local LLM: https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit
