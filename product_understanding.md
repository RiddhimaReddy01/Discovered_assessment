# Product Understanding: Stuck Candidates Tool

Dec 10, 2026 · @Riddhima

---

## Problem statement

Every Monday, the office manager at a 60-person home services company exports the week's applicants from their ATS (Discovered) into a spreadsheet. She then spends two hours manually going through every row, figuring out which candidates have been sitting in a status too long — who finished their assessment but nobody called, who was invited to interview but never booked a time, who has been in the same status for over a week. Once she figures it out, she emails each hiring manager their list.

The problem is not that she lacks the data. The data is in the export. The problem is that nothing turns that raw data into a routed, actionable list automatically. So she does it by hand, every week, for two hours.

This tool replaces those two hours. It reads the export, decides which candidates are stuck and why, and produces a ready-to-send list for each hiring manager. The office manager runs one command. Done.

---

## The happy path

A candidate moves through the pipeline like this:

```
New candidate → Send Assessment → Assessment Completed
  → Interview Requested → Interview Scheduled → Offer Sent → Hired
```

These stages came directly from the customer's message. Each one represents a handoff where the hiring side has to act — and if they don't, the candidate stalls. The tool's job is to catch every stall and route it to the right person.

One gap worth noting: the export has no "Hired" or "Accepted" status. `Rejected` is the only terminal status. That means an accepted offer looks stuck forever in this data. That needs to be fixed with the customer before this tool is fully trustworthy.

---

## What "stuck" means

A candidate is stuck when their application has sat in the same open status longer than that status allows. Days stuck = today's date minus the Status Date on the row.

Each status has a time limit. Cross it and you're stuck.

| Status | Limit | Why it matters | What to do |
|---|---|---|---|
| New candidate | 7 days | Applied and nobody has looked at them | Review and decide whether to send the assessment |
| Send Assessment |
 7 days | Assessment hasn't been completed | Send it, or nudge the candidate to finish |
| Assessment Completed | 3 days | They finished — nobody called | Review the result and call to request an interview |
| Interview Requested | 3 days | Invited but never booked | Call or text to get a time on the calendar |
| Interview Scheduled | 7 days | Scheduled over a week ago, no outcome recorded | Record the result — offer or reject |
| Offer Sent | 7 days | Offer is out, no answer either way | Follow up and record the response |
| Rejected | Never | Finished | Nothing |

The 3-day and 7-day limits are assumptions based on the customer's message. They live in a settings file so the customer can change them without touching any code.

Not every stuck candidate is straightforward, though. Sometimes the data is incomplete. So "stuck" actually has a few flavors:

| Flavor | What it means |
|---|---|
| **Stuck** | Over the limit, manager known — goes straight to that manager's list |
| **Stuck, unassigned** | Over the limit but no hiring manager on record — goes to the office manager's Unassigned list |
| **Stuck, age unknown** | Open status but no Status Date — can't compute days, flagged for a manual check |
| **Needs review** | Unknown status, future date, or conflicting duplicate rows — something doesn't add up |

These aren't different definitions of stuck. They're the same definition applied to data that gets messier. Each flavor has a different owner because the right person to act on "this candidate is stuck" is different from the right person to act on "this row has no date."

---

## Questions I would ask the customer

Before shipping this, I'd want answers to these:

1. **Does "Send Assessment" mean we still need to send it, or that it's been sent and we're waiting?** The next action is completely different. *(Assumed: not sent yet — see assumptions.)*

2. **How do you record an accepted offer?** There's no "Hired" or "Accepted" status in the export. Right now, an accepted offer looks stuck forever at Offer Sent.

3. **Can a candidate legitimately move backward in your system?** The export has two candidates (Tara Reyes, Rosa Lopez) with a newer date at an earlier stage. Data error or real re-application? The tool flags these but doesn't drop them.

4. **What is the export scope — all open candidates, or just last week's new ones?** If filtered to recent applicants, the oldest stuck candidates are invisible to the tool entirely.

5. **Who actually sends the assessment link — Discovered automatically, or someone on the team?** If the system sends it, "Send Assessment" stuck means the candidate is slow. If a person sends it, the team is slow. Different problem, different owner.

6. **After a manager reads the stuck list, where do they go to act on it?** Do they log into Discovered, reply to the email, or just call? Understanding what happens next shows where the friction lives after the tool does its job.

7. **Is there anything happening with a candidate that doesn't appear in the export?** Background check in progress, offer on hold, candidate asked for more time — if those states aren't in the CSV, the tool flags candidates as stuck when they're not. That erodes trust fast.

8. **How often does a manager handle something but forget to update Discovered?** If it's common, the stuck list will always have false positives. Good to know upfront so we can set expectations — or build a way for managers to mark something resolved without logging into the ATS.

---

## Input

- A CSV or Excel export from Discovered. Both formats are accepted because the sample file provided was `.xlsx` — ATS exports often come as Excel, and requiring the office manager to convert it before running adds a step she shouldn't have to do.
- Required columns: `Candidate Name`, `Email`, `Job Title`, `Hiring Manager`, `Status`, `Status Date`, `Assessment Score`. These are the minimum needed to decide if a candidate is stuck, who owns them, and how to contact them.
- The export is assumed to contain **all open candidates**, not just last week's new applicants. If it's filtered to recent ones, the oldest stuck candidates are invisible and the tool can't catch them.
- Columns can be in any order. Extra columns are ignored with a note. A missing required column stops the run with a plain message — better to fail loudly upfront than produce output the office manager can't trust.

---

## Output

**Format: Excel.** The office manager already works in Excel and the customer's sample file was an xlsx. An Excel output means she can open it, review it, and attach each tab to an email without touching any other tool.

**For each hiring manager:** one tab per manager in the summary workbook, sorted closest-to-hire first (Offer Sent before New candidate) so the most urgent rows are at the top — not buried. Within each group, longest-stuck candidate first.

Columns: Candidate, Email, Job, Status, Why stuck, Days stuck, Suggested next action, New or Still stuck.

**For the office manager:** a summary workbook with a tab for each manager, plus Unassigned, Needs a check, Week-over-week, and Data quality tabs. One file covers everything she needs to review and dispatch.

The Data quality tab shows every problem the tool found — blank fields, unreadable dates, duplicate rows, conflicting records — with the row number and candidate name for each. Nothing is fixed silently, because a silent fix is a hidden assumption.

Every run also prints a row reconciliation: stuck + unassigned + age unknown + not stuck + finished + needs review + merged duplicates = total rows read. If the numbers don't add up, the tool stops and says so. This is the trust guarantee — the office manager can verify the tool saw every row.

---

## Pipeline — what happens at each step

```
read_csv → validate → normalize → deduplicate → classify → compare → write_outputs
```

**read_csv** — Reads the file in chunks so a 10,000-row export doesn't blow up memory. Finds columns by header name, not by position — because ATS exports get reordered, and a tool that breaks on column order isn't robust.

**validate** — Checks required columns up front and stops immediately if one is missing or the file is empty. This is a deliberate fail-fast: a cryptic crash halfway through is harder to fix than a plain error at the start.

**normalize** — Puts everything into a consistent form before any comparison runs. Without this step, `Dana Wu` and `dana  wu` are different people, `11/12/2026` and `2026-11-12` are different dates, and deduplication and classification both produce wrong answers.
- Dates: accepts ISO, US, written, and Excel serial formats. Unreadable date → flagged as missing rather than guessed.
- Status: lowercased and trimmed. Unknown status → needs review, never counted as stuck.
- Email: lowercased and trimmed. Blank email → falls back to name for matching, with a warning.
- Names: lowercased, extra spaces collapsed, punctuation stripped. `D. Wu` is not auto-merged — abbreviations are flagged, not assumed.

**deduplicate** — Two rows are the same application if they share the same email and job title. Email + job was chosen as the dedup key because it's the smallest combination that uniquely identifies one person's application to one role — name alone has collisions, email alone misses multi-job candidates.
- Exact copy → keep one, report it
- Same application, different status or date → keep the row with the latest Status Date, because that's the most current truth we have
- Backward move (newer date, earlier stage) → keep latest, flag as "history looks odd, please confirm" — the tool never silently decides what a backward move means
- Same email, different job → not a duplicate, both rows stay

**classify** — Each row gets exactly one outcome: Stuck / Stuck unassigned / Age unknown / Not stuck / Finished / Needs review / Merged duplicate. Every row lands somewhere because the row-accounting check at the end requires the numbers to balance — a row that falls through the cracks would break that invariant.

**compare** — Loads the history file from the last run and labels each stuck candidate. The office manager doesn't just need to know who's stuck today — she needs to know what changed. A candidate stuck for the third week in a row is a different problem from one who just showed up.
- **New this week** — stuck now, wasn't stuck last run
- **Still stuck** — stuck in both runs, days carried over
- **Moved on** — stuck last run, resolved now
- **Dropped from export** — was stuck last run, missing from this file entirely (flagged, not assumed resolved — could be a filtered export)

First run has no history, so every candidate is labelled "first run."

**write_outputs** — Runs the row reconciliation check *before* writing, not after. If the numbers don't balance, nothing is written. A partial output that looks complete is worse than no output at all.

---

## Assumptions

| What | Assumed | Why |
|---|---|---|
| Export scope | All open candidates, not just recent applicants | If the export is filtered to last week's new ones, candidates stuck for 2+ weeks are invisible. The tool can't flag what it can't see. |
| Terminal status | Only `Rejected` — no Accepted or Hired | That's all the sample data shows. An accepted offer currently looks stuck — this is the most important assumption to validate with the customer. |
| Day limits | 7d for passive stages (New, Send Assessment, Interview Scheduled, Offer Sent) — 3d for active stages (Assessment Completed, Interview Requested) | The customer said "more than a week" for general stuck. 3 days was chosen for the two stages where the candidate has already done their part — those deserve a faster response. All limits live in settings.yaml and can be changed without touching code. |
| Run date | Today's date | The customer exports and runs on Mondays, so today is the right reference point. A `run_date` override exists in settings.yaml for cases where the export and run dates differ. |
| Dedup key | Normalized email + job title | Email alone misses someone applying to two jobs. Name alone has collisions. Email + job is the smallest key that uniquely identifies one application. Falls back to name if email is blank. |
| Conflict resolution | Latest Status Date wins | When two rows describe the same application, the most recent status is the most current truth. First-seen would silently ignore progress the candidate has made. |
| Ambiguous dates | Read as MM/DD/YYYY with a warning | The sample data and the customer are US-based. A warning is logged so the office manager can spot any misreads. |
| Manager emails | Not in the export — mapped via managers.csv | The export only has names. A separate mapping file is the simplest approach that doesn't require a database or API call. |
| Run schedule | Weekly and consistent | The week-over-week comparison only stores the last run. A skipped week makes returning candidates appear as "new this week." This is a known limitation — documented in what to build next. |

---

## What to build next

The tool still requires two manual steps: the office manager exports the CSV herself, and she sends the emails herself. Those are the next two things to remove.

**Step 1 — Auto-send.** Add an email send at the end of the pipeline. The manager mapping file already has the addresses. Add a sender credential to config and each workbook goes out automatically after the run. The office manager's job becomes: run one command on Monday morning.

**Step 2 — Remove the export step.** Discovered likely has an API or webhook. Connect to it so the tool pulls its own data on a schedule and the manual export disappears. If there's no API, a watched folder works as an interim: drop the file in, the tool picks it up.

**Step 3 — Track accepted offers.** Right now, an accepted offer looks stuck forever because there's no "Hired" status. The customer needs either a new status in Discovered or a manual column in the export. This is the highest-value conversation to have with them next.

---

## Phase 2 — after judge feedback

The Phase 1 tool produced one `summary.xlsx` with a tab per hiring manager. The judge's feedback was direct: the office manager still had to manually split that file and email each manager their tab. That is part of the two hours the tool was supposed to eliminate.

Phase 2 fixes the last mile. One command now produces one send-ready file per hiring manager, emails it automatically, and sends the office manager her own files. The office manager's job is: run the command, done.

---

### What changed in the output

| File | Who receives it | Emailed? |
|---|---|---|
| `summary.xlsx` | Internal only — master record | No |
| `{First}_{Last}_MM-DD-YYYY.xlsx` | Each hiring manager | Yes — automatically |
| `assignments_needed.xlsx` | Office manager | Yes — automatically |
| `changes_this_week_MM-DD-YYYY.xlsx` | Office manager | Yes — automatically |

Each hiring manager workbook has two tabs: **Candidate Follow-Ups** (their stuck candidates, same columns as before) and **Data Quality Issues** (problems in their candidates' rows — always present, even if empty).

`assignments_needed.xlsx` has the same two-tab structure for the office manager: candidates with no hiring manager on record, and data issues with no manager to route to.

---

### Where each candidate goes

| Candidate state | Manager on record? | Routes to |
|---|---|---|
| Stuck / Age unknown / Needs review | Yes | That manager's workbook, Tab 1 |
| Stuck / Age unknown / Needs review | No | `assignments_needed.xlsx`, Tab 1 |
| Data issue (warning or conflict) | Yes | That manager's workbook, Tab 2 |
| Data issue (warning or conflict) | No | `assignments_needed.xlsx`, Tab 2 |
| All rows | — | `summary.xlsx` (master, unchanged) |
| New or moved-on rows | — | `changes_this_week.xlsx` (office manager) |

Manager assignment takes priority. If a candidate has a manager on record, everything about that candidate — the stuck flag and any data issues — goes to that manager's workbook.

---

### The delegation loop — what happens when no manager is assigned

The office manager receives `assignments_needed.xlsx` after each run. If she needs to assign candidates from it, she runs:

```
python stuck_candidates.py assign
```

This is an interactive prompt that groups unassigned candidates by job title (one prompt per job, not per candidate) and writes the assignments to `config/assignments.csv`. Re-running the tool on the same export then routes those candidates to the right manager and emails their workbook. The list in `assignments_needed.xlsx` shrinks each cycle until everyone is assigned.

---

### Email delivery — now automated

Step 1 from the original roadmap ("add an email send at the end of the pipeline") shipped in Phase 2.

Emails go out automatically at the end of every run via SMTP. One email per hiring manager attaches their workbook. One email to the office manager attaches `assignments_needed.xlsx` and `changes_this_week.xlsx`. Email bodies are dynamic — the candidate and issue counts in each body are pulled from the actual output at send time.

SMTP credentials live in environment variables (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`). A failure sending to one manager does not abort the others. For testing without a live SMTP server, the `--eml-dir` flag writes emails as `.eml` files to disk instead.

---

### What still needs to be built

Steps 2 and 3 from the original roadmap are still open:

**Step 2 — Remove the export step.** The office manager still exports manually from Discovered. An API connection or watched-folder would remove this step.

**Step 3 — Track accepted offers.** Still the highest-value gap. An accepted offer still looks stuck at Offer Sent because there is no Hired status in the export. This needs a conversation with the customer before the tool can be fully trusted.

---

### Acceptance criteria — Definition of Done

Before writing any code, I defined what a successful Monday morning looks like for the office manager and translated it into six formal acceptance criteria covering: functional correctness (the three customer-described scenarios), data integrity (the row accounting invariant), exception handling (nine edge conditions), actionable output, repeatability, and a five-step customer acceptance workflow.

See: `My definition of done.pdf` at the repo root.

Note: sections 3.4 and 3.7 of that document reflect the Phase 1 output format (tabs in a single summary workbook, manual email delivery). Phase 2 changed both — the output is now per-manager workbooks and email is automated. The functional correctness, integrity, exception handling, and repeatability criteria in sections 3.1–3.3 and 3.5–3.6 are unchanged and fully met.

---

## What reuses across 200 customers

The pipeline itself — validate, normalize, deduplicate, classify, compare, write — has no assumptions baked in about which ATS the data came from. Every customer-specific value lives in config, not in code. That means:

**Reuses unchanged:**
- The full pipeline. It's stateless per run and ATS-agnostic.
- The `settings.yaml` schema — every ATS has stages and day limits. A new customer fills in the same schema with their own stage names and thresholds.
- The `managers.csv` pattern — name-to-email mapping is universal.
- The row-accounting invariant — every row must be accounted for. Every customer needs this trust guarantee.
- The EDA profiler — showing the customer what's in their file before acting on it is table stakes for any data workflow.

**Needs adaptation per customer:**
- **The reader.** Each ATS exports different column names and date formats. A small adapter per ATS maps their column names onto the pipeline's internal field names. That's the only layer that changes.
- **The history store.** A flat `history.json` file works on one machine. At 200 customers run from a central service, history moves to a database table (one row per candidate key per run, tenant-scoped).
- **The writer.** Some customers will want Slack notifications instead of Excel, or results posted back into the ATS. The writer becomes a pluggable adapter.

**The shape at scale:**

One central service receives a file or webhook event per customer, looks up that customer's config folder, runs the same pipeline, and dispatches output through that customer's writer. Adding customer 201 means: create a config folder, write a one-page reader adapter for their ATS, register them. No pipeline code changes.

**Known gaps before calling this a platform:**
- The dedup key breaks if a customer's ATS doesn't export email addresses. That needs a fallback key and a warning.
- The week-over-week comparison assumes consistent scheduling. A customer who skips a week sees everyone labelled "new this week." A database history with per-day snapshots would fix that, at the cost of a heavier dependency.

Both gaps are likely to surface at 200 customers. They're the first things to harden before this becomes a real multi-tenant platform.
