# Stuck Candidates Tool

Every Monday, the office manager at a 60-person home services company exports the week's applicants and spends two hours figuring out who's stuck — who finished their assessment but nobody called, who was invited to interview but never booked. This tool classifies, generates, and delivers each manager's list in one command.

---

## For the office manager — your Monday routine

1. Export this week's applicant file from Discovered as a CSV or Excel file.
2. Open a terminal in this folder and run:
   ```
   python stuck_candidates.py "your-file.csv"
   ```
   **That one command does everything.** By the time it finishes, every hiring manager has already received their email with their workbook attached, and the office manager has received the unassigned candidates file and the weekly changes file. No second step is needed unless some candidates had no manager on record (see step 4).
3. Open the `output/` folder. You will find:
   - **One Excel file per hiring manager** — it has already been emailed to them automatically. Open it to see what they received.
   - **`unassigned_MM-DD-YYYY.xlsx`** — candidates with no hiring manager yet. Review and run the assign command below if needed.
   - **`changes_this_week.xlsx`** — who is new on the list this week and who has been resolved since last week.
4. **Only if** `unassigned_MM-DD-YYYY.xlsx` has candidates: run
   ```
   python stuck_candidates.py assign
   ```
   Follow the prompts. Then re-run step 2 on the same file — the newly assigned candidates will be emailed to their managers automatically.
5. Done. The whole process takes under a minute.

**If you see an error message:** check that the file path in step 2 is correct and that the file has the expected columns (Candidate Name, Email, Job Title, Status, Status Date, Hiring Manager). Full troubleshooting is in the [How to run](#how-to-run) section below.

**First run note:** the week-over-week comparison has no history yet — every candidate will show as "first run" in the Changes tab. From the second run onward, it will show who is new and who has resolved.

---

## What changed in Phase 2

**The gap Phase 1 left:** Phase 1 wrote one `summary.xlsx` with all hiring managers' candidates combined. The office manager still had to open it, manually split it, and email each manager separately — the same two hours the tool was built to eliminate.

**What was built in Phase 2:**

- **`router.py`** — splits classified rows and data issues into three buckets: `by_manager` (stuck rows with a known manager), `unassigned` (no manager), and `changes` (week-over-week movers). Keeps `write_outputs` simple — it receives pre-grouped data, not a flat list to filter itself.
- **Per-manager workbooks** — one `{First}_{Last}_MM-DD-YYYY.xlsx` per hiring manager with their candidates (Tab 1) and their data issues (Tab 2). Tab 2 is always present even with zero issues, so the manager always sees the full picture.
- **`unassigned_MM-DD-YYYY.xlsx`** — office manager workbook for candidates with no manager on record. Feeds the `assign` sub-command.
- **`changes_this_week_MM-DD-YYYY.xlsx`** — office manager's week-over-week view as a standalone file.
- **`emailer.py`** — SMTP delivery at the end of every run. One SMTP connection for the whole batch. One manager failing does not abort the rest. `--eml-dir` stages `.eml` drafts for testing without a live SMTP server.
- **`assign` sub-command** — interactive prompt that groups unassigned candidates by job title and writes assignments to `config/assignments.csv` (append-only). Re-running on the same export promotes newly assigned candidates to their manager's workbook.
- **`role` column in `managers.csv`** — distinguishes `hiring_manager` from `office_manager`. Old two-column files default to `hiring_manager` with a warning so nothing breaks.

**Design decisions made explicit:**
- SMTP config via env vars — keeps credentials out of the repo. A `.env` file in `stuck_candidates/` works locally.
- Plain-text email body for now — fast to test, readable in any mail client. HTML template is next (Step 5 in "What to build next").
- Assignments are append-only — `assignments.csv` is never overwritten, only appended to. Prevents accidental re-assignment and makes it auditable.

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
| **Stuck** | Over the limit, manager known → goes to that manager's workbook and emailed to them |
| **Stuck, unassigned** | Over the limit, no hiring manager on record → goes to `unassigned_MM-DD-YYYY.xlsx` for the office manager to assign via the `assign` command |
| **Age unknown** | Open status but no readable Status Date → flagged in Data Quality Issues; if no manager, also goes to the unassigned workbook |
| **Needs review** | Unknown status, future date, or conflicting duplicate → flagged in Data Quality Issues; not counted as stuck |

### How routing works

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
The office manager's time is the constraint the whole tool is built around — she was spending two hours every Monday doing manual triage and distribution. Routing all data issues to her, even ones with a known manager, would put that triage work back in her lap: she'd have to read each issue, figure out who owns the candidate, and forward it. That is the problem this tool solves. So the rule is: if a manager is on record, the issue goes to them directly. The office manager's workbook only contains issues where no manager could be identified — the ones only she can route. The tradeoff is that a hiring manager's email may include a Tab 2 (data quality issues) alongside Tab 1 (stuck candidates). That is intentional: they get one email with everything about their candidates, and the office manager's list stays short.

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

Every run writes these files to the output folder (default: `output/`). All filenames include the run date in `MM-DD-YYYY` format.

| File | Who uses it |
|---|---|
| `summary_MM-DD-YYYY.xlsx` | Internal master — all candidates, all issues, full audit trail |
| `{First}_{Last}_MM-DD-YYYY.xlsx` | Each hiring manager — their stuck candidates and their data issues |
| `unassigned_MM-DD-YYYY.xlsx` | Office manager — candidates with no hiring manager, routed via the `assign` command |
| `changes_this_week_MM-DD-YYYY.xlsx` | Office manager — who is new on the list and who resolved since last week |
| `unassigned.csv` | Input to the `assign` command — regenerated each run |

**`summary_MM-DD-YYYY.xlsx` tabs:**

| Tab | What it contains |
|---|---|
| **Overview** | Run date, records processed, stuck count, data issues, manager breakdown |
| **[Manager Name]** | One tab per hiring manager — their stuck candidates, sorted closest-to-hire first |
| **No Hiring Manager** | Stuck candidates with no manager on record; unreadable-date rows with no manager |
| **Changes This Week** | Every stuck candidate labelled `new`, `still stuck`, `moved on`, or `first run` vs. last week |
| **Data Quality Issues** | Every problem found — unreadable dates, merged duplicates, unknown statuses, candidates missing from this week's export. Nothing is silently fixed. |

---

### Pipeline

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
| **write_outputs** | Builds `summary.xlsx` (master), one workbook per hiring manager, `assignments_needed.xlsx`, and `changes_this_week.xlsx`; checks row accounting before writing | If `stuck + not_stuck + ... ≠ rows_read`, stops and prints the discrepancy instead of writing partial output |
| **emailer** | Sends each hiring manager their workbook via SMTP, or writes `.eml` drafts to `--eml-dir`; sends the office manager `assignments_needed.xlsx` + changes file; one SMTP connection for the whole run; one manager's failure does not abort the rest | Decoupled from write_outputs so email can be skipped, staged, or retried without re-running the pipeline |

**Verified on `exercise_sample.csv` (47 rows, run date 2026-12-13):**

| Output | Count |
|---|---|
| Rows read | 47 |
| Stuck candidates | 35 |
| Dana Wu — Tab 1 (stuck) | 17 |
| Dana Wu — Tab 2 (data issues) | 3 |
| Mike Torres — Tab 1 (stuck) | 9 |
| Mike Torres — Tab 2 (data issues) | 5 |
| Unassigned — Assignment Required | 10 |
| Changes this week | 1 |
| Total data quality issues (summary) | 13 |
| Emails sent | 3 (Dana Wu, Mike Torres, office manager) |

---

### Robustness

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

### Questions for the customer

1. **Does "Send Assessment" mean we still need to send it, or that it's been sent and we're waiting on the candidate?** The next action is completely different — "send it" vs "nudge them to finish." *(Assumed: not sent yet — in assumptions.)*

2. **How do you record an accepted offer?** There is no "Hired" or "Accepted" status in the export. Right now, an accepted offer looks stuck forever at "Offer Sent." This is the most important gap.

3. **Can a candidate legitimately move backward in your pipeline?** The sample data has two candidates who appear to have done this. Is that a data error or a real re-application? The tool flags these but does not drop them.

4. **What is the export scope — all open candidates ever, or just last week's new ones?** If filtered to recent applicants, the oldest stuck candidates are invisible. The tool assumes all open candidates are in the file.

5. **Who actually sends the assessment link — Discovered automatically, or someone on the team?** If the system sends it, "Send Assessment" stuck means the candidate is slow. If a person sends it, it means the team is slow. Different problem, different owner.

6. **After a manager reads the stuck list, where do they go to act on it?** Do they log into Discovered, reply to the email, or call directly? Understanding what happens next shows where the friction is — and what to build next.

7. **Is there anything happening with a candidate that doesn't appear in the export?** Background check in progress, offer on hold, candidate asked for more time — if those states aren't in the CSV, the tool will flag candidates as stuck when they're not.

8. **How often does a manager handle something but forget to update Discovered?** If it's common, the stuck list will always have false positives. Good to know upfront so we can set the right expectations.

*The following questions arise now that emails are sent automatically (Phase 2):*

9. **Does the office manager want a copy of every email sent to hiring managers?** Right now she sends them but doesn't receive them. If a manager says "I never got it," there's no audit trail.

10. **Is the `SMTP_FROM` address a monitored inbox?** The email tells managers to "reply if something looks wrong." If that address is a noreply, replies go nowhere.

11. **What should happen when a manager's email bounces?** Currently we log a warning to the console and move on. Does someone need to be notified — the office manager, another contact?

12. **What if the tool runs twice in one week?** Each run sends a fresh set of emails. Managers would receive duplicates. Is that acceptable, or should there be a guard that skips sending if emails already went out today?

13. **When does an assignment expire?** `assignments.csv` is append-only and grows indefinitely. If a candidate rejects the offer and reapplies six months later under the same email and job title, they'll be auto-assigned to whoever owned them last. Is that the right behaviour, or should assignments expire after a candidate resolves?

14. **Who is responsible for keeping `managers.csv` up to date?** Now that emails are live, a wrong address causes a silent failure. If a manager leaves or changes email, who updates the file — and how quickly?

---

## How to run

### Install (once)

Requires Python 3.10+. Run from the `stuck_candidates/` folder:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

On macOS / Linux replace `.venv\Scripts\activate` with `source .venv/bin/activate`.

---

### 1. Generate output files

```powershell
python stuck_candidates.py "weekly-export.csv"
```

That's it. The tool reads the export, classifies every candidate, and writes one Excel workbook per hiring manager plus two workbooks for the office manager — all to `output/`. If SMTP is configured (see step 2), it also sends the emails automatically.

> On Windows, if you see garbled characters: `python -X utf8 stuck_candidates.py ...`

---

### 2. Send emails

**Option A — automatic via SMTP.** Add these to a `.env` file in `stuck_candidates/`:

```
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USER=you@example.com
SMTP_PASS=yourpassword
SMTP_FROM=you@example.com
```

Emails send automatically at the end of step 1. Each hiring manager gets their workbook. The office manager gets the unassigned file and the weekly changes file.

**Option B — save as drafts, no SMTP needed:**

```powershell
python stuck_candidates.py "weekly-export.csv" --eml-dir output/emails
```

Writes one `.eml` file per email to `output/emails/`. Open any of them in your email client and send manually.

---

### 3. Assign unassigned candidates

If any candidates have no hiring manager, run:

```powershell
python stuck_candidates.py assign
```

The tool groups them by job title and asks you to pick a manager for each group:

```
Job: Senior Recruiter, Enterprise Sales (2 candidates)
  - Jordan Lee  (18 days)
  - Casey Park  (12 days)

  1. Dana Walters
  2. Mike Chen
  0. Skip

Assign to > _
```

Assignments are saved to `config/assignments.csv`. Re-run step 1 on the same export — newly assigned candidates move into their manager's workbook and email.

---

### Options

| Option | Default | What it does |
|---|---|---|
| `--out` | `output` | Folder where all output files are written. Close any open Excel files before re-running — they get overwritten. |
| `--history` | `data/history.json` | Tracks last week's run for the Changes This Week tab. Reuse the same path each week. |
| `--config` | `config/settings.yaml` | Day limits and terminal statuses. |
| `--managers` | `config/managers.csv` | Manager names, emails, and roles. |
| `--assignments` | `config/assignments.csv` | Saved manual assignments from the `assign` sub-command. |
| `--eml-dir` | off | Write emails as `.eml` files here instead of sending via SMTP. |
| `--metrics` | off | Print rows/sec, peak memory, and elapsed time. |

---

### Configure managers

Edit `config/managers.csv` — one row per person:

```
normalized_name,display_name,email,role
dana wu,Dana Wu,dana.wu@example.com,hiring_manager
mike torres,Mike Torres,mike.torres@example.com,hiring_manager
jan smith,Jan Smith,jan.smith@example.com,office_manager
```

- `normalized_name` — manager name from the ATS export, lowercased, punctuation removed. Must match exactly.
- `role` — `hiring_manager` gets their own workbook and Email A. `office_manager` gets the assignments + changes summary (Email B). Exactly one `office_manager` row is expected; if absent, the office manager email is skipped with a warning.

### Change day limits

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

---

### Output files

Every run writes these files to the `--out` folder (default: `output/`):

| File | Who it's for | What's in it | Emailed? |
|---|---|---|---|
| `summary_MM-DD-YYYY.xlsx` | Internal / audit trail | Master record — all tabs, all candidates | No |
| `{First}_{Last}_MM-DD-YYYY.xlsx` | Each hiring manager | That manager's stuck candidates + their data issues | Yes — Email A |
| `unassigned_MM-DD-YYYY.xlsx` | Office manager | All unassigned candidates + data issues with no owner | Yes — Email B |
| `changes_this_week_MM-DD-YYYY.xlsx` | Office manager | Week-over-week movement across all managers | Yes — Email B |
| `unassigned.csv` | Input to `assign` command | Raw list of candidates with no hiring manager | No |

---

#### `summary_MM-DD-YYYY.xlsx` — master workbook

| Tab | What it contains |
|---|---|
| **Overview** | Run date, total records, stuck count, manager breakdown at a glance |
| **[Manager Name]** | One tab per manager — their stuck candidates, sorted closest-to-hire first |
| **No Hiring Manager** | Stuck candidates with no manager + rows where the status date is unreadable |
| **Changes This Week** | Every stuck candidate labelled `new`, `still stuck`, `moved on`, or `first run` vs. last week |
| **Data Quality Issues** | Every problem the tool found — unreadable dates, duplicates, unknown statuses |

---

#### `{First}_{Last}_MM-DD-YYYY.xlsx` — per-manager workbook

One file per hiring manager. Attach to their weekly email.

**Tab 1 — Candidate Follow-Ups**

| Column | Meaning |
|---|---|
| Candidate Name | Full name from the ATS export |
| Email | Candidate email |
| Job Title | The role they applied for |
| Status | Current pipeline stage |
| Status Date | Date the candidate entered this stage |
| Days Waiting | Calendar days since Status Date |
| Why Flagged | Plain-English reason (e.g. "Assessment Completed 5 days ago — over 3-day limit") |
| Next Action | What the manager should do next |

Rows are sorted closest-to-hire first (Offer Sent before New Candidate), so the most urgent candidates are at the top.

**Tab 2 — Data Quality Issues**

Same columns as the Data Quality Issues tab in `summary.xlsx`, filtered to this manager's candidates only. Always present — headers written even if there are zero issues.

| Column | Meaning |
|---|---|
| Candidate | Candidate name |
| Email | Candidate email |
| Job Title | Role applied for |
| Issue Type | Warning or Conflict |
| Problem | What the tool found (e.g. "Duplicate rows merged — latest status kept") |
| What to do | Suggested fix for the ATS record |

---

#### `unassigned_MM-DD-YYYY.xlsx` — office manager workbook

**Tab 1 — Assignment Required**

Same columns as the manager Candidate Follow-Ups tab. Contains all stuck candidates with no hiring manager on record, plus any age-unknown or needs-review rows with no manager. The office manager decides who owns each one (use the `assign` command to record the decision).

**Tab 2 — Data Issues to Delegate**

Same columns as the Data Quality Issues tab. Contains all data problems where no manager could be identified — the office manager needs to route these manually.

---

#### `changes_this_week_MM-DD-YYYY.xlsx`

Single tab. Same data as the Changes This Week tab in `summary.xlsx`:

| Column | Meaning |
|---|---|
| Candidate Name | Full name |
| Email | Candidate email |
| Job Title | Role applied for |
| Status | Current pipeline stage |
| Days Waiting | Days in current stage |
| Change vs Last Run | `new` (appeared this week), `moved on` (was stuck, now resolved), `resolved / left export` (on last run, missing this week) |

---

## What to build next

If this were a real customer, here's what I'd do in order — full detail in [whats_next.md](whats_next.md).

**Step 0 — Fix the data gap (no code, highest value).**
Get the customer to add a "Hired" / "Offer Accepted" status in Discovered. Until then, every accepted offer looks permanently stuck. This is a 30-minute conversation, zero code, and it makes the output trustworthy overnight.

**Step 1 — Let the office manager manage her own manager list.**
Right now `managers.csv` has to be edited by hand — a typo in an email address causes a silent send failure. Phased fix: first add a CLI command (`--add-manager`, `--remove-manager`) so she never touches the file directly; then a lightweight browser form for full self-service. Both keep `managers.csv` as the data store — no database needed yet.

**Step 2 — Automate the weekly export.**
Right now the office manager exports the file manually every Monday. Options in preference order based on what Discovered supports: (1) API pull on a schedule — cleanest, no human step; (2) webhook that fires on every status change — real-time but more complex; (3) watched folder — she drops the file, the tool runs automatically. Start with whichever Discovered actually offers.

**Step 3 — Done (core): automated email delivery.**
Each hiring manager now receives their own workbook by email. The office manager receives the unassigned file and the weekly changes file in one email. No manual splitting or forwarding.

Still open from the full Step 3 vision:
- HTML email with a summary table — currently plain text; managers have to open the attachment to see anything
- Bounce alerts — if a manager's email bounces, it's currently only logged to the console; nobody is notified
- Email settings in `settings.yaml` — currently SMTP config lives only in env vars; no way to change it without editing the environment
- Credentials vault — `.env` file works locally but is not production-safe

**Step 4 — Better week-over-week tracking.**
Right now `history.json` only stores the        last run. Two problems this causes: (1) if the office manager skips a Monday, everyone shows as "new this week" on the next run; (2) there's no way to see that a candidate has been stuck for six weeks in a row. Replacing it with a small SQLite database (ships with Python, no new install) fixes both — it stores the full run history and counts how many weeks each candidate has appeared on the list.

**Step 5 — Harden the dedup key before scaling.**
The deduplication key is `(email, job)`. If a customer's ATS doesn't export email addresses, the key breaks and candidates get incorrectly merged or silently dropped. A fallback key (candidate name + job) needs to be in place before this tool is used with a different ATS or a larger customer.

---

**Reuse thinking:** the patterns built here are not specific to this customer. The routing design (`by_manager / unassigned / changes` buckets) works for any tool that sends different data to different people. Role-based `managers.csv` works for any team where one person owns the full picture and others own subsets. Append-only `assignments.csv` is the right model for any manual override that needs an audit trail. Env-var SMTP config works for any tool that sends automated email without a dedicated send service. The whole pipeline — classify, route, write, send — can be adapted to any ATS export with a column rename.

- [product_understanding.md](stuck_candidates/product_understanding.md) — full definition of done and reuse thinking
- [docs/HLD.md](docs/HLD.md) and [docs/adr/](docs/adr/) — design background and architecture decision records
- [docs/feedback_revision.md](docs/feedback_revision.md) — judge feedback and revisions
- [docs/phase_2_built.md](docs/phase_2_built.md) — what Phase 2 delivered
- [docs/revised_design_plan.md](docs/revised_design_plan.md) — revised design plan
- [session_logs/](session_logs/) — raw agent session logs
