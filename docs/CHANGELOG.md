# Changelog

All notable changes to **Local Transcript Studio** are documented in this file.

---

## [0.2.0] — 2026-11-30 (Recovery & Web UI Patch)

### Changed
- **Web Server (`app.py`, `web/`):** Replaced Gradio (`gradio>=6,<7` removed from `requirements.txt`) with a standard-library `ThreadingHTTPServer` serving lightweight HTML/CSS/JS (`web/index.html`, `web/style.css`, `web/app.js`) on `127.0.0.1:7860`.
- **Early Core Transcript (`studio/pipeline.py`):** Publishes `transcript.json` and core exports immediately after `verify` (`Core transcript ready`) for new jobs while optional analysis stages run sequentially afterward.

### Added
- **Durable Job Supervisor (`studio/supervisor.py`):** Single-job state machine persisted to `.studio-state/job.json` and `.studio-state/supervisor.log`, supporting pause/resume (`SIGINT`), `Progress X/Y` tracking, and a bounded single retry on explicit worker termination (`exit -9`, `-11`, or `-6`).
- **Local HTTP API (`app.py`):** Endpoints for initialization, status polling, recent jobs, chunked file upload (`<= 20 GiB`), pause/resume, paginated transcript querying (`80` rows/page), byte-range `audio.wav` streaming (`206 Partial Content`), insights, and per-passage auto-saved edits with optimistic concurrency checking.
- **Checkpoint & Worker Hardening (`studio/pipeline.py`, `studio/worker.py`):**
  - Shape validation and `.invalid-<ns>` quarantine for cached stage and verification checkpoints.
  - Best-effort `mlx.core.clear_cache()` after completed verification clips.
  - Parent-exit watcher (`watch_parent`) in `studio/worker.py`.
- **Supervisor Tests (`tests/test_supervisor.py`):** 5 new tests covering progress persistence, pause/resume, interrupted restart detection, invalid settings, and bounded retry.

---

## [0.1.0] — 2026-11-30 (Initial Preview)

### Added
- **Core CLI (`transcribe.py`):** Resumable, offline-first transcription pipeline with `--doctor`, `--batch`, `--mode` (`fast`, `balanced`, `accuracy`, `maximum`), `--analysis` (`none`, `acoustic`, `full`), `--language`, `--whisper-tagalog`, `--hotwords`, speaker bounds, `--diar-device`, `--denoise-verify`, and `--restart`.
- **Model Setup (`setup_models.py`):** Online-only model downloader pinning Hugging Face commit SHAs and TFHub YAMNet into `models/<name>/.studio-model.json`.
- **Pipeline & Workers (`studio/pipeline.py`, `studio/worker.py`, `studio/logic.py`):** SQLite stage tracking (`jobs.sqlite`), content-addressed checkpoints, Silero VAD, Pyannote 4 diarization, MLX ASR (`whisper`, `turbo`, `moss`, `qwen`) with OOM chunk splitting, verification, and optional `prosody`, `events`, `emotion`, and `context` stages.
- **Exporters (`studio/exporters.py`):** Generates `.verbatim.txt`, `.cleaned.txt`, `.enriched.txt`, `.srt`, `.vtt`, `.html`, `.json`, `raw_primary.json`, `speakers.rttm`, `acoustic_events.json`, `conversation_analysis.md`, and `quality_report.json`.
- **Benchmark Utility (`benchmark.py`) & Unit Tests (`tests/test_studio.py`):** Offline `WER`/`cpWER`/`DER` evaluator and 14 core logic/pipeline tests.
