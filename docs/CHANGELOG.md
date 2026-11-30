# Changelog

All notable changes to **Local Transcript Studio** are documented in this file.

---

## [0.1.0] — 2026-11-30 (Implementation Preview)

### Added
- **Core CLI (`transcribe.py`):** Resumable, offline-first transcription pipeline with `--doctor`, `--batch`, `--mode` (`fast`, `balanced`, `accuracy`, `maximum`), `--analysis` (`none`, `acoustic`, `full`), `--language` (`taglish`, `auto`, `tl`, `en`), `--whisper-tagalog`, `--hotwords`, speaker bounds, `--diar-device` (`cpu`, `mps`), `--denoise-verify`, and `--restart`.
- **Model Setup (`setup_models.py`):** Online-only model downloader pinning Hugging Face commit SHAs and TFHub YAMNet into `models/<name>/.studio-model.json`.
- **Pipeline Orchestrator (`studio/pipeline.py`):**
  - Exclusive job locking via `fcntl.flock` on `.job.lock`.
  - SQLite stage status tracking (`jobs.sqlite`) and content-addressed checkpointing (`checkpoints/<stage>/<digest>/result.json`).
  - Process-group isolation (`start_new_session=True`) for stage workers with `SIGTERM`/`SIGKILL` cleanup on interruption.
- **Isolated Stage Workers (`studio/worker.py`):**
  - `vad`: Digital silence fast path + Silero VAD (ONNX) with 300s sliding windows.
  - `diar`: Whole-file Pyannote `speaker-diarization-community-1` (`regular` and `exclusive` timelines).
  - `asr`: Support for `whisper`, `turbo`, `moss`, and `qwen` MLX backends with adaptive chunk-splitting on OOM.
  - `verify`: Word-level speaker attribution, simultaneous overlap detection, quality flagging, local recheck clips, and `maximum` full-pass temporal comparison.
  - `prosody`, `events`, `emotion`, `context`: Optional acoustic, YAMNet, emotion2vec+, and local LLM (`Qwen3-4B-Instruct-2507-4bit`) stages.
- **Exporters (`studio/exporters.py`):** Generates `.verbatim.txt`, `.cleaned.txt`, `.enriched.txt`, `.srt`, `.vtt`, `.html` (zero-external-asset audio player), `.json`, `raw_primary.json`, `speakers.rttm`, `acoustic_events.json`, `conversation_analysis.md`, and `quality_report.json`.
- **Local Web GUI (`app.py`):** Gradio 6 localhost interface (`127.0.0.1:7860`) for job execution, cancellation, and separate manual correction saving (`manual_corrections.json`, `transcript.corrected.txt`).
- **Benchmark Utility (`benchmark.py`):** Offline evaluation computing normalized `WER`, `cpWER` (via `scipy.optimize.linear_sum_assignment`), `DER` (no collar, overlap included), and wall-clock time.
- **Unit Tests (`tests/test_studio.py`):** 14 logic, offline-guard, metric, and silence-pipeline resume tests.
