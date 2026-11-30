# Business Case & Value Proposition

**Target Audience:** Non-technical stakeholders, prospective clients, and decision-makers.

---

## 1. Problem Statement

Organizations, researchers, legal/compliance teams, and media producers in the Philippines and across Southeast Asia frequently record 1–3 hour meetings, interviews, and focus group discussions in **Taglish** (code-switched Tagalog and English). Existing transcription options force a painful trade-off:

1. **Cloud Transcription APIs:** Expose sensitive, confidential, or regulated audio to third-party servers, incur recurring per-minute costs, and often struggle with Taglish code-switching and Filipino discourse particles (*po*, *naman*, *sige*, *wait lang*).
2. **Naive Local Scripts:** Single-pass local scripts frequently crash with Out-Of-Memory (OOM) errors on 16 GB laptops during multi-hour files, lose progress on interruption, misattribute speakers during overlapping talk, or silently hallucinate text without flagging uncertainty.

**Local Transcript Studio** solves this by running an accuracy-first, resumable, multi-stage transcription and quality-review pipeline **entirely on local Apple Silicon hardware**—with zero cloud dependency and zero per-minute API fees.

---

## 2. Business Impact & ROI

| Value Driver | How Local Transcript Studio Delivers |
| :--- | :--- |
| **Zero Cloud Data Exposure** | Audio never leaves the machine during processing. Offline environment flags, a runtime network guard, and localhost-only HTTP origin/token checks protect confidential client, HR, legal, or medical recordings. |
| **Elimination of Per-Minute API Fees** | After initial hardware and one-time model downloads, marginal cost per hour of transcription is **$0**—making 100+ hours/month of long-form transcription economically trivial. |
| **Reduced Human Review Time** | Reviewers can inspect the core transcript as soon as it is ready (before optional analysis finishes) and use `transcript.enriched.txt`, review filters, and `quality_report.json` to jump directly to flagged turns. |
| **Preserved Taglish Nuance** | Conservative cleaning rules strip only unambiguous English hesitations (*um*, *uh*, *erm*) while preserving meaningful Filipino particles, negation, and hedging. |
| **Resilience to Interruptions** | A durable job supervisor (`studio/supervisor.py`), SQLite stage tracking, and atomic chunk checkpoints allow pause/resume, bounded automatic crash recovery, and resumption across browser refreshes or restarts. |

---

## 3. Core User Personas

| Persona | Primary Need | Key Capabilities Used |
| :--- | :--- | :--- |
| **Qualitative Researcher / Journalist** | Accurate Taglish interviews with clear speaker attribution and timestamps for coding and quoting. | `accuracy` mode, Web UI paginated reader with audio seeking, auto-saved inline edits & `corrected.txt` export. |
| **Legal, Compliance, or HR Reviewer** | Strict offline privacy for sensitive internal or client recordings, plus an audit trail of raw vs. cleaned text. | Offline network guard, immutable `transcript.verbatim.txt`, separate `manual_corrections.json`, `quality_report.json`. |
| **Operations / Meeting Analyst** | Batch processing of multi-hour Zoom/team recordings with speaking-time breakdowns and contextual notes. | CLI `--batch` directory mode, `conversation_analysis.md` (speaker seconds, overlap, LLM observations). |
| **Technical Evaluator / ML Engineer** | Objective comparison of local ASR backends (`whisper`, `turbo`, `moss`, `qwen`) on private Taglish audio. | `benchmark.py` (`WER`, `cpWER`, `DER`, wall-clock timing) against manually labeled JSON references. |

---

## 4. User-Facing Feature Matrix

| Capability | Business Benefit | Output / Interface |
| :--- | :--- | :--- |
| **Lightweight Web Studio (`app.py`)** | Non-CLI users can upload or select local files, pause/resume jobs, filter flagged turns, and edit inline with auto-save and undo. | Local HTTP server on `127.0.0.1:7860` (`web/`) |
| **Early Core Transcript** | Users can read and review the core transcript immediately while optional acoustic/emotion/LLM stages finish in the background. | `transcript.json` + Web UI |
| **Interactive HTML Player** | Portable, zero-dependency audio-synced verification with speaker filtering and text search. | `transcript.html` |
| **Multi-Model Cross-Check** | Second ASR backend re-checks uncertain or uncovered regions to surface potential misrecognitions. | `quality_report.json` (`alternatives`) |
| **Subtitle & Diarization Exports** | Ready-to-use formats for video editing, captioning, and downstream analytics. | `transcript.srt`, `transcript.vtt`, `speakers.rttm` |

---

## 5. Operational Cost Efficiency Model

- **Licensing & Infrastructure:** Open-source Python orchestration using standard-library HTTP serving (zero third-party UI server dependencies); no SaaS seats, no cloud GPU rentals, and no metered storage. (Note: Third-party model weights carry their own respective licenses which must be reviewed for commercial use.)
- **Hardware Footprint:** Engineered specifically for consumer/prosumer **Apple Silicon M4 with 16 GB unified memory** and 30–50 GB of local SSD space, avoiding dedicated enterprise GPU servers.
- **Sequential Memory Isolation:** Models are loaded and unloaded in isolated subprocesses per stage rather than held simultaneously in RAM, maximizing throughput on 16 GB machines.
