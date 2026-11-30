# Testing & Benchmarking

---

## 1. Automated Test Breakdown

Tests live in `tests/test_studio.py` (`unittest.TestCase` class `LogicTests`) and cover pure orchestration, timestamp/speaker logic, atomic I/O, network isolation, benchmark scoring, and end-to-end silence resume. **No ML model inference is executed by the unit test suite.**

| Test Method | Category | What It Verifies |
| :--- | :--- | :--- |
| `test_silence` | Unit | `chunks()` returns `[]` when VAD speech list is empty. |
| `test_chunk_ownership` | Unit | Word-midpoint ownership splits boundary segments cleanly across chunks. |
| `test_global_timestamps` | Unit | `normalize_segments()` offsets segment and word timestamps to global audio time. |
| `test_speaker_split` | Unit | `annotate()` splits a single ASR segment into multiple speaker turns at word boundaries. |
| `test_overlap_three` | Unit | Detects simultaneous 3-speaker overlap and sets `overlap` flag. |
| `test_no_fake_overlap` | Unit | Consecutive (non-simultaneous) speakers in a segment do not trigger `overlap_speakers`. |
| `test_uncovered` | Unit | `uncovered()` reports VAD speech gaps `>= 1.5s` without transcript text. |
| `test_stamp_carry` | Unit | `stamp(59.9999)` rounds millisecond carry-over to `00:01:00.000`. |
| `test_clean_particles` | Unit | `conservative_clean()` removes `Um,` while preserving Filipino particles (`hindi naman po.`). |
| `test_metrics_permutation` | Unit | `benchmark.score()` yields `0` WER/cpWER/DER under permuted speaker labels. |
| `test_metrics_missed` | Unit | `benchmark.score()` yields `1.0` WER and DER when hypothesis is empty. |
| `test_atomic_json` | Integration | `write()` / `read()` atomic temp-file round-trip with Unicode Taglish text. |
| `test_network_guard` | Integration | `offline()` raises `PermissionError` on `socket.create_connection` in a subprocess. |
| `test_silence_pipeline_resume` | End-to-End | Runs `transcribe.py` twice on a 1-second silent WAV (requires `ffmpeg`), verifying `Resumed vad` and empty turns. |

### Observed Test Results

- **Recorded Baseline (`TEST_RESULTS.txt`):** `Ran 14 tests in 5.703s — OK`. GUI startup verified (`HTTP 200` on `127.0.0.1:7860` with Gradio `6.5.1` on Linux; no ML inference run).
- **Current Environment Check (without `.venv` / `scipy`):** Running `python3 -m unittest discover -s tests -v` passed 12/14 tests and errored on `test_metrics_permutation` and `test_metrics_missed` with `ModuleNotFoundError: No module named 'scipy'`. Install `requirements.txt` in `.venv` before running the full suite.

---

## 2. Code Coverage & Load Testing

- **Code Coverage:** No coverage tool (e.g., `coverage.py`) is currently configured or reported.
- **Load / Frontend Benchmarks:** Not applicable. `app.py` is a single-user localhost Gradio app (`default_concurrency_limit=1`); no k6 or Lighthouse benchmarks exist.

---

## 3. Accuracy & Performance Benchmarking (`benchmark.py`)

`benchmark.py` evaluates local ASR backends against a manually verified JSON reference (`reference.example.json` shows the schema):

```bash
# Benchmark multiple backends on a private excerpt
python benchmark.py excerpt.m4a --reference my_reference.json --backends moss whisper turbo qwen --output benchmark_results.json

# Score an existing baseline JSON (e.g., original WhisperX output)
python benchmark.py --reference my_reference.json --hypothesis /path/to/original/audio.json --output baseline_results.json
```

### Metrics Reported
- **WER:** Casefolded word edit distance (punctuation ignored, apostrophes retained).
- **cpWER:** Concatenated minimum-permutation speaker WER via `scipy.optimize.linear_sum_assignment`.
- **DER:** Diarization Error Rate (no collar, simultaneous overlap included; `miss_seconds`, `false_alarm_seconds`, `confusion_seconds`).
- **Elapsed Wall Time:** Includes setup and checkpoint reuse; clear `benchmarks/jobs/` for fresh timing.
- **Memory Note:** Workers log `ru_maxrss` (`Worker peak RSS`), which does not reflect total Apple Silicon unified memory; monitor total pressure in **Activity Monitor**.
