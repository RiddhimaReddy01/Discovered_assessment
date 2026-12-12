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

At each stage, someone on the hiring side has a job to do. If they don't do it in time, the candidate gets stuck. The tool catches that.

One gap worth noting: the export has no "Hired" or "Accepted" status. `Rejected` is the only terminal status. That means an accepted offer looks stuck forever in this data. That needs to be fixed with the customer before this tool is fully trustworthy.

---

## What "stuck" means

A candidate is stuck when their application has sat in the same open status longer than that status allows. Days stuck = today's date minus the Status Date on the row.

Each status has a time limit. Cross it and you're stuck.

| Status | Limit | Why it matters | What to do |
|---|---|---|---|
| New candidate | 7 days | Applied and nobody has looked at them | Review and decide whether to send the assessment |
| Send Assessment | 7 days | Assessment hasn't been completed | Send it, or nudge the candidate to finish |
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

1. **Does "Send Assessment" mean we still need to send it, or that it's been sent and we're waiting?** The next action is completely different depending on the answer.
2. **How do you record an accepted offer?** There's no "Hired" or "Accepted" status in the export. Right now, an accepted offer looks stuck forever.
3. **Can a candidate legitimately move backward in your system?** The export has two candidates (Tara Reyes, Rosa Lopez) with a newer date at an earlier stage. Is that a data error or a real re-application?
4. **Who owns the Unassigned list — the office manager, or someone else?**
5. **Is "today" the day the tool runs, or the date on the export file?** For Monday runs on a Friday export, those are different numbers.
6. **Are 3 days and 7 days actually the right thresholds for each stage?** We assumed them. Worth a quick confirmation.

---

## Input

- A CSV export from Discovered (the customer's ATS)
- Required columns: `Candidate Name`, `Email`, `Job Title`, `Hiring Manager`, `Status`, `Status Date`, `Assessment Score`
- The export is assumed to contain **all open candidates**, not just last week's new applicants. If it's filtered to recent ones, the oldest stuck candidates are invisible and the tool can't catch them.
- Columns can be in any order. Extra columns are ignored with a note. A missing required column stops the run with a plain message.

---

## Output

**For each hiring manager:** one Excel workbook, named `Dana Wu - stuck candidates - 2026-12-10.xlsx`, ready to attach to an email. Candidates grouped by why they're stuck, with the most urgent stages first (Offer Sent before New candidate). Within each group, longest-stuck candidate at the top.

Columns: Candidate, Email, Job, Status, Why stuck, Days stuck, Suggested next action, New or Still stuck.

**For the office manager:** one summary workbook with a tab for each manager, plus Unassigned, Needs a check, Week-over-week, and Data quality tabs.

The Data quality tab shows every problem the tool found — blank fields, unreadable dates, duplicate rows, conflicting records — with the row number and candidate name for each. Nothing is fixed silently.

Every run also prints a row reconciliation: stuck + unassigned + age unknown + not stuck + finished + needs review + merged duplicates = total rows read. If the numbers don't add up, the tool stops and says so.

---

## Pipeline — what happens at each step

```
read_csv → validate → normalize → deduplicate → classify → compare → write_outputs
```

**read_csv** — Reads the file in chunks so a 10,000-row export doesn't blow up memory. Finds columns by header name, not by position, so a reordered export still works.

**validate** — Checks that all required columns are present. Stops on an empty file. Notes any extra columns it's never seen.

**normalize** — Puts everything into a consistent form before any comparison runs:
- Dates: accepts ISO (`2026-11-12`), US (`11/12/2026`), written (`Nov 12 2026`), and Excel serial numbers. Unreadable date → flagged as missing.
- Status: lowercased and trimmed. Unknown status → needs review, never counted as stuck.
- Email: lowercased and trimmed. Blank email → falls back to name for matching, with a warning.
- Names (candidates and managers): lowercased, extra spaces collapsed, punctuation stripped. `Dana Wu` and `dana  wu` become the same key. `D. Wu` does not — it's flagged as similar but never merged automatically.

**deduplicate** — Two rows are the same application if they share the same email and job title (after normalizing). Rules:
- Exact copy → keep one, report it
- Same application, different status or date → keep the row with the latest Status Date
- Backward move (newer date, earlier stage) → keep latest, flag as "history looks odd, please confirm"
- Same email, different job → not a duplicate, both rows stay

**classify** — Each row gets one outcome: Stuck / Stuck unassigned / Age unknown / Not stuck / Finished / Needs review / Merged duplicate. Every row lands somewhere. Nothing is dropped.

**compare** — Loads the history file from the last run and labels each stuck candidate:
- **New this week** — stuck now, wasn't stuck last run
- **Still stuck** — stuck in both runs, days carried over
- **Moved on** — stuck last run, resolved now
- **Dropped from export** — was stuck last run, missing from this file entirely (flagged, not assumed resolved)

First run has no history, so every candidate is labelled "first run."

**write_outputs** — Builds the per-manager workbooks and the summary workbook. Runs the row reconciliation check before writing. If the numbers don't balance, it stops.

---

## Assumptions

| What | Assumed |
|---|---|
| Export scope | All open candidates, not just recent applicants |
| Terminal status | Only `Rejected` — no Accepted or Hired |
| Day limits | 7d for New candidate, Send Assessment, Interview Scheduled, Offer Sent — 3d for Assessment Completed, Interview Requested |
| Run date | Today, unless the user passes an explicit export date |
| Dedup key | Normalized email + job title (falls back to name if email is blank) |
| Conflict resolution | Latest Status Date wins |
| Ambiguous dates | Read as US month/day, with a warning |
| Manager emails | Not in the export — a `managers.csv` file maps names to addresses |
| Run schedule | Customer runs weekly and consistently — a skipped week makes returning candidates look "new this week" |

---

## What to build next

The tool still requires two manual steps: the office manager exports the CSV herself, and she sends the emails herself. Those are the next two things to remove.

**Step 1 — Auto-send.** Add an email send at the end of the pipeline. The manager mapping file already has the addresses. Add a sender credential to config and each workbook goes out automatically after the run. The office manager's job becomes: run one command on Monday morning.

**Step 2 — Remove the export step.** Discovered likely has an API or webhook. Connect to it so the tool pulls its own data on a schedule and the manual export disappears. If there's no API, a watched folder works as an interim: drop the file in, the tool picks it up.

**Step 3 — Track accepted offers.** Right now, an accepted offer looks stuck forever because there's no "Hired" status. The customer needs either a new status in Discovered or a manual column in the export. This is the highest-value conversation to have with them next.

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
