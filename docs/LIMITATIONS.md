# Known Limitations & Technical Debt

This document proactively records architectural constraints, unvalidated paths, and out-of-scope conditions for `local_transcript_studio` (`v0.1.0`).

---

## 1. Validation & Environment Gaps

- **Unvalidated macOS/Metal Inference:** Logic and orchestration tests pass, but MLX (`whisper`, `turbo`, `moss`, `qwen`, `llm`), Silero VAD on real speech, Pyannote 4, YAMNet, and `emotion2vec+` have **not** been executed on macOS/Metal in the creation environment.
- **No Lockfile:** `requirements.txt` lists unpinned packages; `requirements-experimental.txt` (`funasr`, `tensorflow`, `tensorflow-hub`) may conflict with core packages.
- **No Real Taglish Benchmarks Yet:** No measured Taglish WER/cpWER/DER or 3-hour Apple Silicon M4 endurance numbers exist yet.

---

## 2. Audio, Diarization & ASR Bottlenecks

- **Whole-File Diarization Memory Risk:** While ASR runs in chunked subprocesses with automatic OOM splitting (down to `15s`), Pyannote diarization runs on the **entire** `audio.wav` in one pass. On 1–3 hour recordings with 16 GB unified memory, whole-file diarization is the primary OOM risk.
- **Mono First-Stream Mix Only:** `ffmpeg` extracts only `0:a:0` mixed to 16 kHz mono. Multi-track recordings (e.g., per-participant Zoom tracks) are not ingested separately or reconciled.
- **No Source Separation / Overlap Recovery:** Simultaneous speech is detected and flagged (`overlap`), but overlapping voices are not separated and may remain garbled or misattributed.
- **No External Forced Alignment:** Whisper uses native word timestamps; MOSS segment timing and Qwen coarse chunk timing are preserved without external forced alignment.
- **Chunk Boundary Artifacts:** Segments without word timestamps that span chunk boundaries can lose or duplicate text (flagged with `chunk_boundary_review`). Chunk defaults were shortened (`120s` MOSS, `30s` Qwen) to mitigate this.
- **Hallucinations & Uncalibrated Heuristics:** Raw ASR may still hallucinate on noise or low-volume speech; an absence of review flags does not prove transcript accuracy.

---

## 3. Analysis, Review & Security Scope

- **Unverified LLM Cleaning & Observations:** `Qwen3-4B-Instruct-2507-4bit` processes 20-turn batches; semantic fidelity is not guaranteed, and no global meeting summary is generated.
- **Relative Prosody & Uncalibrated Emotion/Events:** Prosody cues are relative to each speaker's own recorded turns (requiring `>= 5` valid turns) and are distorted by AGC/noise. Emotion and YAMNet scores are not calibrated probabilities.
- **Manual Corrections Do Not Propagate:** Saving `manual_corrections.json` generates `transcript.corrected.txt`, but does **not** regenerate `.srt`/`.vtt`/`.html`, and corrections are not automatically reapplied if settings change and turn IDs shift.
- **Not an OS Sandbox:** Python's `sys.addaudithook` blocks Python socket/DNS calls, but native C/C++ libraries or external processes could bypass it unless the machine is physically disconnected from the network.
- **Ordinary File Deletion:** Deleting a job directory does not perform secure cryptographic erasure of `audio.wav` or checkpoints.
