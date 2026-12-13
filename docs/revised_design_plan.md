# Revised Design Plan

Source of truth: `docs/feedback_revision.md`

---

## 1. Workflow Paths

Five distinct paths through the system. Every row takes exactly one candidate path and zero or one issue path.

### Candidate paths

| Path | Trigger | Destination |
|---|---|---|
| **A — Assigned stuck** | outcome `STUCK` or `AGE_UNKNOWN` or `NEEDS_REVIEW`, `manager_norm` present | Hiring manager workbook Tab 1 |
| **B — Unassigned stuck** | outcome `STUCK_UNASSIGNED` or `AGE_UNKNOWN`/`NEEDS_REVIEW` with no `manager_norm` | `assignments_needed.xlsx` Tab 1 |
| **C — Not stuck** | outcome `NOT_STUCK` or `FINISHED` | summary.xlsx only (no personal workbook) |
| **D — Newly assigned** | previously Path B, now in `assignments.csv` | Re-routed to Path A on next run |
| **E — Week-over-week change** | `wow_label` is `new` or `moved on` | `changes_this_week_MM-DD-YYYY.xlsx` (office manager only) |

### Issue paths (independent of candidate path)

| Path | Trigger | Destination |
|---|---|---|
| **F — Assigned data issue** | Warning or Conflict, `manager_norm` present | Hiring manager workbook Tab 2 |
| **G — Unassigned data issue** | Warning or Conflict, `manager_norm` blank | `assignments_needed.xlsx` Tab 2 |

**Rule:** assignment takes priority over issue type. Manager on record → their workbook for both rows and issues.

---

## 2. End-to-End Workflow

```
INPUT: ATS CSV export
         │
         ▼
   read_csv  ──────────────────────────────────────────────► raw rows + headers
         │
         ▼
   validate  ──────────────────────────────────────────────► issues[] (Warnings)
         │
         ▼
   normalize ──────────────────────────────────────────────► email_norm, job_norm, status_norm, date
         │
         ▼
   profile   ──────────────────────────────────────────────► DataProfile (row count, date range)
         │
         ▼
   deduplicate ────────────────────────────────────────────► issues[] (Conflicts)
         │
         ▼
   classify  ──────────────────────────────────────────────► outcome per row
         │
         ▼
   compare   ──────────────────────────────────────────────► wow_label, issues[] (wow Warnings)
         │
         ▼
   row accounting check (abort on mismatch)
         │
         ▼
   write_outputs
         ├─ load managers.csv (display_name, email, role)
         ├─ load assignments.csv (patch manager_norm, upgrade STUCK_UNASSIGNED → STUCK)
         ├─ split rows by path (A/B/C/D/E above)
         ├─ split issues by path (F/G above)
         │
         ├─ write summary.xlsx  ◄── master, internal only, unchanged
         │       Tabs: Overview, [per manager], No Hiring Manager,
         │             Changes This Week, Data Quality Issues
         │
         ├─ for each hiring_manager in managers.csv with rows in Path A or F:
         │       write {First}_{Last}_MM-DD-YYYY.xlsx
         │           Tab 1 — Candidate Follow-Ups  (Path A rows, sorted closest-to-hire)
         │           Tab 2 — Data Quality Issues   (Path F rows; always present, may be empty)
         │       send Email A via SMTP
         │
         ├─ write assignments_needed.xlsx
         │       Tab 1 — Assignment Required       (Path B rows)
         │       Tab 2 — Data Issues to Delegate   (Path G rows)
         │
         ├─ write changes_this_week_MM-DD-YYYY.xlsx
         │       Single tab (Path E rows)
         │
         ├─ send Email B to office_manager via SMTP
         │       Attachments: assignments_needed.xlsx + changes_this_week file
         │
         └─ write output/unassigned.csv  ◄── intermediate, feeds `assign` sub-command
         │
         ▼
   update data/history.json
         │
         ▼
OUTPUT: summary.xlsx  (internal)
        {Manager}_MM-DD-YYYY.xlsx × N  (emailed to hiring managers)
        assignments_needed.xlsx         (emailed to office manager)
        changes_this_week_MM-DD-YYYY.xlsx (emailed to office manager)
```

---

## 4. Delegation Workflow

Handles the case where candidates have no assigned manager at run time.

```
Run tool (main pipeline)
  │
  ├─ Assigned rows ──────────────────► Hiring manager workbooks + emails  ✓ done
  │
  └─ Unassigned rows ────────────────► assignments_needed.xlsx  (emailed to office manager)
                                        output/unassigned.csv   (local, for next step)
         │
         ▼
   Office manager reviews assignments_needed.xlsx
         │
         ▼
   python -m stuck_candidates assign
     Reads output/unassigned.csv
     Groups candidates by Job Title (one prompt per job, not per candidate)
     Shows numbered manager list
     Writes selections to config/assignments.csv (append-only)
         │
         ▼
   Re-run tool on same export (or next week's export)
     assignments.csv merged: unassigned rows patched with manager_norm
     STUCK_UNASSIGNED upgraded to STUCK
     Rows re-routed to Path A → hiring manager workbooks + emails
         │
         └─ Still unassigned rows remain in assignments_needed.xlsx (shrinking each week)
```

### `assign` sub-command invocation

```
python -m stuck_candidates assign
python -m stuck_candidates assign --out output --managers config/managers.csv --assignments config/assignments.csv
```

Writes to `config/assignments.csv` (created on first use, appended thereafter).

---

## 5. Inputs and Outputs

### Inputs

| File | Required | Purpose |
|---|---|---|
| `<ats_export>.csv` | Yes | ATS data — one row per candidate/job pair |
| `config/managers.csv` | Yes | Manager registry: `normalized_name, display_name, email, role` |
| `config/settings.yaml` | Yes | Stuck thresholds per stage |
| `config/assignments.csv` | No | Office manager's manual assignments; created by `assign` sub-command |
| `data/history.json` | No | Last run's stuck keys for week-over-week diff; absent on first run |

### `managers.csv` schema (updated)

| Column | Values | Notes |
|---|---|---|
| `normalized_name` | lowercase, spaces | Lookup key |
| `display_name` | Full Name | Used in filenames and email body |
| `email` | send address | SMTP To: |
| `role` | `hiring_manager` or `office_manager` | Routes which outputs each person receives |

### `assignments.csv` schema

| Column | Values |
|---|---|
| `email_norm` | candidate email, lowercased |
| `job_norm` | job title, lowercased |
| `manager_norm` | matches `normalized_name` in managers.csv |

### Outputs

| File | Recipient | Emailed | Generated when |
|---|---|---|---|
| `output/summary.xlsx` | Internal only | No | Every run |
| `output/{First}_{Last}_MM-DD-YYYY.xlsx` | Each hiring manager | Yes | Manager has ≥1 row in Path A or F |
| `output/assignments_needed.xlsx` | Office manager | Yes | Every run |
| `output/changes_this_week_MM-DD-YYYY.xlsx` | Office manager | Yes | Every run |
| `output/unassigned.csv` | Tool-internal | No | Every run (feeds `assign` sub-command) |
| `data/history.json` | Tool-internal | No | Every run |

### Email specs

**Email A — one per hiring manager**

```
To:      {manager email}
Subject: Your stuck candidates — DD Mon YYYY
Body:    Hi {First}, {N} candidates need follow-up and {M} data issues need correction in ATS.
Attach:  {First}_{Last}_MM-DD-YYYY.xlsx
```

Sent even when Tab 1 is empty (manager has data quality issues only).

**Email B — office manager**

```
To:      {office_manager email}
Subject: Unassigned candidates + weekly changes — DD Mon YYYY
Body:    {N} candidates need assignment. {M} data issues have no manager. {K} changes this week.
Attach:  assignments_needed.xlsx
         changes_this_week_MM-DD-YYYY.xlsx
```

**SMTP config — env vars (placeholder; full mechanism TBD)**

```
SMTP_HOST   mail server hostname
SMTP_PORT   587 (STARTTLS) or 465 (SSL)
SMTP_USER   sender login
SMTP_PASS   sender password
SMTP_FROM   From: address shown to recipients
```

---

## 6. Edge Cases and Failure Paths

### Routing edge cases

| Case | Behaviour |
|---|---|
| Manager has zero stuck rows but has data quality issues | Email sent; Tab 1 has headers only, Tab 2 has rows |
| Manager in `assignments.csv` not found in `managers.csv` | Row stays unassigned; logged as a warning |
| Duplicate key in `assignments.csv` (same email_norm + job_norm) | Last row in file wins (DictReader overwrites) |
| Hiring manager has no rows at all (clean week) | No personal workbook written; no email sent |
| Office manager has no unassigned rows and no data issues | `assignments_needed.xlsx` written with headers only; email still sent |
| No week-over-week changes | `changes_this_week` file written with headers only; included in office manager email |

### Input failure paths

| Case | Current behaviour | Required behaviour |
|---|---|---|
| `managers.csv` missing | `_load_managers` returns `{}` — manager rows fall through to "unknown" tab | Abort with clear error before writing any output |
| `assignments.csv` missing | `_load_assignments` returns `{}` — skipped silently | Already correct |
| ATS CSV is empty | `validate` returns zero rows | Row accounting check catches it; exits cleanly |
| Row count mismatch | `sys.exit(1)` with detail | Already implemented |
| Ambiguous date (cannot parse) | Classified as `AGE_UNKNOWN` | Already implemented |

### Email failure paths

| Case | Required behaviour |
|---|---|
| SMTP credentials missing at run time | Abort before sending any email; print which env vars are missing |
| SMTP send fails for one manager | Log the error, continue sending remaining emails, report failures at end |
| No `office_manager` role in `managers.csv` | Skip office manager email; warn to stdout |
| Attachment file not found at send time | Skip that attachment, log warning |

### `assign` sub-command edge cases

| Case | Behaviour |
|---|---|
| `output/unassigned.csv` does not exist | Print "run the tool first", exit cleanly |
| Office manager presses 0 (Skip) for a job | Job stays unassigned; appears in next run's `assignments_needed.xlsx` |
| `config/assignments.csv` already has an entry for the same key | New entry appended; last-write-wins on next run |
| `config/managers.csv` has no rows | Print "no managers found", exit before prompting |
