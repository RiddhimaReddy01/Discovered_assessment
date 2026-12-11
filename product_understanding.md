# Stuck candidates: offer, unassigned and dedupe rules

Dec 10, 2026 · @Riddhima

## Goal and scope

The tool reads the customer's weekly applicant export and produces one list of stuck candidates for each hiring manager, ready to send. This page records the decisions behind it, in the order the tool applies them: definition, data profile, cleaning, week-over-week view, then output.

The export is assumed to hold every open candidate, not only last week's applicants. A candidate stuck for three weeks would be missing from a list of new applicants and would never be flagged. If the customer's export turns out to be limited to recent applicants, the summary should say so, since the oldest stuck candidates would be invisible.

## Definition of "stuck"

A candidate is stuck when their application has stayed in one open status longer than that status's allowed number of days, so the next step is overdue and someone on the hiring side owns it. Days stuck = run date minus Status Date. The run date is today unless the user passes an export date.

### Label: is this candidate stuck, and why

Each open status has a day limit. The label is the status plus the days stuck, and it carries the reason and the suggested next action.

| Status | Stuck when | Why it is stuck | Suggested next action |
| --- | --- | --- | --- |
| New candidate | More than 7 days | Applied, nobody has reviewed them | Review the application and decide whether to send the assessment |
| Send Assessment | More than 7 days | Assessment not completed | Send the assessment, or remind the candidate to finish it |
| Assessment Completed | More than 3 days | Finished the assessment, nobody has called | Review the result and call the candidate to request an interview |
| Interview Requested | More than 3 days | Invited to interview, never booked | Call or text the candidate to book a time |
| Interview Scheduled | More than 7 days | Scheduled over a week ago, no outcome recorded (the export has no interview date, only when the status changed) | Record the outcome: make an offer or reject |
| Offer Sent | More than 7 days | Offer is out, not accepted and not rejected | Follow up on the offer and record the answer |
| Rejected | Never | Finished | None |

The 3-day and 7-day numbers are assumptions drawn from the customer's message ("more than a week in one status"). They live in a settings file, so the customer can change them without touching code. `Rejected` is the only final status in the export, because it has no "Accepted" or "Hired" status.

### Target: where each candidate goes

Each row, after deduplication, ends up in exactly one of these outcomes. Nothing is dropped.

| Outcome | When | Where it appears |
| --- | --- | --- |
| Stuck | Open status, past its day limit, has a hiring manager | That manager's list |
| Stuck, unassigned | Stuck but no hiring manager on record | "Unassigned" list for the office manager, with the note "assign a hiring manager" |
| Stuck, age unknown | Open status but no usable Status Date, so days cannot be counted | "Needs a check" list for the office manager (and the manager's list if one is known), marked "days unknown" |
| Not stuck | Open status, still within its day limit | Counted in the summary only |
| Finished | Status is `Rejected` | Counted in the summary only |
| Needs review | Unknown status, future date, or conflicting duplicate rows | "Needs a check" list with the reason |
| Merged duplicate | Exact copy of another row | Counted in the summary, with the name |

A person who applied to several jobs shows up once per job, on the list of that job's hiring manager. Each application is judged separately.

## Know the data (EDA)

Before any rule runs, the tool reads the file and prints a short profile, so the office manager sees what she has. The sample file gives this profile:

| Check | Sample file result |
| --- | --- |
| Rows and columns | 47 rows, 7 columns (Candidate Name, Email, Job Title, Hiring Manager, Status, Status Date, Assessment Score) |
| Rows per status | Interview Scheduled 10, Send Assessment 9, Assessment Completed 9, Offer Sent 6, New candidate 5, Interview Requested 4, Rejected 4 |
| Rows per hiring manager | Dana Wu 20, Mike Torres 17, blank 10 (all Electrician jobs) |
| Rows with no Status Date | 5 |
| Exact duplicate rows | 1 (Hana Lee, HVAC Technician) |
| Same person and job, different status | 2 (Tara Reyes, HVAC Technician; Rosa Lopez, Plumber) |
| People with several jobs | Lena Lee has 3 jobs; Rosa Lopez, Eli Kim, Pia Lee and Ivan Santos have 2 each |
| Date range in file | Nov 10 to Nov 30, 2026 |

This profile is the first thing in the summary workbook. The profile numbers are re-computed on every run, and the sample numbers above are an example.

## Cleaning the data, in the order the tool runs it

The tool never guesses silently and never crashes on a bad row. It works in four steps: check the file's structure, normalize values, merge duplicates, then report everything it found.

### Step 1: Structure checks

| Problem | Handling |
| --- | --- |
| Columns in a different order | Columns are found by header name, not position |
| Extra column the tool has not seen | Ignored, with a note naming it |
| Required column missing | Stop with a plain message naming the missing column |
| Empty file | Stop with "The file has no applicants" and send nothing |
| 10,000+ rows | Read row by row so memory stays small. Tested with a generated large file |

### Step 2: Normalization

Values are put into one consistent form before anything is compared.

| Field | Rule |
| --- | --- |
| Dates | Accept ISO (2026-11-12), US (11/12/2026), written (Nov 12, 2026) and Excel date numbers. An unreadable date is treated as missing and reported |
| Ambiguous date such as 03/04/2026 | Read as US month/day, with a warning naming the row |
| Date in the future | Flagged as needs review, days stuck not computed |
| Status | Matched ignoring case and extra spaces. An unknown status goes to needs review and is never counted as stuck or fine |
| Email | Lowercased and trimmed. A blank email falls back to name for matching, with a warning |
| Job title | Lowercased and trimmed, used in the matching key |
| Assessment Score | Never used to decide stuck. A score that does not fit the status (for example on a `Send Assessment` row) is listed as a warning |

#### Names: one rule for candidates and managers

Candidates and hiring managers go through the same normalization before any comparison. The tool makes a matching key by lowercasing, trimming spaces at both ends, collapsing repeated spaces into one, and removing punctuation such as periods and commas. Two values with the same key are the same person.

| Value | Key | Result |
| --- | --- | --- |
| Dana Wu | dana wu | Same manager |
| dana  wu (extra space, lowercase) | dana wu | Same manager |
| D. Wu | d wu | Different key, so flagged as similar, not merged |

The tool never merges names that differ after normalization, because that could join two real people. Instead it reports names that look alike (same last name and the same first initial) so a person can decide. The display name is the spelling used most often in the file.

For candidates, the key is the normalized email plus the normalized job title, as in Step 3 below. For managers, the key is the normalized name, and each key is looked up in the manager mapping file for an email address. A manager key with no mapping is reported in the data quality section.

### Step 3: Deduplication

Two rows are the same application when they share the same email and the same job title, after lowercasing and trimming spaces. Name is used only when the email is blank. Duplicates are merged, never deleted without a report.

| Situation | Rule |
| --- | --- |
| Exact duplicate (every field identical) | Keep one row and report "1 exact duplicate merged" |
| Same email and job, different status or date | Keep the row with the latest Status Date, because it is the most recent event. Report it as a conflict with both rows shown |
| One row has a date, the other is blank | Keep the row with the date |
| Same date, or both blank | Keep the row furthest along the pipeline: New candidate, Send Assessment, Assessment Completed, Interview Requested, Interview Scheduled, Offer Sent. `Rejected` beats everything |
| Hiring manager differs | Use the non-blank one. If both are filled and differ, keep the latest row's manager and flag it |
| Score differs | Use the non-blank one. If both are filled and differ, keep the latest row's score and flag it |
| Same email, different job | Not a duplicate. Both applications stay |

Latest date wins, not furthest stage, because a candidate can legitimately move backward (a re-application, a status reset). One sample case shows why the flag matters: Tara Reyes has `Offer Sent` on Nov 24 and `New candidate` on Nov 30. A newer, earlier-stage row is a backward move, so the tool keeps the Nov 30 row and marks it "history looks odd, please confirm".

A second sample case follows the same pattern: Rosa Lopez, Plumber, has `Interview Scheduled` on Nov 17 and `New candidate` on Nov 28. Both cases are kept as the latest row and flagged for confirmation.

### Step 4: Data quality report

After cleaning, the tool lists every problem it found. Nothing is fixed silently, and no row is dropped.

| Problem | Seen in sample file | Handling |
| --- | --- | --- |
| No hiring manager | 10 rows, all Electrician jobs | Goes to the Unassigned list |
| No Status Date | 5 rows | Days stuck cannot be counted. Listed as "days unknown" |
| Exact duplicate merged | Hana Lee, HVAC Technician | Reported with the row removed |
| Conflicting duplicates | Tara Reyes (HVAC Technician) and Rosa Lopez (Plumber) | Resolved by the Step 3 rules and shown with both rows |
| Manager with no email in the mapping file | Sample addresses cover Dana Wu and Mike Torres | Flagged, and the list goes to the office manager |
| Names that look alike | Not in sample | Listed for a person to decide, never merged |
| Same person, several jobs | Lena Lee (3 jobs); Rosa Lopez, Eli Kim, Pia Lee, Ivan Santos (2 jobs each) | Kept as separate applications, noted in the profile |

Every run starts with a summary that accounts for every row, so the office manager can see that nothing went missing.

1. **Row reconciliation.** Rows read = stuck + stuck unassigned + days unknown + not stuck + finished + needs review + merged duplicates. If the numbers do not add up, the tool stops and says so instead of sending lists.
2. **Header check.** Required columns (Candidate Name, Email, Job Title, Hiring Manager, Status, Status Date) are found by name. Missing ones stop the run. Unfamiliar ones are listed as ignored.
3. **Per-row checks.** Blank fields, unreadable dates, future dates, unknown statuses, invalid emails and score mismatches each add a line to a "Data quality" section with the row number and candidate.
4. **Duplicate report.** Each merge and each conflict is listed with the rows involved and which one was kept.
5. **Per-manager check.** Each manager's list shows how many candidates are stuck and how many rows belonged to that manager in total.

The test evidence for the exercise uses these runs: the sample file, a messy file with mixed date formats and reordered columns, an empty file, a file with an unseen extra column, and a generated file of 10,000+ rows.

## Week-over-week view

Each run saves a small history file listing the candidates who were stuck, with their matching key and run date. The next run compares against it:

| Label | Meaning |
| --- | --- |
| New this week | Stuck now, was not stuck in the last run |
| Still stuck | Stuck now and stuck in the last run, with the days stuck carried over |
| Moved on | Stuck last run, no longer stuck (status changed or finished) |
| Dropped from export | Stuck last run, missing from this file. Flagged, not assumed resolved |

On the first run there is no history, so every row is labelled "first run" instead. The history file is the only thing kept between runs, and it holds no more than what the output already shows.

## Output format

The output is Excel files, because the office manager already works in spreadsheets and each manager can open one without installing anything.

- **One workbook per hiring manager**, ready to attach to an email. Named with the manager and the run date, for example `Dana Wu - stuck candidates - 2026-12-10.xlsx`.
- **One summary workbook for the office manager** with tabs for each manager, Unassigned, Needs a check, Week over week, and Data quality.

Each manager's list reads as follows:

- Grouped by why the candidate is stuck. Groups run closest to a hire first: Offer Sent, Assessment Completed, Interview Requested, Interview Scheduled, Send Assessment, New candidate.
- Within each group, the longest-stuck candidate comes first.
- Columns: Candidate, Candidate email, Job, Status, Why stuck, Days stuck, Suggested next action, and New or Still stuck.

Manager email addresses are not in the export. A small mapping file (manager name, email) is used for the file names and cover line. For now it holds sample addresses such as `dana.wu@example.com`, and a manager with no mapping is flagged and their file goes to the office manager.

## Questions for the customer

- [ ] Does `Send Assessment` mean "we still need to send it" or "sent, waiting on the candidate"? The next action depends on it.
- [ ] How many days is too long for `Assessment Completed` and `Interview Requested`? We assumed 3.
- [ ] How do you record an accepted offer? The export has no "Accepted" or "Hired" status.
- [ ] Can a candidate legitimately move backward in your system, as in the Tara Reyes rows?
- [ ] Who should receive the Unassigned list: the office manager, or an owner?
- [ ] Is "today" the day the tool runs, or the day of the export?

Reuse across customers: the stage order, day limits, next-action wording and column names are settings, not code. A new customer changes the settings file.

## What to build next

### For this customer

The tool still requires the office manager to (a) export the CSV manually and (b) email the files herself. Those two manual steps are where the remaining two hours go. The next build removes them.

**Step 1 — Scheduled auto-send.** Add an SMTP or SendGrid call at the end of the pipeline so each manager's workbook is emailed automatically after the run. The manager mapping already holds the email addresses; it just needs a sender credential in config. The office manager's job becomes: run one command on Monday morning, done.

**Step 2 — Remove the export step.** Discovered likely has an API or a webhook. Subscribe to it so the tool pulls its own data on a schedule (a cron job or cloud scheduler), and the Monday manual export disappears entirely. If Discovered does not expose an API, a watched shared folder works as an interim: the manager drops the file in, the tool picks it up and runs.

**Step 3 — Track the offer pipeline.** The export has no "Accepted" or "Hired" status, so accepted offers are invisible. The customer needs either a new status in Discovered or a manual column. Without it, an accepted offer looks stuck forever. Raising this with Discovered is the highest-value next conversation.

### How it scales to 200 customers

The pipeline is already built in layers, and every customer-specific value lives in config, not in code.

**What reuses unchanged:**
- The full pipeline (validate → normalize → deduplicate → classify → compare → write). It is stateless per run and has no assumptions about which ATS the data came from.
- The `settings.yaml` schema — every ATS has stages and day limits. A new customer fills in the same schema with their own stage names and thresholds.
- The `managers.csv` pattern — name-to-email mapping is universal.
- The row-accounting invariant — the guarantee that every row is accounted for is a trust primitive every customer needs. It travels with the pipeline.
- The EDA profiler — showing the customer what is in their file before acting on it is table stakes for any data workflow.

**What needs adaptation per customer:**
- **The reader.** Each ATS exports different column names and date formats. This is the only layer that changes per integration; a small adapter maps the ATS's column names onto the pipeline's internal field names.
- **The history store.** The flat `history.json` works on one machine. At 200 customers run from a central service, history moves to a database table (one row per candidate key per run, tenant-scoped).
- **The writer.** Some customers will want Slack notifications instead of Excel, or results posted back into the ATS. The writer becomes a pluggable adapter behind a small interface.

**The resulting platform shape:**

One central service receives a file or a webhook event per customer, looks up that customer's config folder (settings + managers + reader adapter), runs the same pipeline, and dispatches output through that customer's writer adapter. Adding customer 201 is: create a config folder, write a one-page reader adapter for their ATS, and register them. No pipeline code changes.

**Where the limits are:**

The deduplication key (email + job title) breaks if a customer's ATS does not export email addresses — some older systems only have candidate names. That would need a fallback key and a warning, not a code rewrite, but it is a known gap. The week-over-week comparison assumes the customer runs the tool on a consistent schedule; a customer who skips a week will see every candidate labelled "new this week" rather than "still stuck for three weeks." A database history with per-day snapshots would fix that, at the cost of a heavier dependency. At 200 customers both issues are likely to surface; they are the first things to harden before calling the pipeline a platform.
