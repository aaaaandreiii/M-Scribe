# Interfaces, CLI & Data Contracts

Local Transcript Studio does **not** expose a public REST API, OpenAPI/Swagger server, or authentication-gated endpoints. Instead, it exposes:
1. A **Command-Line Interface** (`transcribe.py`, `setup_models.py`, `benchmark.py`)
2. A **Local Gradio Web UI** (`app.py` on `127.0.0.1:7860`)
3. **Internal Worker Subprocess IPC** (`studio/worker.py`)
4. **Structured JSON Output Schemas** (`transcript.json`, `quality_report.json`, `manual_corrections.json`)

---

## 1. CLI Reference (`transcribe.py`)

```bash
python transcribe.py [INPUT] [OPTIONS]
```

| Flag | Type / Choices | Default | Description |
| :--- | :--- | :--- | :--- |
| `input` | Path (positional, optional) | `None` | Path to a single local audio/video file. Mutually exclusive with `--batch`. |
| `--batch` | Directory path | `None` | Process all supported media files in directory sequentially. |
| `--doctor` | Flag | `False` | Print platform, FFmpeg, disk space, package versions, and prepared model revisions, then exit `0`. |
| `--output` | Directory path | `./output` | Base output directory for job folders. |
| `--backend` | `whisper`, `turbo`, `moss`, `qwen` | `whisper` | Primary ASR model backend. |
| `--verify-backend` | `whisper`, `turbo`, `moss`, `qwen`, `none` | `moss` | Verification ASR backend (`none` disables verification). |
| `--mode` | `fast`, `balanced`, `accuracy`, `maximum` | `accuracy` | Verification depth. `maximum` requires two distinct backends. |
| `--analysis` | `none`, `acoustic`, `full` | `full` | Supplemental analysis level (`acoustic` = prosody + events; `full` adds emotion + LLM context). |
| `--language` | `taglish`, `auto`, `tl`, `en` | `taglish` | Language hint (`taglish` lets Whisper/Qwen auto-detect). |
| `--whisper-tagalog` | Flag | `False` | Forces `language='tl'` on Whisper/Turbo when `--language taglish`. |
| `--hotwords` | String | `""` | Comma-separated vocabulary/names for MOSS (`hotwords`) or Whisper (`initial_prompt`). |
| `--min-speakers` | Integer (`>= 1`) | `None` | Hard minimum speaker bound for Pyannote diarization. |
| `--max-speakers` | Integer (`>= min`) | `None` | Hard maximum speaker bound for Pyannote diarization. |
| `--diar-device` | `cpu`, `mps` | `cpu` | PyTorch device for Pyannote diarization. |
| `--chunk-seconds` | Float (`10`–`300`) | `120` | Target ASR chunk duration (capped at `30` for Qwen, `120` for MOSS). |
| `--padding` | Float (`0`–`15`) | `5` | Inference context padding in seconds (`0` for Qwen). |
| `--vad-threshold` | Float (`0` < x < `1`) | `0.35` | Silero VAD speech probability threshold. |
| `--denoise-verify` | Flag | `False` | Apply FFmpeg `afftdn=nf=-25` to verification clips. |
| `--resume` | Flag | `False` | Explicit flag (resuming from checkpoints is already the default). |
| `--restart` | Flag | `False` | Re-extract `audio.wav` and discard matching stage checkpoints. |

**Exit Codes:** `0` (success), `1` (one or more files failed), `2` (CLI argument error), `130` (`KeyboardInterrupt` / `SIGINT` cancellation).

---

## 2. Local Gradio UI (`app.py`)

- **Binding:** `127.0.0.1:7860`, `share=False`, `analytics_enabled=False`, `enable_monitoring=False`, `default_concurrency_limit=1`.
- **Authentication & Rate Limits:** None. Single-user localhost tool protected by `offline(loopback=True)` and a `threading.Lock` preventing concurrent jobs (`"A job is already running."`).
- **Callbacks:**
  - `process(...)`: Streams `stdout`/`stderr` (last 250 lines) from `transcribe.py` and extracts `JOB_DIR=<path>`.
  - `stop()`: Sends `SIGINT` to the active `transcribe.py` subprocess for graceful checkpoint-preserving cancellation.
  - `review(path)`: Loads `transcript.json`, `transcript.enriched.txt`, and any existing `manual_corrections.json` into the editable Gradio `Dataframe`.
  - `save_edits(path, table)`: Validates all turn IDs, then writes `manual_corrections.json` and `transcript.corrected.txt`.

---

## 3. Worker Subprocess Contract (`studio/worker.py`)

Invoked internally by `studio/pipeline.py`:

```bash
python -m studio.worker <stage> <config_json_path> <output_json_path>
```

- **Valid `<stage>` values:** `vad`, `diar`, `asr`, `verify`, `prosody`, `events`, `emotion`, `context`.
- **Execution:** Calls `offline()` before importing ML frameworks, reads `<config_json_path>`, runs `STAGES[stage](config)`, writes `<output_json_path>` atomically, and prints `Worker peak RSS: <N> MiB (not total unified-memory use)`.

---

## 4. Key JSON Output Schemas

### `transcript.json`
```json
{
  "metadata": {
    "source_name": "meeting.m4a",
    "source_sha256": "...",
    "duration": 3600.5,
    "settings": {},
    "model_revisions": {"whisper": {"repo": "...", "revision": "..."}},
    "packages": {"mlx": "..."},
    "optional_stage_status": {"prosody": "done", "events": "model_not_prepared"},
    "elapsed_seconds_current_run": 124.5,
    "audio_policy": "first audio stream, mono mix; original untouched",
    "version": "0.1.0"
  },
  "turns": [
    {
      "id": "T000001",
      "start": 0.5,
      "end": 3.2,
      "speaker": "SPEAKER_01",
      "text": "Wait lang, let me explain.",
      "cleaned_text": "Wait lang, let me explain.",
      "cleaning_source": "conservative_rules",
      "backend": "whisper",
      "timing": "segment",
      "speaker_uncertain": false,
      "overlap_speakers": [],
      "flags": []
    }
  ],
  "diarization": {"regular": [], "exclusive": [], "speaker_count": 2},
  "speech_regions": [{"start": 0.4, "end": 3.5}],
  "analysis": {"prosody": [], "events": [], "emotion": [], "context": []},
  "review": {},
  "primary_raw": {},
  "secondary_raw": null
}
```

### `manual_corrections.json`
Array of modified turn objects:
```json
[
  {"id": "T000001", "speaker": "SPEAKER_01", "text": "Corrected text here."}
]
```
