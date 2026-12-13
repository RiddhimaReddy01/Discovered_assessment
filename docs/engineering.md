# Engineering Reference

Internal pipeline design, architecture decisions, and test suite internals for the Stuck Candidates tool.

---

## Pipeline

```
read_csv → validate → normalize → profile → deduplicate → classify → compare → router → write_outputs → emailer
```

| Step | What it does | Why |
|---|---|---|
| **read_csv** | Reads CSV or Excel in 1,000-row chunks; finds columns by name not position | Handles reordered exports and large files without blowing up memory |
| **validate** | Checks required columns; stops on missing column or empty file; notes extra columns | Fail fast with a plain message rather than a cryptic crash later |
| **normalize** | Parses dates in 13+ formats; lowercases status; trims email; strips punctuation from names | Makes everything comparable before any matching or classification runs |
| **profile** | Counts rows; records date range | Populates the Overview tab summary |
| **deduplicate** | Groups by (email + job); latest Status Date wins; flags backward moves; anonymous rows get unique keys | Prevents the same application being counted twice or silently dropped |
| **classify** | Applies day limits from settings.yaml; every row gets exactly one outcome | Nothing is dropped — every row lands somewhere |
| **compare** | Loads history.json from the last run; labels each stuck candidate new / still stuck / moved on | Gives the office manager a week-over-week view, not just a snapshot |
| **router** | Splits rows and issues into three buckets: `by_manager` (stuck rows with a known manager), `unassigned` (no manager, or STUCK_UNASSIGNED), `changes` (new or moved-on this week) | Keeps write_outputs simple — it receives pre-grouped data, not a flat list to filter itself |
| **write_outputs** | Builds `summary.xlsx` (master), one workbook per hiring manager, `unassigned_MM-DD-YYYY.xlsx`, and `changes_this_week_MM-DD-YYYY.xlsx`; checks row accounting before writing | If `stuck + not_stuck + ... ≠ rows_read`, stops and prints the discrepancy instead of writing partial output |
| **emailer** | Sends each hiring manager their workbook via SMTP, or writes `.eml` drafts to `--eml-dir`; sends the office manager `unassigned_MM-DD-YYYY.xlsx` + changes file; one SMTP connection for the whole run; one manager's failure does not abort the rest | Decoupled from write_outputs so email can be skipped, staged, or retried without re-running the pipeline |

---

## Routing table

After classification, every row is assigned to exactly one output path. Assignment takes priority over issue type — if a manager is on record, the row and its issues both go to their workbook.

| Candidate state | Manager assigned? | Goes to |
|---|---|---|
| `STUCK` | Yes | Hiring manager workbook Tab 1 + emailed |
| `STUCK` | No | `unassigned_MM-DD-YYYY.xlsx` Tab 1 |
| `AGE_UNKNOWN` | Yes | Hiring manager workbook Tab 2 (Data Quality Issues) + emailed |
| `AGE_UNKNOWN` | No | `unassigned_MM-DD-YYYY.xlsx` Tab 2 |
| `NEEDS_REVIEW` | Yes | Hiring manager workbook Tab 1 + emailed |
| `NEEDS_REVIEW` | No | `unassigned_MM-DD-YYYY.xlsx` Tab 1 |
| `NOT_STUCK` or `FINISHED` | — | `summary.xlsx` only |
| Data issue (Warning/Conflict) | Yes | Hiring manager workbook Tab 2 |
| Data issue (Warning/Conflict) | No | `unassigned_MM-DD-YYYY.xlsx` Tab 2 |
| `new` or `moved on` this week | — | `changes_this_week_MM-DD-YYYY.xlsx` (office manager) |
| All rows | — | `summary_MM-DD-YYYY.xlsx` (master, internal) |

**Why data issues go to the hiring manager, not the office manager:**
The office manager's time is the constraint the whole tool is built around. Routing all data issues to her, even ones with a known manager, would put triage work back in her lap. So the rule is: if a manager is on record, the issue goes to them directly. The office manager's workbook only contains issues where no manager could be identified.

---

## Robustness matrix

| Case | What happens |
|---|---|
| Missing or blank Status Date | `age_unknown` → Data Quality Issues tab; if manager known, routed to their workbook Tab 2; if no manager, to `unassigned_MM-DD-YYYY.xlsx` Tab 2 |
| Unrecognised date format | Same as above |
| Future date | `needs_review` → flagged in Data Quality |
| Ambiguous date (11/12/2026) | Read as MM/DD/YYYY with a warning |
| Excel serial date (e.g. `45670`) | Converted via Excel epoch formula |
| No hiring manager | `stuck_unassigned` → No Hiring Manager tab in `summary.xlsx` + `unassigned_MM-DD-YYYY.xlsx`; use the `assign` command to assign |
| Duplicate rows, same application | Latest Status Date wins; merge reported in Data Quality |
| Same candidate, two jobs | Both rows kept — not a duplicate |
| Anonymous rows (blank name + blank email) | Each gets a unique internal key — no silent merge |
| Unknown status value | `needs_review` — not counted as stuck |
| Extra columns | Ignored with a note |
| Missing required column | Hard stop with a plain error message |
| Empty file | Hard stop with a plain error message |
| Excel file with leading blank rows | Reader skips all-None rows before treating a row as headers |
| 10,000+ row file | Chunked reading; tested at 12,000 rows in 0.52s |
| Corrupt or missing history.json | First-run mode — labels everything "first run", writes a fresh history |
| Missing `assignments.csv` | Silently skipped — all unassigned candidates remain unassigned |
| `managers.csv` has no `role` column | All managers defaulted to `hiring_manager` with a warning; office manager email skipped |
| SMTP failure for one manager | Logged and skipped — remaining managers still receive their emails |
| Missing SMTP env vars | Aborts email step with a clear list of missing variables; output files are still written |
| Manager has only data quality issues, zero stuck rows | Workbook still written (Tab 1 has headers, no data rows); Email A still sent |
| Manager has no rows and no data issues this week | No workbook written; no email sent; manager not mentioned in any output file |
| No `office_manager` row in `managers.csv` | `unassigned_*.xlsx` still written; Email B skipped with a warning; all hiring manager emails proceed |
| Assignment key (email + job) not in this week's export | Silently ignored — the assignment waits for the candidate to reappear in a future export |
| Row accounting mismatch (`stuck + not_stuck + ... ≠ rows_read`) | Aborts before writing any output; prints full count breakdown to stderr |

All cases above are covered by unit, integration, adversarial (13 scenarios), and end-to-end test suites in `stuck_candidates/tests/`.

---

## Phase 2 design decisions

- **SMTP config via env vars** — keeps credentials out of the repo. A `.env` file in `stuck_candidates/` works locally.
- **Plain-text email body for now** — fast to test, readable in any mail client. HTML template is next (Step 5 in "What to build next").
- **Assignments are append-only** — `assignments.csv` is never overwritten, only appended to. Prevents accidental re-assignment and makes it auditable.
- **`role` column in `managers.csv`** — distinguishes `hiring_manager` from `office_manager`. Old two-column files default to `hiring_manager` with a warning so nothing breaks.

---

## ADRs and design docs

- [docs/HLD.md](HLD.md) — high-level design
- [docs/adr/](adr/) — architecture decision records
- [docs/feedback_revision.md](feedback_revision.md) — judge feedback and revisions
- [docs/phase_2_built.md](phase_2_built.md) — what Phase 2 delivered
- [docs/revised_design_plan.md](revised_design_plan.md) — revised design plan
