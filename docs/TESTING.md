# Testing & Benchmarking

---

## 1. Automated Test Breakdown

Tests live in `tests/test_studio.py` (`LogicTests`, 14 tests) and `tests/test_supervisor.py` (`SupervisorTests`, 5 tests). They cover pure orchestration, timestamp/speaker logic, atomic I/O, network isolation, benchmark scoring, silence resume, and supervisor lifecycle. **No ML model inference is executed by the unit test suite.**

### `tests/test_studio.py` (14 Tests)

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

### `tests/test_supervisor.py` (5 Tests)

| Test Method | Category | What It Verifies |
| :--- | :--- | :--- |
| `test_progress_persistence` | Unit | Parses `Progress 259/731` and persists state across `Supervisor` reload. |
| `test_pause_resume` | Unit | Rejects concurrent `start()`, transitions through `paused` on `pause()`, and completes on `resume()`. |
| `test_interrupted_restart` | Unit | Marks leftover `running` state in `job.json` as `interrupted` on startup. |
| `test_invalid_settings` | Unit | Rejects `maximum` mode when `verify_backend` equals `backend`. |
| `test_bounded_retry` | Unit | Retries once (`attempt == 1`) on `failed (exit -9)` before settling on `failed`. |

### Observed Validation Results

- **Unit Test Suite (`.venv/bin/python -m unittest discover -s tests -v`):** `Ran 19 tests in 2.866s — OK`.
- **Recorded `v0.2.0` Patch Validation (`TEST_RESULTS.txt` & `PATCH_NOTES.md`):**
  - 19 unittest cases: **PASS**
  - Python compile & JavaScript syntax (`node --check`): **PASS**
  - Local HTTP integration with digital silence (static UI, upload, start, status, completion, transcript, byte-range audio, history, cross-origin rejection): **PASS**
  - Supplied checkpoint archive replay: **PASS** (`259/731` verification requests loaded; next unfinished request reached model initialization sentinel; no ML inference)
  - Chromium end-to-end automation: **BLOCKED** by environment policy (`ERR_BLOCKED_BY_ADMINISTRATOR`)
  - Apple Silicon MLX/Metal, Safari appearance, and real recording endurance: **NOT TESTED**

---

## 2. Code Coverage & Load Testing

- **Code Coverage:** No coverage tool (e.g., `coverage.py`) is currently configured or reported.
- **Load / Frontend Benchmarks:** Not applicable. `app.py` is a single-user localhost server; no k6 or Lighthouse benchmarks exist.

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
