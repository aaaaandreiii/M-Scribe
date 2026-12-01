#!/bin/zsh
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
URL="http://127.0.0.1:7860"
VENV_PY="$PROJECT_DIR/.venv/bin/python"
DEPS_MARKER="$PROJECT_DIR/.venv/.studio-deps-installed"

pause_on_error() {
  local exit_code=$?
  if [[ $exit_code -ne 0 ]]; then
    echo ""
    echo "Something went wrong (exit code $exit_code)."
    echo "If you need help, screenshot this window."
    read -k 1 "?Press any key to close..."
    echo ""
  fi
}
trap pause_on_error EXIT

cd "$PROJECT_DIR"

# 1. If Studio is already running, just open it in the browser.
if lsof -iTCP:7860 -sTCP:LISTEN -t >/dev/null 2>&1; then
  echo "Local Transcript Studio is already running. Opening $URL..."
  open "$URL"
  exit 0
fi

# 2. Verify Apple Silicon (arm64)
if [[ "$(uname -m)" != "arm64" ]]; then
  echo "Warning: This app is designed for Apple Silicon (M-series) Macs."
  echo "Detected architecture: $(uname -m)"
  read -r "?Press Enter to continue anyway, or Ctrl+C to cancel..."
fi

# 3. Ensure Homebrew, ffmpeg, and Python 3.12 are installed
if ! command -v brew >/dev/null 2>&1; then
  if [[ -x "/opt/homebrew/bin/brew" ]]; then
    eval "$(/opt/homebrew/bin/brew shellenv)"
  else
    echo "Homebrew is required to install FFmpeg and Python 3.12."
    echo "Press Enter to install Homebrew (you may be asked for your Mac password)..."
    read -r
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    eval "$(/opt/homebrew/bin/brew shellenv)"
  fi
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "Installing FFmpeg..."
  brew install ffmpeg
fi

PYTHON312=""
if [[ -x "/opt/homebrew/bin/python3.12" ]]; then
  PYTHON312="/opt/homebrew/bin/python3.12"
elif command -v python3.12 >/dev/null 2>&1; then
  PYTHON312="$(command -v python3.12)"
else
  echo "Installing Python 3.12..."
  brew install python@3.12
  PYTHON312="/opt/homebrew/bin/python3.12"
fi

# 4. Create .venv and install Python dependencies on first run
if [[ ! -x "$VENV_PY" ]]; then
  echo "Creating Python virtual environment (.venv)..."
  "$PYTHON312" -m venv "$PROJECT_DIR/.venv"
fi

if [[ ! -f "$DEPS_MARKER" ]]; then
  echo "Installing required packages (first-time setup, this may take a few minutes)..."
  "$VENV_PY" -m pip install --upgrade pip
  "$VENV_PY" -m pip install -r "$PROJECT_DIR/requirements.txt"
  "$VENV_PY" -m pip freeze > "$PROJECT_DIR/installed-versions.txt"
  touch "$DEPS_MARKER"
fi

# 5. Download core models (whisper, diar, moss) if not yet prepared
needs_models=0
for m in whisper diar moss; do
  if [[ ! -f "$PROJECT_DIR/models/$m/.studio-model.json" ]]; then
    needs_models=1
    break
  fi
done

if [[ $needs_models -eq 1 ]]; then
  echo ""
  echo "=== First-Time Model Setup ==="
  free_gb=$(df -g "$PROJECT_DIR" | awk 'NR==2 {print $4}')
  if [[ -n "$free_gb" && "$free_gb" -lt 20 ]]; then
    echo "Warning: Only ${free_gb} GB free disk space detected (20-50 GB recommended for models)."
    read -r "?Press Enter to continue anyway, or Ctrl+C to cancel..."
  fi

  # Check if Hugging Face token is already configured
  if ! "$VENV_PY" -c "from huggingface_hub import get_token; import sys; sys.exit(0 if get_token() else 1)" 2>/dev/null; then
    echo "A free Hugging Face account + Read token is needed once to download the speaker diarization model."
    echo ""
    echo "Opening two pages in your browser:"
    echo "  1) Pyannote model page -> sign in and click 'Agree and access repository'"
    echo "  2) Hugging Face token page -> create a 'Read' token and copy it"
    echo ""
    open "https://huggingface.co/pyannote/speaker-diarization-community-1"
    open "https://huggingface.co/settings/tokens/new?tokenType=read"

    while true; do
      read -rs "HF_INPUT?Paste your Hugging Face Read token here (input is hidden) and press Enter: "
      echo ""
      HF_INPUT="${HF_INPUT//[[:space:]]/}"
      if [[ -z "$HF_INPUT" ]]; then
        echo "Token cannot be empty. Please try again."
        continue
      fi
      if "$VENV_PY" -c "import huggingface_hub, sys; huggingface_hub.login(token=sys.argv[1], add_to_git_credential=False)" "$HF_INPUT"; then
        export HF_TOKEN="$HF_INPUT"
        echo "Hugging Face login saved."
        break
      else
        echo "Login failed. Please check the token and try again."
      fi
    done
  fi

  echo "Downloading core models (whisper, diar, moss)..."
  while ! "$VENV_PY" "$PROJECT_DIR/setup_models.py" --models whisper diar moss; do
    echo ""
    echo "Model download did not complete."
    echo "If it failed on 'diar', make sure you clicked 'Agree and access repository' on the Pyannote page."
    open "https://huggingface.co/pyannote/speaker-diarization-community-1"
    read -r "?Press Enter to retry model download, or Ctrl+C to cancel..."
  done
fi

# 6. Open browser once the local server starts listening, then run app.py
(
  for _ in {1..50}; do
    if lsof -iTCP:7860 -sTCP:LISTEN -t >/dev/null 2>&1; then
      open "$URL"
      exit 0
    fi
    sleep 0.2
  done
) &

echo ""
echo "Starting Local Transcript Studio..."
"$VENV_PY" "$PROJECT_DIR/app.py"
