# Known Limitations & Technical Debt

This document proactively records architectural constraints, unvalidated paths, and out-of-scope conditions for `local_transcript_studio` (`v0.2.0`).

---

## 1. Validation & Environment Gaps

- **Unvalidated macOS/Metal Inference:** 19 unit tests and local HTTP integration checks pass, but MLX (`whisper`, `turbo`, `moss`, `qwen`, `llm`), Silero VAD on real speech, Pyannote 4, YAMNet, and `emotion2vec+` have **not** been validated end-to-end on macOS/Metal in the creation environment.
- **Browser & Safari Verification:** Chromium automation was blocked by environment policy (`ERR_BLOCKED_BY_ADMINISTRATOR`); actual browser interactions and Safari appearance remain unverified.
- **Undiagnosed Prior Freeze & No Lockfile:** The exact cause of the prior `v0.1.0` freeze is undiagnosed. `requirements.txt` lists unpinned packages, and `requirements-experimental.txt` may conflict with core packages.

---

## 2. Audio, Diarization & ASR Bottlenecks

- **Whole-File Diarization Memory Risk:** While ASR runs in chunked subprocesses with automatic OOM splitting (down to `15s`) and verification clears MLX cache after clips, Pyannote diarization runs on the **entire** `audio.wav` in one pass. On 1–3 hour recordings with 16 GB unified memory, whole-file diarization is the primary OOM risk.
- **No System-Wide Pressure Sampling:** The supervisor retries once on worker exit `-9`/`-11`/`-6`, but there is no macOS unified-memory pressure sampling or guarantee against OS-level kills.
- **Mono First-Stream Mix Only:** `ffmpeg` extracts only `0:a:0` mixed to 16 kHz mono. Multi-track recordings (e.g., per-participant Zoom tracks) are not ingested separately or reconciled.
- **No Source Separation / Overlap Recovery:** Simultaneous speech is detected and flagged (`overlap`), but overlapping voices are not separated and may remain garbled or misattributed.
- **No External Forced Alignment:** Whisper uses native word timestamps; MOSS segment timing and Qwen coarse chunk timing are preserved without external forced alignment.
- **Chunk Boundary Artifacts:** Segments without word timestamps that span chunk boundaries can lose or duplicate text (flagged with `chunk_boundary_review`).

---

## 3. Web UI, Analysis & Security Scope

- **Server Parses Full `transcript.json` Per Query:** The reader loads 80 rows at a time, but `/api/transcript` parses `transcript.json` on each paginated/filter request.
- **Omitted Web UI Features in `v0.2.0`:** No full job queue/batch UI, global speaker rename, persistent multi-step undo history, automatic playback page advancement, fine-grained supplementary insight views, or per-stage retry UI (CLI `--batch` and exports remain available).
- **Correction Export Scope:** `corrected.txt` is exported as TXT only; `.srt`/`.vtt`/`.html` are not regenerated from `manual_corrections.json`. Re-running a job with different settings in the same folder may overwrite machine exports—back up existing outputs and corrections first.
- **Server Terminal Lifecycle:** Keep the `app.py` terminal open and pause before stopping it; hard termination may require waiting for or manually stopping a surviving pipeline process.
- **Not an OS Sandbox:** Python's `sys.addaudithook` blocks Python socket/DNS calls, but native C/C++ libraries or external processes could bypass it unless the machine is physically disconnected from the network. Ordinary file deletion does not perform secure erasure.
