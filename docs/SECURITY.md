# Security & Privacy Architecture

Local Transcript Studio is designed for sensitive, confidential recordings that must not leave the user's Mac during transcription.

---

## 1. Network Isolation & Offline Guard

### Runtime Audit Hook (`studio/common.py:offline`)
Before loading ML frameworks or running transcription, `transcribe.py`, `studio/worker.py`, `benchmark.py`, and `app.py` call `offline(loopback=...)`:

1. **Environment Hardening:** Sets offline and telemetry-disabling environment variables:
   - `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `HF_DATASETS_OFFLINE=1`, `MODELSCOPE_OFFLINE=1`
   - `HF_HUB_DISABLE_TELEMETRY=1`, `DO_NOT_TRACK=1`, `PYANNOTE_METRICS_ENABLED=0`, `GRADIO_ANALYTICS_ENABLED=False`, `WANDB_MODE=disabled`, `PIP_NO_INDEX=1`
2. **Python `sys.addaudithook` Guard:** Intercepts `socket.connect`, `socket.bind`, `socket.sendto`, `socket.getaddrinfo`, `socket.gethostbyname`, `socket.gethostbyname_ex`, and `socket.gethostbyaddr`:
   - **CLI / Workers (`loopback=False`):** Raises `PermissionError('Offline mode: network operation blocked')` for **all** network/socket operations.
   - **Web Server (`loopback=True`):** Permits only `localhost`, loopback IP addresses (`ipaddress.ip_address(host).is_loopback`), and `AF_UNIX` sockets.
3. **FFmpeg Protocol Restriction:** `studio/common.py:ffmpeg()` enforces `-protocol_whitelist file,pipe`, preventing FFmpeg from opening `http://`, `https://`, or other network streams.

> [!IMPORTANT]
> **Not an OS-Level Sandbox:** The Python audit hook does not restrict native C/C++ extensions, child processes outside Python's socket layer, or other applications on the host. For high-sensitivity recordings, **physically disconnect Wi-Fi/Ethernet and disable VPNs** before processing.

---

## 2. Authentication, Authorization & HTTP Hardening

- **Cloud Authentication (Setup Only):** `setup_models.py` reads `HF_TOKEN` or `HUGGINGFACE_TOKEN` from the environment (or `hf auth login` cache) to download gated Hugging Face repositories such as `pyannote/speaker-diarization-community-1`. Tokens are never written to project files or job outputs.
- **Runtime Application Auth:** **Not implemented.** `app.py` is a single-user local tool bound exclusively to `127.0.0.1:7860` (protected by `.studio-state/server.lock`). There is no OAuth2, JWT, or RBAC system. Do not expose port `7860` over a network, SSH tunnel, or shared multi-user machine.
- **Local HTTP Request Guards (`app.py`):**
  - **Host & Origin Validation:** Rejects requests (`403`) unless `Host == "127.0.0.1:7860"`, `Origin == "http://127.0.0.1:7860"` (when present), and `Sec-Fetch-Site` is `"same-origin"` or `"none"`.
  - **CSRF / Mutation Token:** All `POST` endpoints require `X-Studio-Token` verified with `secrets.compare_digest` against a per-process 32-byte `secrets.token_urlsafe(32)` token issued by `/api/init`.
  - **Security Headers:** Sets `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; media-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`.
  - **Path Traversal & Symlink Protection:** `job()` and `file()` reject symlinks, `.`/`..`, and paths resolving outside `output/`, and `/api/export` restricts downloads to an explicit `FILES` allowlist (plus generated `corrected.txt`).

---

## 3. Data Protection & Sanitization

- **Data in Transit:** None during transcription (local-only). `setup_models.py` uses HTTPS via `huggingface_hub` and `tensorflow_hub`.
- **Data at Rest:**
  - Original media files are **never modified**. Browser uploads via `/api/upload` are copied into `.studio-state/recordings/<hex>/` (capped at `20 GiB` with `>= 256 MiB` free-space buffer).
  - Decoded working audio (`audio.wav`), logs (`processing.log`, `.studio-state/supervisor.log`), SQLite state (`jobs.sqlite`), checkpoints (`checkpoints/`), and exported transcripts are stored in plaintext.
  - Users are responsible for keeping `output/` and `.studio-state/` outside cloud-synced folders (iCloud Drive, Dropbox, OneDrive) and using OS-level disk encryption (macOS FileVault). Ordinary file deletion does not perform secure erasure.
- **Model Supply Chain:** `setup_models.py` records the resolved Hugging Face commit SHA in `.studio-model.json`, but does **not** cryptographically verify model weights against an external trusted manifest.
- **Output & Prompt Sanitization:**
  - `transcript.html` escapes all speaker names, transcript text, and annotations via `html.escape`, loads audio via `URL.createObjectURL`, and uses zero external assets.
  - `transcript.vtt` escapes `&` and `<` in cue text.
  - `studio/worker.py:contextual()` instructs the local LLM to treat all dialogue as quoted data and filters returned JSON to valid batch turn IDs.

---

## 4. Vulnerability Disclosure Policy

If you discover a security issue (e.g., an offline guard bypass, path traversal in `app.py`, or XSS in `web/` / `transcript.html`):
1. **Do not** open a public issue at `https://github.com/aaaaandreiii/Meeting-Transcription` with exploit details or sensitive recordings.
2. Report the vulnerability privately to the repository maintainer with reproduction steps, affected file/line references, and impact assessment.
3. Allow reasonable time for remediation before public disclosure.
