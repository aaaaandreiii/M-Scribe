# Local Transcript Studio

**Offline-first, accuracy-focused Taglish transcription and speaker diarization for Apple Silicon Macs.**

Local Transcript Studio (`0.1.0` — implementation preview) is a standalone Python CLI and local Gradio web application designed for transcribing 1–3 hour Tagalog-English (Taglish) recordings with 4–6 speakers on Apple Silicon (M4, 16 GB unified memory) without sending audio to any cloud service.

> [!WARNING]
> **Implementation Preview:** Logic and orchestration unit tests pass, but actual MLX/Pyannote/YAMNet/emotion2vec+/LLM model inference has not yet been validated on macOS/Metal. Run the acceptance benchmarks before relying on outputs as verified transcripts.

---

## Hero Features

- **100% Local & Offline-First Execution:** Downloads pinned Hugging Face/TFHub model revisions once via `setup_models.py`, then enforces offline environment variables, restricts FFmpeg to `file,pipe` protocols, and installs a Python `sys.addaudithook` network guard during processing.
- **Resumable, Memory-Safe Chunked Pipeline:** Runs each stage (`vad`, `diar`, `asr`, `verify`, `prosody`, `events`, `emotion`, `context`) in an isolated subprocess with SQLite stage tracking (`jobs.sqlite`), atomic JSON checkpoints, and automatic chunk-splitting on MLX out-of-memory errors.
- **Multi-Backend ASR & Cross-Verification:** Supports `whisper` (`whisper-large-v3-mlx`), `turbo` (`whisper-large-v3-turbo`), `moss` (`MOSS-Transcribe-Diarize-MLX-8bit`), and `qwen` (`Qwen3-ASR-1.7B-8bit`), with `balanced`, `accuracy`, and `maximum` verification modes that flag disagreements for human review without silently overwriting primary text.
- **Global Speaker Diarization & Overlap Tracking:** Uses `pyannote/speaker-diarization-community-1` across the full recording for consistent speaker IDs (`SPEAKER_01`, etc.), splitting multi-speaker segments at word boundaries and flagging simultaneous speech.
- **Rich Local Exports & Interactive Review:** Generates verbatim, cleaned, and enriched transcripts, `.srt`/`.vtt` subtitles, `.rttm` diarization, `quality_report.json`, and a zero-dependency `transcript.html` player with synchronized audio seeking, plus a Gradio review UI for saving separate `manual_corrections.json` edits.

---

## Quickstart

### 1. Prerequisites & Installation (macOS Apple Silicon)

Ensure you are running native `arm64` Python (not Rosetta) with Homebrew FFmpeg and Python 3.12:

```bash
brew install ffmpeg python@3.12
cd /path/to/local_transcript_studio
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip freeze > installed-versions.txt
python transcribe.py --doctor
```

### 2. Download Models (Online Step Only)

Accept the model terms at `https://huggingface.co/pyannote/speaker-diarization-community-1`, authenticate with `hf auth login` (or set `HF_TOKEN`), and download the core models:

```bash
python setup_models.py --models whisper diar moss
```

Optional benchmark and contextual models:

```bash
python setup_models.py --models turbo qwen llm
```

### 3. Disconnect & Run Offline Smoke Test

Disconnect Wi-Fi/Ethernet and VPN, then run the logic tests and a short 1–2 minute test clip:

```bash
python -m unittest discover -s tests -v
python transcribe.py /path/to/short_taglish.m4a --mode fast --analysis none
```

### 4. Run Full Transcription or Launch Local GUI

```bash
# CLI (default: accuracy mode, full analysis, Whisper primary + MOSS verify)
python transcribe.py meeting.m4a

# Local Gradio Web UI (http://127.0.0.1:7860)
python app.py
```

---

## Documentation Index

| Document | Audience | Purpose |
| :--- | :--- | :--- |
| [FEATURES.md](FEATURES.md) | Technical Panel, Devs, QA | Exhaustive functional catalog, inputs/outputs, flags, and edge cases |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Developers, Architects | System design, Mermaid data-flow & schema diagrams, stage isolation |
| [API.md](API.md) | Developers, Integrators | CLI flags, Gradio callbacks, worker IPC, and JSON/output schemas |
| [SECURITY.md](SECURITY.md) | Security, Compliance | Offline network guard, localhost posture, data handling, reporting |
| [DEPLOYMENT.md](DEPLOYMENT.md) | DevOps, End Users | Apple Silicon setup, model preparation, environment variables |
| [TESTING.md](TESTING.md) | QA, Developers | Unit test breakdown, benchmark utility (`WER`, `cpWER`, `DER`) |
| [LIMITATIONS.md](LIMITATIONS.md) | Engineering, Stakeholders | Known bottlenecks, unvalidated paths, and out-of-scope items |
| [ROADMAP.md](ROADMAP.md) | Product, Engineering | Short-term validation checklist and long-term scaling plans |
| [BUSINESS.md](BUSINESS.md) | Stakeholders, Clients | Problem statement, personas, ROI, and commercial value |
| [CHANGELOG.md](CHANGELOG.md) | All | Version history and release notes |
