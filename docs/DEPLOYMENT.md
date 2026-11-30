# Deployment & Environment Setup

**Local Transcript Studio** is deployed locally on a single macOS Apple Silicon workstation. There is no cloud infrastructure (AWS, Vercel, Docker) or CI/CD pipeline in this repository.

---

## 1. Target Hardware & OS Requirements

- **Hardware:** Apple Silicon Mac (targeted at M4, 16 GB unified memory).
- **Architecture:** Native `arm64` (`uname -m` must report `arm64`, not `x86_64`/Rosetta).
- **Disk Space:** 30–50 GB free local SSD space (planning allowance for models, `audio.wav` working copies, `.studio-state/`, and checkpoints).
- **System Dependencies:** `ffmpeg` and `python@3.12` via Homebrew.

---

## 2. Installation Steps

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

> [!NOTE]
> `requirements.txt` is **not** a tested lockfile. Do not install these packages into an existing WhisperX environment. Gradio is no longer required as of `v0.2.0` (`app.py` uses Python's standard library). Pyannote 4 requires compatible PyTorch/TorchCodec and FFmpeg versions.

### Optional Experimental Dependencies

`requirements-experimental.txt` (`funasr`, `tensorflow`, `tensorflow-hub`) may conflict with the core environment. Install in a separate virtual environment or copy if troubleshooting:

```bash
python -m pip install -r requirements-experimental.txt
python setup_models.py --models yamnet emotion
python -m pip freeze > installed-versions.txt
```

---

## 3. Environment Variables

| Variable | Phase | Purpose |
| :--- | :--- | :--- |
| `HF_TOKEN` / `HUGGINGFACE_TOKEN` | Setup (`setup_models.py`) | Read-only Hugging Face token for gated models (`pyannote/speaker-diarization-community-1`). Alternative to `hf auth login`. |
| `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE`, `HF_DATASETS_OFFLINE`, `MODELSCOPE_OFFLINE` | Runtime (auto-set) | Set to `1` by `studio/common.py:offline()`. |
| `HF_HUB_DISABLE_TELEMETRY`, `DO_NOT_TRACK`, `PYANNOTE_METRICS_ENABLED`, `GRADIO_ANALYTICS_ENABLED`, `WANDB_MODE`, `PIP_NO_INDEX`, `PYTORCH_ENABLE_MPS_FALLBACK` | Runtime (auto-set) | Telemetry/index suppression and MPS fallback set automatically by `offline()`. |

---

## 4. Model Preparation (Online Only)

1. Accept terms at `https://huggingface.co/pyannote/speaker-diarization-community-1`.
2. Download core models first:
   ```bash
   python setup_models.py --models whisper diar moss
   ```
3. Add optional benchmark and LLM models:
   ```bash
   python setup_models.py --models turbo qwen llm
   ```
4. To update pinned revisions later, run `python setup_models.py --refresh --models <names>`.

---

## 5. Runtime Execution & Resuming Legacy Jobs

- **Inventory Check:** `python transcribe.py --doctor` prints platform, architecture, Python version, FFmpeg path, free disk GB, installed package versions, and `.studio-model.json` revisions.
- **CLI Execution:** Disconnect network/VPN, keep `output/` outside cloud-synced folders, and run `python transcribe.py <file>`.
- **Local Web Studio:** Run `python app.py` and open `http://127.0.0.1:7860`. Keep the terminal open while jobs run; pause before stopping the server.
- **Resuming v0.1.0 Checkpoints:** `studio/pipeline.py` intentionally pins stage cache signatures to `'0.1.0'` so existing checkpoints resume without recomputation when using **Use existing local file path** with the same original path, output directory, model revisions, and settings (do not use `--restart`). Note that moving the repository or recordings to a different absolute path (e.g., an external SSD) may change path-dependent settings or require pointing to the new file path.
