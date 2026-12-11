# Interfaces, HTTP API, CLI & Data Contracts

Local Transcript Studio exposes:
1. A **Local HTTP API** (`app.py` on `http://127.0.0.1:7860`) serving the `web/` frontend
2. A **Command-Line Interface** (`transcribe.py`, `setup_models.py`, `benchmark.py`)
3. **Internal Worker Subprocess IPC** (`studio/worker.py`)
4. **Structured JSON Output Schemas** (`transcript.json`, `quality_report.json`, `manual_corrections.json`)

There is no public/external API, Swagger/OpenAPI spec, or multi-user authentication.

---

## 1. Local HTTP API (`app.py`)

All requests must satisfy `Host == "127.0.0.1:7860"`, `Origin == "http://127.0.0.1:7860"` (if present), and `Sec-Fetch-Site` in `("same-origin", "none")`. All `POST` requests additionally require the `X-Studio-Token` header matching the per-process token returned by `GET /api/init`. Errors return HTTP `400` (`{"error": "..."}`), `403`, `404`, or `416`.

### `GET` Endpoints

| Endpoint | Query Params | Response | Notes |
| :--- | :--- | :--- | :--- |
| `/`, `/app.js`, `/style.css` | — | Static asset | Served from `web/` with strict CSP and `Cache-Control: no-store`. |
| `/api/init` | — | `{"token", "defaults"}` | Returns CSRF/mutation token and saved `preferences.json` (or `DEFAULTS`). |
| `/api/status` | Optional `job` | Supervisor snapshot JSON | With `job`, includes the current `transcript_revision` for that recording. |
| `/api/jobs` | — | Array of job summaries | Up to 100 recent directories in `output/` sorted by `mtime` descending. |
| `/api/transcript` | `job`, `q`, `speaker`, `review` (`1`), `offset` | Recording metadata, revision, speaker filters, and paginated turns | 80 turns per page. The displayed text and speaker include manual corrections. Saved cleaned wording, voice cues, possible expressions, and verification alternatives accompany each turn when available. |
| `/api/insights` | `job`, optional `section` and `offset` | Recording and speaker totals, review counts, analysis status, and revision | Omit `section` for the summary and full gap list. Use `events`, `observations`, or `gaps` for lists of up to 20 items per page. Observation references include the turn ID, playback time, and transcript page offset. |
| `/api/audio` | `job` | `audio/wav` (`200` or `206 Partial Content`) | Supports `Range: bytes=start-end` for seeking. |
| `/api/export` | `job`, `file` | File download (`Content-Disposition: attachment`) | Accepts allowlisted `FILES` or `corrected.txt` (generated on-the-fly). |

### `POST` Endpoints (Require `X-Studio-Token`)

| Endpoint | Payload / Headers | Response | Notes |
| :--- | :--- | :--- | :--- |
| `/api/upload` | Raw binary body; `Content-Length` (`<= 20 GiB`), `X-Filename` | `{"source", "name"}` | Streams upload to `.studio-state/recordings/<hex>/<name>`. |
| `/api/start` | `{"source": "<path>", "settings": {...}}` | Supervisor snapshot | Validates path, FFmpeg, disk space (`>= 256 MiB`), and starts job. |
| `/api/pause` | `{}` | Supervisor snapshot | Sends `SIGINT` to active `transcribe.py` process group. |
| `/api/resume` | `{}` | Supervisor snapshot | Resumes `paused`, `failed`, or `interrupted` job with saved settings. |
| `/api/preferences` | Settings JSON object | Validated settings JSON | Persists defaults to `.studio-state/preferences.json`. |
| `/api/edit` | `{"job", "id", "speaker", "text", "previous"?}` | `{"saved": true}` | Validates turn ID, lengths (`speaker <= 300`, `text <= 50000`), and optional `previous` optimistic lock. |

---

## 2. CLI Reference (`transcribe.py`)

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

## 3. Worker Subprocess Contract (`studio/worker.py`)

Invoked internally by `studio/pipeline.py`:

```bash
python -m studio.worker <stage> <config_json_path> <output_json_path>
```

- **Valid `<stage>` values:** `vad`, `diar`, `asr`, `verify`, `prosody`, `events`, `emotion`, `context`.
- **Execution:** Starts a daemon parent-exit watcher thread (`watch_parent`), calls `offline()` before importing ML frameworks, runs `STAGES[stage](config)`, writes `<output_json_path>` atomically, and prints `Worker peak RSS: <N> MiB (not total unified-memory use)`.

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
    "version": "0.2.0"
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
