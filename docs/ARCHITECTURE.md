# System Architecture

**Local Transcript Studio** (`v0.2.0`) is structured as a single-machine, sequential-isolation pipeline with a durable local supervisor and standard-library HTTP interface, designed to run multi-hour ASR, diarization, and acoustic analysis within 16 GB of Apple Silicon unified memory.

---

## 1. High-Level Design Principles

1. **Subprocess Memory Isolation:** Every heavy ML stage (`vad`, `diar`, `asr`, `verify`, `prosody`, `events`, `emotion`, `context`) runs in its own fresh Python subprocess (`python -m studio.worker <stage> <config.json> <result.json>`). When a stage finishes, the OS reclaims all MLX/PyTorch/TensorFlow memory before the next stage starts.
2. **Durable Supervisor Decoupling:** `studio/supervisor.py` manages the `transcribe.py` child process independently of browser connections, persisting job state to `.studio-state/job.json` and supporting pause/resume and bounded crash recovery.
3. **Content-Addressed Resumability:** Each stage computes a 20-character SHA-256 cache key (`sig`, pinned to schema version `'0.1.0'`) from input audio SHA-256, parameters, dependency hashes, model revisions, and package versions. Completed stages and chunks are written atomically (`mkstemp` + `fsync` + `os.replace`) and validated on resume.

---

## 2. Frontend-to-Backend Data Flow

```mermaid
flowchart TD
    User["User (CLI or Browser)"] -->|HTTP 127.0.0.1:7860| WebUI["Web Studio (web/index.html, app.js, style.css)"]
    WebUI -->|REST + Range Audio| Server["HTTP Server (app.py)"]
    Server -->|start, pause, resume, snapshot| Sup["Supervisor (studio/supervisor.py)"]
    Sup -->|subprocess.Popen| CLI["CLI Entrypoint (transcribe.py)"]
    User -->|Direct Invocation| CLI

    CLI -->|Enforces offline guard| Pipe["Pipeline Orchestrator (studio/pipeline.py)"]
    Pipe -->|fcntl.flock .job.lock| JobDir["Job Directory (output/stem-hash12/)"]
    Pipe -->|ffmpeg file,pipe| Wav["audio.wav (16kHz Mono PCM)"]

    Pipe -->|Spawn Subprocess| W1["Worker: vad (Silero ONNX)"]
    W1 -->|result.json| Pipe
    Pipe -->|Spawn Subprocess| W2["Worker: diar (Pyannote 4)"]
    W2 -->|result.json| Pipe
    Pipe -->|Spawn Subprocess| W3["Worker: asr (MLX Whisper/MOSS/Qwen)"]
    W3 -->|chunks + result.json| Pipe
    Pipe -->|Spawn Subprocess| W4["Worker: verify (Recheck / Compare)"]
    W4 -->|result.json| Pipe

    Pipe -->|Early Core Export| Exp["Exporters (studio/exporters.py)"]
    Pipe -->|Optional Stages| W5["Workers: prosody, events, emotion, context"]
    W5 -->|Final Export| Exp
    Exp --> OutFiles["transcript.json, .txt, .srt, .vtt, .rttm, .html, quality_report.json"]
    Server -->|Reads & Auto-Saves Edits| Review["manual_corrections.json & corrected.txt"]
```

---

## 3. Database & Storage Schema

Local Transcript Studio uses a per-job SQLite database (`jobs.sqlite`) for stage status, `.studio-state/` JSON files for supervisor/UI state, and atomic JSON checkpoint files on disk. There is no centralized multi-tenant database.

```mermaid
erDiagram
    STUDIO_STATE ||--o| JOB_STATE_JSON : tracks
    STUDIO_STATE ||--o| PREFERENCES_JSON : stores
    STUDIO_STATE ||--o{ UPLOADED_RECORDINGS : holds
    JOB_DIRECTORY ||--|| JOBS_SQLITE : contains
    JOB_DIRECTORY ||--o{ CHECKPOINT_STAGE : stores
    JOB_DIRECTORY ||--o{ EXPORT_ARTIFACTS : produces
    CHECKPOINT_STAGE ||--o{ CHUNK_CACHE : caches

    JOB_STATE_JSON {
        string state "idle | starting | running | pausing | paused | completed | failed | interrupted"
        string source "Absolute path to recording"
        string stage "Current pipeline stage"
        int completed "Completed progress units"
        int total "Total progress units"
        int attempt "0 or 1 (bounded retry)"
    }

    JOBS_SQLITE {
        TEXT name PK "Stage name (e.g. vad, diar, asr-whisper)"
        TEXT key PK "20-char SHA-256 signature"
        TEXT state "running | done | failed"
        REAL elapsed "Wall-clock seconds"
        TEXT error "Error message or NULL"
    }

    CHECKPOINT_STAGE {
        string path "checkpoints/name/sig/result.json"
        string config "checkpoints/name/sig/config.json"
    }

    CHUNK_CACHE {
        string asr_chunk "chunks/00000.json"
        string verify_chunk "chunks/00000-000.json"
        string turn_cache "chunks/T000001.json"
    }

    EXPORT_ARTIFACTS {
        json transcript_json "Full metadata, turns, diarization, raw"
        json quality_report_json "Coverage, flags, alternatives, stage status"
        html transcript_html "Standalone local audio player"
        json manual_corrections_json "Per-passage auto-saved user edits"
    }
```

---

## 4. Third-Party Integrations & Service Boundaries

All external network communication is restricted to the explicit `setup_models.py` phase. During runtime, `studio/common.py:offline()` blocks outbound sockets/DNS in Python.

```mermaid
flowchart LR
    subgraph Online["Online Setup Boundary (setup_models.py)"]
        HF["Hugging Face Hub (HfApi / snapshot_download)"]
        TF["TensorFlow Hub (yamnet/1)"]
        Setup["setup_models.py"] -->|HF_TOKEN| HF
        Setup --> TF
        Setup -->|Writes .studio-model.json| LocalModels["models/ (Local Disk)"]
    end

    subgraph Offline["Offline Runtime Boundary (offline() Audit Hook)"]
        LocalModels -->|Read-only local_dir| Workers["studio/worker.py"]
        LocalAudio["Local Media File"] -->|FFmpeg file,pipe| Workers
        Workers -->|Outputs| LocalOut["output/ & transcript.html"]
        LocalHTML["transcript.html"] -->|Browser File Picker URL.createObjectURL| LocalAudio
    end
```

### Module Responsibilities

| Module | Responsibility |
| :--- | :--- |
| `setup_models.py` | Online model download and revision pinning (`.studio-model.json`). |
| `transcribe.py` | CLI argument parsing, validation, `--doctor`, `--batch` loop, `offline()` activation. |
| `app.py` | Standard-library `ThreadingHTTPServer` (`127.0.0.1:7860`) with `offline(loopback=True)`, REST endpoints, byte-range audio streaming, and edit persistence. |
| `web/` | Static frontend (`index.html`, `style.css`, `app.js`) for upload/path selection, status polling, paginated transcript review, and inline editing. |
| `studio/supervisor.py` | Durable single-job process supervisor with pause/resume, progress parsing, and bounded crash retry. |
| `studio/common.py` | Path constants (`ROOT`, `MODELS`, `REPOS`), atomic JSON I/O, SHA-256 helpers, `offline()` audit hook, `ffmpeg` wrapper, WAV clipping. |
| `studio/logic.py` | Pure-Python (no ML deps) chunking, timestamp normalization, word-level ownership, speaker attribution, overlap detection, uncertainty flagging, uncovered speech detection. |
| `studio/pipeline.py` | Job locking, `jobs.sqlite` tracking, checkpoint validation/quarantine, subprocess lifecycle (`start_new_session=True`), early core export, stage wiring. |
| `studio/worker.py` | Isolated implementations for `vad`, `diar`, `asr`, `verify`, `prosody`, `events`, `emotion`, `context`, plus parent-exit watcher. |
| `studio/exporters.py` | Conservative cleaning and generation of all `.txt`, `.srt`, `.vtt`, `.rttm`, `.json`, `.md`, and `.html` outputs. |
| `benchmark.py` | Offline `WER`, `cpWER`, and `DER` evaluator against reference JSON files. |
