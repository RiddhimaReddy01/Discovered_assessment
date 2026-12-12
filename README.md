# Stuck Candidates Tool

**Problem:** Every Monday, the office manager at a 60-person home services company exports the week's applicants from their ATS (Discovered) into a spreadsheet, then spends two hours figuring out which candidates are stuck — who finished their assessment but nobody called, who was invited to interview but never booked, who has been sitting in a status too long. Then she emails each hiring manager their list.

**This tool replaces those two hours with one command.**

---

## Problem framing

### Happy path

A candidate moves through the funnel in one direction:

```
New Candidate → Send Assessment → Assessment Completed
  → Interview Requested → Interview Scheduled → Offer Sent → Offer Accepted (Hired)
```

**Assumed end state: Offer Accepted / Hired.** The export has no "Hired" or "Accepted" status — `Rejected` is the only terminal status recorded. That means an accepted offer currently looks stuck forever at "Offer Sent." This is the most important gap to close with the customer before the tool is fully trustworthy.

---

### Target variable: "Stuck"

A candidate is **stuck** when their application has sat in the same open status longer than that status allows.

`days_stuck = run_date − status_date`

| Status | Limit | Why |
|---|---|---|
| New Candidate | 7 days | Applied and nobody reviewed them |
| Send Assessment | 7 days | Assessment link not sent (or not completed — see customer questions) |
| Assessment Completed | 3 days | They finished — nobody called |
| Interview Requested | 3 days | Invited but never booked |
| Interview Scheduled | 7 days | Scheduled over a week ago, no outcome recorded |
| Offer Sent | 7 days | Offer out, no answer recorded |
| Rejected | Never | Terminal — done |

Thresholds live in `config/settings.yaml` — customer can change them without touching code.

"Stuck" has four flavours depending on data quality:

| Flavour | Meaning |
|---|---|
| **Stuck** | Over the limit, manager known → goes to that manager's tab |
| **Stuck, unassigned** | Over the limit, no hiring manager on record → goes to No Hiring Manager tab |
| **Age unknown** | Open status but no readable Status Date → flagged for manual check |
| **Needs review** | Unknown status, future date, or conflicting duplicate → something doesn't add up |

---

### Input

**Formats accepted:** `.csv` and `.xlsx` / `.xls`

**Why xlsx:** the sample data provided by the customer was an Excel file. ATS exports from tools like Discovered often come as Excel. Supporting xlsx means the office manager does not need to convert the file before running the tool.

**Required columns** (order does not matter):
`Candidate Name`, `Email`, `Job Title`, `Status`, `Status Date`, `Hiring Manager`

**Known optional:** `Assessment Score` (noted in output but not used in stuck logic)

**Extra columns:** ignored with a note in the Data Quality tab.

**Date formats accepted:** ISO (`2026-11-12`), US (`11/12/2026`), written (`Nov 12, 2026`), Excel serial numbers, and a dozen more. Unreadable date → `age_unknown` outcome.

---

### Output

One file: `output/summary.xlsx`

**Tab: Overview**
Label/value pairs: Run date, Last run date, Records processed, Stuck candidates, Data issues — then a mini-table of Hiring Manager | Stuck Candidates.
Why: one-glance status before opening any manager's tab.

**Tab: [Manager Name]** (one per manager)
Columns: `Candidate Name` · `Email` · `Job Title` · `Status` · `Days Waiting` · `Why Flagged` · `Next Action`
Sorted closest-to-hire first (Offer Sent before New Candidate) so the most urgent rows are at the top.
Why: ready to copy-paste into an email or attach directly.

**Tab: No Hiring Manager**
Same columns as manager tabs. Contains stuck candidates with no manager recorded and candidates whose status date is unreadable.
Why: someone has to own the unassigned list — this surfaces them for the office manager.

**Tab: Changes This Week**
Columns: `Candidate Name` · `Email` · `Job Title` · `Status` · `Change vs Last Run` · `Days Waiting`
Values for Change: `new`, `still stuck`, `moved on`, `first run`.
Why: week-over-week signal — what changed, not just the full stuck list.

**Tab: Data Quality Issues**
Columns: `Candidate` · `Email` · `Job Title` · `Issue Type` · `Problem` · `What to do`
Contains: unreadable dates, merged duplicates, unknown statuses, candidates dropped from the export.
Why: nothing is silently fixed. Every cleaning decision is visible and actionable.

---

### Pipeline

```
read_csv → validate → normalize → profile → deduplicate → classify → compare → write_outputs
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
| **write_outputs** | Builds summary.xlsx; checks row accounting before writing | If `stuck + not_stuck + ... ≠ rows_read`, stops and prints the discrepancy instead of writing partial output |

---

### Robustness

| Case | What happens |
|---|---|
| Missing or blank Status Date | `age_unknown` → No Hiring Manager tab + Data Quality note |
| Unrecognised date format | Same as above |
| Future date | `needs_review` → flagged in Data Quality |
| Ambiguous date (11/12/2026) | Read as MM/DD/YYYY with a warning |
| Excel serial date (e.g. `45670`) | Converted via Excel epoch formula |
| No hiring manager | `stuck_unassigned` → No Hiring Manager tab |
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

---

### Questions for the customer

1. **Does "Send Assessment" mean we still need to send it, or that it's been sent and we're waiting on the candidate?** The next action is completely different — "send it" vs "nudge them to finish."

2. **How many days is too long for Assessment Completed and Interview Requested?** We assumed 3 days. These are the highest-friction stages — worth confirming.

3. **How do you record an accepted offer?** There is no "Hired" or "Accepted" status in the export. Right now, an accepted offer looks stuck forever at "Offer Sent." This is the most important gap.

4. **Can a candidate legitimately move backward in your pipeline — for example, from Interview Scheduled back to Interview Requested?** The sample data has two candidates who appear to have done this. Is that a data error or a real re-application? The tool flags these but does not drop them.

5. **What is the export scope — all open candidates ever, or just last week's new ones?** If filtered to recent applicants, the oldest stuck candidates are invisible. The tool assumes all open candidates are in the file.

6. **Who owns the Unassigned list — the office manager, or someone else?** Currently it goes to the No Hiring Manager tab.

7. **Is "today" the day the tool runs, or the date on the export file?** For a Monday run on a Friday export, those are different numbers. Currently uses today's date; `settings.yaml` has a `run_date` override.

8. **What output format is preferred?** We chose a single Excel summary workbook because the office manager already works in Excel and can attach each tab as an email. One file per manager is a small config change if preferred.

---

## How to run

### Install (once)

Install Python 3.10 or newer. From the repository root, run these commands in PowerShell:

```powershell
cd stuck_candidates
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

On macOS or Linux, use `python3` to create the environment and `./.venv/bin/python` for the install and run commands.

### Run the sample

```powershell
.\.venv\Scripts\python.exe -X utf8 stuck_candidates.py tests/fixtures/sample_clean.csv --out output/sample --history data/sample-history.json
```

Open `stuck_candidates/output/sample/summary.xlsx`. The sample uses its own history file so it does not affect your weekly comparison.

### Run a weekly export

From the `stuck_candidates` directory, run the following command with the path to your export:

```powershell
.\.venv\Scripts\python.exe -X utf8 stuck_candidates.py "C:\path\to\weekly-export.csv"
```

The tool accepts UTF-8 CSV files and `.xlsx` files. The first row must contain the required headers in any order.

### All options

| Option | Default | Purpose |
|---|---|---|
| `--config` | `config/settings.yaml` | Stage day limits, terminal statuses, and the date used to calculate candidate age. Set `run_date: auto` to use the current date or enter `YYYY-MM-DD` for a historical calculation. A candidate is stuck once their age exceeds the stage limit. |
| `--managers` | `config/managers.csv` | Manager directory with `normalized_name`, `display_name`, and `email` columns. |
| `--history` | `data/history.json` | Snapshot for comparison with the previous run. Reuse the same path each week to compare against the previous run, or use a fresh path to start a new history. |
| `--out` | `output` | Directory for `summary.xlsx`. Close the workbook in Excel before running again — the CLI overwrites it. |
| `--metrics` | off | Print rows/sec, peak memory, and elapsed time after the run. |

### What the terminal prints

```
Done. 47 rows read -> 12 stuck candidates. Output: output/
```

If the row accounting check fails (numbers do not balance), the tool prints an error and writes nothing rather than producing partial output.

### Open the output

Open `output/summary.xlsx`. Start with the **Overview** tab for the summary. Each hiring manager has their own tab — ready to attach to an email. The **Data Quality Issues** tab lists every problem found in the input file, with the candidate name and what to do about it.

### Customise thresholds

Edit `config/settings.yaml`:

```yaml
run_date: auto          # or YYYY-MM-DD to override

day_limits:
  New candidate: 7
  Send Assessment: 7
  Assessment Completed: 3
  Interview Requested: 3
  Interview Scheduled: 7
  Offer Sent: 7

terminal_statuses:
  - Rejected
```

Add or change a stage name, change a day limit, add a new terminal status — no code change needed.

### Add or update manager emails

Edit `config/managers.csv`:

```
normalized_name,display_name,email
dana wu,Dana Wu,dana.wu@example.com
mike torres,Mike Torres,mike.torres@example.com
```

`normalized_name` must match the hiring manager name from the export, lowercased and with punctuation removed. If a manager is not in this file, their tab is still created using the name from the export — only the email column will be blank.

---

See [product_understanding.md](stuck_candidates/product_understanding.md) for the full definition of done and reuse thinking. See [docs/HLD.md](docs/HLD.md) and [docs/adr/](docs/adr/) for the design background. Raw agent session logs are in [session_logs/](session_logs/).
