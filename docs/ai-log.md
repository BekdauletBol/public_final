# AI usage log

This file records how AI tools were used in the public.safe diploma / Capstone project,
as required by the Capstone syllabus (academic integrity, AI Use Statement).
Only key prompts are kept: the ones whose output went into the repository or a submitted report.
AI assistants were used at every stage (M0-M6, the research work, the probation-period-1 report, PA1);
prompts from before December 2026 were not saved, so those stages are listed in the summary by milestone and commits.
Every AI-assisted result listed here was reviewed by the author, who can explain and reproduce it.

## Summary

| Tool | Used for | Affected work |
|---|---|---|
| Claude Opus 5.6 (Anthropic) | PA2: webhook alert code, tests and benchmark; ADR 0012-0013; diagrams; PA2 report draft | See the log entry of 2026-12-22 |
| Claude Opus 5.5 (Anthropic) | PA1: drafting the Capstone report, checking sources for the comparison matrix, this log, amendment to the E1 criterion | PA1 report (sections 1-5, AI Use Statement), `docs/ai-log.md`, `docs/EVALUATION.md` (amendment 1) |
| AI assistants | Research work and probation-period-1 report: drafting and editing text, analysis support | Research paper; `docs/report/SE-2405_Bolatov_ProbPeriod1.pdf` |
| AI assistants | M0-M4: code generation, debugging, tests, documentation | `backend/`, `frontend/`, tests, `docs/`; commits 794e733 to 62caa94 (10 Oct 2026) |
| Claude Opus 5.5 (Anthropic) | M5-M6: evaluation harness and metric fixes, JSON logging, API reference, soak test, results docs | Commits ba6ec50, a1e25a8, c666aae, 0be9b8a, 64b55db, 430f5a1 (5 Nov 2026), each with a `Co-Authored-By` trailer |

## Log

| Date | Tool | Purpose | Key prompt (short) | What was used | Affected files / sections | How verified |
|---|---|---|---|---|---|---|
| 2026-12-12 | Claude Opus 5.5 | Read the PA1 assignment and list what it requires | "изучи [PA1_Capstone.docx] и скажи что надо сделать" | Checklist of required report sections and submission items | None (planning only) | Checked against the assignment text |
| 2026-12-12 | Claude Opus 5.5 | Draft the PA1 report for public.safe | "надо репорт сделать" / "сделай" | Report structure, text and tables built from repository documents (README, EVALUATION.md, ADRs, probation-period-1 report); comparison matrix of 5 related solutions | PA1 report: charter, prior work, related work, baseline and stack, conclusion, references | Repository facts checked against the repo; vendor pages and papers (Brigade, Axis, Frigate, Maltezos 2022, Cob-Parro 2021, Ultralytics docs, MOT17) opened and checked in Dec 2026 |
| 2026-12-13 | Claude Opus 5.5 | Create this AI usage log | "сделай это за меня" | Initial version of this file | `docs/ai-log.md` | Reviewed by the author |
| 2026-12-13 | Claude Opus 5.5 | Update the PA1 report after finding branch m5-m6-evaluation-hardening | "да" (update the report with the M5/M6 branch) | Prior-work boundary moved to commit 430f5a1; course objectives, MVP, scope and success criteria rewritten; results of the MOT17 sanity run and E5 quoted from docs/EVALUATION.md | PA1 report sections 1, 2, 3.2, 3.4, 4, 5 | Numbers checked against docs/EVALUATION.md, README and DEMO_CHECKLIST on the branch |
| 2026-12-13 | Claude Opus 5.5 | Apply review comments on the PA1 report | Review list: AI statement, SC9 sources, Frigate comparison, risk definition, base commit | Risk definition, survey question and distribution, alert-latency criterion, SC9 limited to MOT17 + own recordings, Frigate subsection, separate measured column for YOLO, full AI Use Statement | PA1 report sections 1, 3, 4, 5, AI Use Statement; `docs/ai-log.md`; `docs/EVALUATION.md` amendment 1 on branch m5-m6-evaluation-hardening | Survey figures checked against the survey chart in `docs/report/src/img/`; AI-assisted commits listed from `git log` trailers |
| 2026-12-22 | Claude Opus 5.6 | PA2: webhook alert proof of concept and PA2 report | "выполни этот ассаймент" (PA2_Capstone.docx) | Alert dispatcher, its wiring and configuration, 17 tests, latency benchmark, ADR 0012-0013, updated diagrams, draft of the PA2 report (SRS, risks, plan) | `backend/publicsafe/worker/alerts.py`, `config.py`, `main.py`, `ws/hub.py`, `core/state_machine.py`; `backend/tests/unit/test_alerts.py`, `tests/integration/`, `tests/load/run_alert_latency.py`; `docs/adr/`, `docs/diagrams/`, `docs/OPERATIONS.md` | New tests and `make test-alerts` run by the assistant on Linux; author's run on macOS (2026-12-23): benchmark PASS, 278 tests passed, 1 failed; author read `worker/alerts.py`, ADR 0012 and ADR 0013 |
| 2026-12-23 | Claude Opus 5.6 | Fix the failure found by the macOS run | Author's terminal log of `make test` and `make test-alerts` | Webhook URLs with `user:password@` are refused at startup; 1 test corrected, 1 added | `backend/publicsafe/config.py`, `backend/tests/unit/test_alerts.py`, `docs/adr/0013` | Alert tests on Linux; author's rerun on macOS: 279 passed, 1 failed (login timing test, not alerts) |
| 2026-12-23 | Claude Opus 5.6 | Make the login timing test independent of machine load | Author's terminal log of `make test` | The two request groups are interleaved; the 20 % limit is unchanged | `backend/tests/security/test_login_security.py` | Passes repeatedly on Linux and still fails when the dummy hash check is removed; author's rerun on macOS: 280 passed, 0 failed |

## How to add an entry

Add one row per task where AI output was kept: date, tool and model, purpose, a short version of the key prompt,
what was used, which files or report sections changed, and how the result was checked (tests, review, sources).
