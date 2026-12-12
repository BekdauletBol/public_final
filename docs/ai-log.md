# AI usage log

This file records how AI tools were used in the public.safe diploma / Capstone project,
as required by the Capstone syllabus (academic integrity, AI Use Statement).
Only key prompts are kept: the ones whose output went into the repository or a submitted report.
Every AI-assisted result listed here was reviewed by the author, who can explain and reproduce it.

## Summary

| Tool | Used for | Affected work |
|---|---|---|
| Claude Opus 5.5 (Anthropic) | Drafting the PA1 Capstone report; checking sources for the comparison matrix; creating this log | PA1 report (sections 1-5), `docs/ai-log.md` |
| _[to complete]_ | _[code generation, debugging, tests, documentation, translation]_ | _[files / milestones]_ |

## Log

| Date | Tool | Purpose | Key prompt (short) | What was used | Affected files / sections | How verified |
|---|---|---|---|---|---|---|
| 2026-12-12 | Claude Opus 5.5 | Read the PA1 assignment and list what it requires | "изучи [PA1_Capstone.docx] и скажи что надо сделать" | Checklist of required report sections and submission items | None (planning only) | Checked against the assignment text |
| 2026-12-12 | Claude Opus 5.5 | Draft the PA1 report for public.safe | "надо репорт сделать" / "сделай" | Report structure, text and tables built from repository documents (README, EVALUATION.md, ADRs, probation-period-1 report); comparison matrix of 5 related solutions | PA1 report: charter, prior work, related work, baseline and stack, conclusion, references | Repository facts checked against the repo; vendor pages and papers (Brigade, Axis, Frigate, Maltezos 2022, Cob-Parro 2021, Ultralytics docs, MOT17) opened and checked in Dec 2026 |
| 2026-12-13 | Claude Opus 5.5 | Create this AI usage log | "сделай это за меня" | Initial version of this file | `docs/ai-log.md` | Reviewed by the author |
| 2026-12-13 | Claude Opus 5.5 | Update the PA1 report after finding branch m5-m6-evaluation-hardening | "да" (update the report with the M5/M6 branch) | Prior-work boundary moved to commit 430f5a1; course objectives, MVP, scope and success criteria rewritten; results of the MOT17 sanity run and E5 quoted from docs/EVALUATION.md | PA1 report sections 1, 2, 3.2, 3.4, 4, 5 | Numbers checked against docs/EVALUATION.md, README and DEMO_CHECKLIST on the branch |
| _[date]_ | _[tool]_ | _[purpose]_ | _[short prompt]_ | _[what was used]_ | _[files]_ | _[tests passed / reviewed]_ |

## How to add an entry

Add one row per task where AI output was kept: date, tool and model, purpose, a short version of the key prompt,
what was used, which files or report sections changed, and how the result was checked (tests, review, sources).
