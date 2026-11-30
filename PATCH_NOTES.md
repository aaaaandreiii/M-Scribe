# Local Transcript Studio v0.2.0 — recovery and UI patch

## Apply to v0.1.0

1. Stop the old application, including any running transcription. Back up the source folder and output/checkpoints. Do not delete or move models, recordings, or output.
2. In Terminal, `cd` to the existing `local_transcript_studio` directory (the one containing `app.py`).
3. Run `git apply --check "$HOME/Downloads/local_transcript_studio_v0.2.0.patch"` then `git apply "$HOME/Downloads/local_transcript_studio_v0.2.0.patch"`. Adjust the patch path if needed. No Git repository is required. Alternatively use `patch -p1` with the downloaded patch on standard input. If the check fails, stop rather than forcing it.
4. Activate the existing virtual environment (`source .venv/bin/activate`) and run `python app.py`. Open `http://127.0.0.1:7860`. No new packages are required for the web UI; keep the previously installed models/dependencies unchanged.

## Resume an older recording

Use **Use existing local file path** and select the original recording. Keep the original output directory, model revisions, package versions, and settings unchanged. For the supplied interrupted job the settings were Taglish, high accuracy, Whisper primary, MOSS verifier, CPU diarization (if original settings used CPU), 120-second chunks, verification denoising off. Keep the original speaker bounds (automatic if not previously constrained), and full optional analysis if desired. Do not use `--restart`. The stage signature intentionally remains on the v0.1.0 checkpoint schema. A different absolute path, parameters, dependency versions, model metadata or modified file contents may cause recomputation. The previous diagnostics are not bundled into this patch.

## Changes

- Standard-library local HTTP server replaces Gradio; lightweight HTML/CSS/JS with system appearance and contextual screens.
- Separate durable job supervisor, bounded retry for explicit worker exit -9/-11/-6, pause/resume, compact status polling and progress after completed verification requests and ASR chunks. No fabricated percentages or remaining-time estimates. Unknown progress is shown as a spinner; health and progress are different signals.
- Clear unused MLX allocator cache after completed verification clips, best effort; preserve inference settings. Basic checkpoint validation, verification item timing/ID checks and quarantine of malformed results. Worker parent-exit watcher. No guarantee against system-wide memory pressure or all OS-level failure modes.
- Core transcript available before optional analysis when newly generated; optional outputs continue sequentially. Previous engine and CLI retained.
- Paginated transcript, search/filter, audio byte-range playback, per-passage auto-save and undo, separate original and corrected TXT, existing original export formats, local file upload and path alternative.

## Validation

19 unit/regression tests passed (14 original + 5 supervisor tests). Python compilation and JavaScript syntax checks passed. Local HTTP integration test passed: static UI, upload, start, status, completion on digital silence, transcript endpoint, byte-range audio, recording history, and cross-origin rejection. The real supplied checkpoint archive was replayed using a model-init sentinel; all 259 saved verification requests were reused, and the next unfinished request would initialize the model. No real model inference was performed during this test. Chromium automation was attempted but navigation was blocked by the environment administrator; actual browser interactions and Safari appearance remain unverified. No Apple Silicon/Metal inference or long-recording memory testing was possible here.

## Remaining scope / limitations

This is a recovery-oriented first implementation of the approved redesign, not full completion of every planned feature. The exact prior freeze is undiagnosed. No system-wide macOS pressure sampling, comprehensive model/dependency preflight, arbitrary-path checkpoint relocation/migration, full job queue/batch UI, global speaker rename, persistent undo history, automatic playback page advancement, fine-grained supplementary insight views or per-stage retry UI is included. Existing CLI batch and underlying analytical/export features remain available. The reader loads a page at a time but the server parses the transcript JSON for each query. Core transcript is published early only for a new transcript; the final export may overwrite an existing machine result for a different configuration, so back up existing outputs and corrections before changing settings. Corrected export is TXT only. Keep the server terminal open; pause before stopping it. Hard termination may require waiting for a surviving pipeline or manually stopping it before retrying. Existing output directories are discovered, but resumption of a legacy job uses the original source path and settings. No accuracy or crash-free guarantees. Test a short real recording on the target Mac before relying on a long recording.
