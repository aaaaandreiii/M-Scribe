# System Architecture

**Local Transcript Studio** (`v0.1.0`) is structured as a single-machine, sequential-isolation pipeline designed to run multi-hour ASR, diarization, and acoustic analysis within 16 GB of Apple Silicon unified memory.

---

## 1. High-Level Design Principles

1. **Subprocess Memory Isolation:** Every heavy ML stage (`vad`, `diar`, `asr`, `verify`, `prosody`, `events`, `emotion`, `context`) runs in its own fresh Python subprocess (`python -m studio.worker <stage> <config.json> <result.json>`). When a stage finishes, the OS reclaims all MLX/PyTorch/TensorFlow memory before the next stage starts.
2. **Content-Addressed Resumability:** Each stage computes a 20-character SHA-256 cache key (`sig`) from the app version, input audio SHA-256, stage parameters, dependency file hashes, pinned model revisions, and installed package versions. Completed stages and ASR chunks are written atomically (`mkstemp` + `fsync` + `os.replace`).
3. **Strict Online/Offline Split:** Model fetching (`setup_models.py`) is decoupled from transcription (`transcribe.py`, `app.py`).

---

## 2. Frontend-to-Backend Data Flow

```mermaid
flowchart TD
    User["User (CLI or Browser)"] -->|HTTP 127.0.0.1:7860| GUI["Gradio UI (app.py)"]
    User -->|Direct Invocation| CLI["CLI Entrypoint (transcribe.py)"]
    GUI -->|subprocess.Popen| CLI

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
    Pipe -->|Optional Stages| W5["Workers: prosody, events, emotion, context"]
    W5 -->|result.json| Pipe

    Pipe -->|Generate Exports| Exp["Exporters (studio/exporters.py)"]
    Exp --> OutFiles["transcript.json, .txt, .srt, .vtt, .rttm, .html, quality_report.json"]
    GUI -->|Reads & Saves Edits| Review["manual_corrections.json & transcript.corrected.txt"]
```

---

## 3. Database & Storage Schema

Local Transcript Studio uses a lightweight per-job SQLite database (`jobs.sqlite`) to index stage execution state alongside atomic JSON checkpoint files on disk. There is no centralized multi-tenant database.

```mermaid
erDiagram
    JOB_DIRECTORY ||--|| JOBS_SQLITE : contains
    JOB_DIRECTORY ||--o{ CHECKPOINT_STAGE : stores
    JOB_DIRECTORY ||--o{ EXPORT_ARTIFACTS : produces
    CHECKPOINT_STAGE ||--o{ CHUNK_CACHE : caches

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
        json manual_corrections_json "User edits saved separately"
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
| `app.py` | Local Gradio 6 server (`127.0.0.1:7860`) with `offline(loopback=True)`, job streaming, and review table. |
| `studio/common.py` | Path constants (`ROOT`, `MODELS`, `REPOS`), atomic JSON I/O, SHA-256 helpers, `offline()` audit hook, `ffmpeg` wrapper, WAV clipping. |
| `studio/logic.py` | Pure-Python (no ML deps) chunking, timestamp normalization, word-level ownership, speaker attribution, overlap detection, uncertainty flagging, uncovered speech detection. |
| `studio/pipeline.py` | Job locking, `jobs.sqlite` tracking, subprocess lifecycle (`start_new_session=True`), stage dependency wiring. |
| `studio/worker.py` | Isolated implementations for `vad`, `diar`, `asr`, `verify`, `prosody`, `events`, `emotion`, `context`. |
| `studio/exporters.py` | Conservative cleaning and generation of all `.txt`, `.srt`, `.vtt`, `.rttm`, `.json`, `.md`, and `.html` outputs. |
| `benchmark.py` | Offline `WER`, `cpWER`, and `DER` evaluator against reference JSON files. |
