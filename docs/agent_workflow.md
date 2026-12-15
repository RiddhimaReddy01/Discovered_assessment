# Agent Workflow and Mistakes Caught

## How the work was decomposed

The pipeline was built across four sessions spanning two days. At each stage I kept specific decisions to myself and delegated implementation to the agent.

**What I kept control of:**

- **Adversarial test design** — I wrote all 13 test cases from first principles before the agent ran any of them. The agent had no input on what edge cases to cover; I chose the scenarios most likely to silently corrupt data: anonymous candidate collisions, Excel header detection, boundary days, over-deduplication, performance at scale.
- **Routing logic** — the agent's first routing table sent data quality rows with an assigned manager to the office manager. I caught and corrected this: *assignment takes priority over issue type — if a manager is on record, they get the row regardless of whether it is stuck or a data issue.* The agent updated `docs/feedback_revision.md` to the corrected table.
- **Output format spec** — I defined the exact file structure, tab names, email subjects, and what goes to whom. The agent asked 6 clarifying questions (CSV vs xlsx, office manager email source, empty Tab 2 behaviour, date format). I answered each; the agent wrote the spec.
- **Design decisions** — I chose the `assign` sub-command over two alternatives the agent offered, and refined the interaction from "one candidate at a time" to "grouped by job title" after the agent's first proposal.
- **Feedback interpretation** — when the judge's feedback arrived, I decomposed it myself into three specific gaps before the agent read it: privacy leak risk, residual manual work, and unhandled exception rows. The agent confirmed and elaborated; it did not drive the analysis.

**What the agent did:**

- Read all pipeline files and surfaced D1–D4 code defects in the first session
- Ran the adversarial suite and reported the two initial failures (A2, A7)
- Implemented fixes for each confirmed defect after I described the root cause and the fix
- Implemented `router.py`, `writer.py` Phase 2 changes, `emailer.py`, and the `assign` sub-command
- Wrote unit and integration tests for new modules

---

## Catching mistakes — the A2/A7 failure

Before running any code I designed 8 adversarial tests targeting the most likely silent-failure modes. Two failed on the first run.

**A2 — Silent merge of anonymous candidates** (`tests/adversarial_run.py`)

This test sends two candidates through with whitespace names and blank emails, both applying to the same job. The deduplicator should keep two rows. Instead it merged them into one — both candidates became invisible in the output, replaced by a single conflict record. Root cause: `deduplicator.py:17` — the dedup key `(email_norm or name_norm, job_norm)` resolved to `("", job_norm)` for both rows, so they collided on a blank key. I directed the fix: when the key resolves to blank, fall back to row-index as tie-breaker instead of silently merging. Regression test added.

**A7 — Excel all-None header row consumed as column names** (`tests/adversarial_run.py`)

This test opens an Excel file with a leading empty row before the actual header. The agent's reader took that empty row as the header, producing column names `['', '', '', '', '', '']` and misreading every data row that followed. Root cause: `reader.py` — `next(raw_rows)` unconditionally consumed the first row as headers. I directed the fix: skip leading all-None rows before consuming the header. Regression test added.

---

## All bugs found across sessions

| ID | Category | What the agent produced | What was wrong | Fixed in |
|---|---|---|---|---|
| A2 | Deduplication | Merged two distinct anonymous candidates into one row | Blank dedup key collapsed distinct people on same job | `fb42474` |
| A7 | Excel ingestion | Column names `['', '', '', '', '', '']` on Excel input | Leading all-None row consumed as headers | `fb42474` |
| A9 | Routing | `needs_review` rows absent from manager workbooks | Only routed to Data Quality Issues; never reached manager tabs | `5c939b5` |
| A10 | Reporting | Future-date candidate appeared twice in output | Reported in both classifier and normalizer independently | `5c939b5` |
| A11 | Date handling | Ambiguous slash-date warning not visible to manager | Warning raised but not written to manager workbook | `5c939b5` |
| A12 | History | Pipeline crashed on second run after history corruption | `history.json` read without error handling; crash instead of recovery | `5c939b5` |
| A13 | Reporting | Second duplicate-reporting path for future dates | Separate code path from A10; same symptom, different fix | `5c939b5` |

All 13 adversarial tests pass. Full test output: `stuck_candidates/tests/adversarial_run.py`.
