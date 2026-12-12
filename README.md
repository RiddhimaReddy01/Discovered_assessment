# Stuck Candidates Tool

Every Monday, the office manager at a 60-person home services company exports the week's applicants and spends two hours figuring out who's stuck — who finished their assessment but nobody called, who was invited to interview but never booked. Then she emails each hiring manager their list.

This tool does that in one command.

---

## How it works

Candidates move through the pipeline in one direction:

```
New Candidate → Send Assessment → Assessment Completed
  → Interview Requested → Interview Scheduled → Offer Sent → Offer Accepted (Hired)
```

One gap: the export has no "Hired" or "Accepted" status — `Rejected` is the only terminal status. So an accepted offer looks permanently stuck at "Offer Sent." That's the most important thing to fix with the customer before trusting the output fully.

---

### What "stuck" means

A candidate is stuck when their application has sat in the same status longer than that status allows.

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

**Tab: Overview** — run date, records processed, stuck count, data issues, and a manager breakdown at a glance.

**Tab: [Manager Name]** — one tab per manager, sorted closest-to-hire first (Offer Sent before New Candidate). Ready to attach to an email.

**Tab: No Hiring Manager** — stuck candidates with no manager on record, plus any rows where the status date is unreadable. Someone has to own these.

**Tab: Changes This Week** — labels each stuck candidate `new`, `still stuck`, `moved on`, or `first run` compared to last week. Useful for spotting who keeps getting ignored.

**Tab: Data Quality Issues** — every problem the tool found: unreadable dates, merged duplicates, unknown statuses, candidates missing from this week's export. Nothing is silently fixed.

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

9. **Who actually sends the assessment link — Discovered automatically, or someone on the team?** If the system sends it, "Send Assessment" stuck means the candidate is slow. If a person sends it, it means the team is slow. Different problem, different owner.

10. **After a manager reads the stuck list, where do they go to act on it?** Do they log into Discovered, reply to the email, or call directly? Understanding what happens next shows where the friction is after the tool does its job — and what to build next.

11. **Is there anything happening with a candidate that doesn't appear in the export?** Background check in progress, offer on hold, candidate asked for more time — if those states aren't in the CSV, the tool will flag candidates as stuck when they're not. That erodes trust fast.

12. **How often does a manager handle something but forget to update Discovered?** If it's common, the stuck list will always have false positives. Good to know upfront so we can set the right expectations — or build a lightweight way for managers to mark something resolved without logging into the ATS.

---

## How to run

### Quick reference (after install)

1. **Put your export file anywhere** — e.g. `stuck_candidates/data/this-week.csv` or `C:\Downloads\export.xlsx`
2. **Run:**
   ```powershell
   python stuck_candidates.py "data/this-week.csv"
   ```
3. **Open the output:** `stuck_candidates/output/summary.xlsx`

That's the full weekly workflow. The sections below cover first-time setup and options.

### Change day limits

Edit `config/settings.yaml` — no code change needed:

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

---

### 1. Install (once)

Requires Python 3.10+. Run these from the repo root:

```powershell
cd stuck_candidates
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

On macOS / Linux replace the activate line with `source .venv/bin/activate`.

### 2. Try it with the sample data

```powershell
python stuck_candidates.py tests/fixtures/sample_clean.csv --out output/sample --history data/sample-history.json
```

Open `output/sample/summary.xlsx`. This uses a separate history file so it won't affect your weekly comparison.

### 3. Run your weekly export

```powershell
python stuck_candidates.py "C:\path\to\weekly-export.csv"
```

That's it. Output goes to `output/summary.xlsx`. Open it and start with the **Overview** tab.

> Each hiring manager has their own tab, ready to attach to an email. The **Data Quality Issues** tab lists every problem found, with candidate name and what to do.

> If you get a garbled characters error on Windows, run `python -X utf8 stuck_candidates.py ...` instead.

---

### Options (all optional)

| Option | Default | What it does |
|---|---|---|
| `--out` | `output` | Folder for `summary.xlsx`. Close the file in Excel before re-running — it gets overwritten. |
| `--history` | `data/history.json` | Tracks last week's run for the Changes This Week tab. Reuse the same path each week. |
| `--config` | `config/settings.yaml` | Stage day limits and terminal statuses. |
| `--managers` | `config/managers.csv` | Maps manager names to email addresses. |
| `--metrics` | off | Print rows/sec, peak memory, and elapsed time. |

### Change day limits

Edit `config/settings.yaml` — no code change needed:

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

### Add or update manager emails

Edit `config/managers.csv`:

```
normalized_name,display_name,email
dana wu,Dana Wu,dana.wu@example.com
mike torres,Mike Torres,mike.torres@example.com
```

`normalized_name` must match the hiring manager name from the export, lowercased with punctuation removed. If a manager is missing here, their tab is still created — only the email column will be blank.

---

## What to build next

If this were a real customer, here's what I'd do in order — full detail in [whats_next.md](whats_next.md).

**Step 0 — Fix the data gap (no code, highest value).**
Get the customer to add a "Hired" / "Offer Accepted" status in Discovered. Until then, every accepted offer looks permanently stuck. This is a 30-minute conversation, zero code, and it makes the output trustworthy overnight.

**Step 1 — Let the office manager manage her own manager list.**
Right now `managers.csv` is a file someone has to edit manually. A simple admin command (`--add-manager`) or a one-page web form would mean she never has to touch the terminal for this.

**Step 2 — Remove the export step.**
Discovered likely has a webhook or REST API. Wire the tool to pull from it on a schedule. If there's no API yet, a watched folder is a good interim — she drops the file, the tool runs automatically.

**Step 3 — Remove the email step.**
`managers.csv` already has every email address. Add SMTP config to `settings.yaml` and each manager gets their list automatically after the run. Same dispatch layer can post to Slack or write back into Discovered.

**Step 4 — Better week-over-week tracking.**
Right now `history.json` only stores the last run, so a skipped week makes everyone show as "new this week." Replacing it with a small SQLite database (ships with Python, no new install) stores the full history and surfaces candidates who have been stuck for weeks despite appearing on the list every Monday.

---

See [product_understanding.md](stuck_candidates/product_understanding.md) for the full definition of done and reuse thinking. See [docs/HLD.md](docs/HLD.md) and [docs/adr/](docs/adr/) for the design background. Raw agent session logs are in [session_logs/](session_logs/).
