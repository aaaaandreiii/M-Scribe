# Project Roadmap

**Local Transcript Studio** is currently at `v0.2.0` (recovery & local web UI release). The roadmap is divided into immediate validation/hardening milestones and longer-term architectural enhancements.

---

## Phase 1: Short-Term Validation & Acceptance (`v0.2.x`)

1. **macOS Apple Silicon Environment Lock:** Resolve `requirements.txt` on native `arm64` Python 3.12, capture a verified `installed-versions.txt` lockfile, and validate `requirements-experimental.txt` isolation.
2. **Offline Smoke & Network-Denied Testing:** Execute 1–2 minute real Taglish clips in `fast` mode with Wi-Fi/Ethernet disconnected to verify Silero VAD, Pyannote 4, Whisper MLX, and MOSS 8-bit end-to-end.
3. **Private Taglish Benchmarking:** Run `benchmark.py` on representative Zoom, noisy phone, multi-speaker, overlap, and noise-only excerpts against manually labeled references and any legacy WhisperX baseline.
4. **3-Hour Endurance & Recovery Validation:** Test 1-hour and 3-hour recordings on 16 GB M4 hardware, verifying supervisor pause/resume, bounded worker retry, chunk boundary quality, and Pyannote CPU vs. MPS stability.
5. **Browser & Safari QA:** Verify `web/` UI interactions, byte-range audio seeking, auto-save/undo, and `transcript.html` in Safari and Chrome on macOS, plus optional `prosody`, `events`, `emotion`, and `context` stages.

---

## Phase 2: Medium-Term Quality & UX Improvements

- **Correction Export Propagation:** Regenerate `transcript.srt`, `transcript.vtt`, and `transcript.html` from `manual_corrections.json`, plus global speaker rename and persistent undo history in the Web UI.
- **Cached Paginated Reader & Batch UI:** Cache parsed `transcript.json` in `app.py` for faster pagination/search, and surface batch/queue management and per-stage retry in the Web UI.
- **Multi-Track Ingestion:** Support ingesting separate per-participant audio tracks (e.g., Zoom individual recordings) to eliminate speaker confusion and overlap degradation when separate tracks are available.
- **Language-Aware Forced Alignment:** Evaluate optional forced alignment for Taglish segments where native word timestamps are missing (MOSS/Qwen) or drift.

---

## Phase 3: Long-Term Architectural Scaling

- **Windowed / Streaming Global Diarization:** Mitigate whole-file Pyannote memory pressure on 3+ hour recordings via windowed embedding extraction and global agglomerative clustering.
- **System Memory Pressure Telemetry:** Integrate macOS unified-memory pressure monitoring to dynamically adjust chunk sizes before OS OOM kills occur.
- **Cross-Recording Speaker Enrollment (Opt-In):** Optional local speaker profile store so recurring meeting participants can be mapped from `SPEAKER_01` to named profiles offline.
