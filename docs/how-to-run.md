# How to Run

## Quick Launch (macOS Apple Silicon)

1. Double-click `launch_studio.command` in the project folder.
   - If macOS shows an "unidentified developer" warning the first time, **Right-click → Open** once.
   - On first run, it installs any missing prerequisites (Homebrew, FFmpeg, Python 3.12), creates `.venv`, installs dependencies, guides you through Hugging Face login, downloads the core models (`whisper`, `diar`, `moss`), and opens `http://127.0.0.1:7860` in your browser.

## Manual Launch

1. Go to the project folder:
   ```bash
   cd "/path/to/Meeting-Transcription"
   ```

2. Activate the virtual environment:
   ```bash
   source .venv/bin/activate
   ```

3. Start the app:
   ```bash
   python app.py
   ```

4. Open `http://127.0.0.1:7860` in your browser.
