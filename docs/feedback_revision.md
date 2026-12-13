# Feedback Revision: Output Format & Routing Logic

## Judge Feedback Summary

The current tool writes one `summary.xlsx` with all hiring manager tabs combined.
The office manager must manually split and distribute it — that is part of the two hours
the customer asked to eliminate.

**Required change:** one command produces one send-ready item per hiring manager
(their workbook, emailed) plus separate files for the office manager (also emailed).

---

## Output Files

| File | Recipient | Emailed? | Notes |
|---|---|---|---|
| `summary.xlsx` | Internal only | No | Preserved as-is — master record |
| `{First}_{Last}_MM-DD-YYYY.xlsx` | Each hiring manager | Yes | One file per manager |
| `assignments_needed.xlsx` | Office manager | Yes | Unassigned candidates + data issues |
| `changes_this_week_MM-DD-YYYY.xlsx` | Office manager | Yes | Trend tracking, week-over-week |

---

## Hiring Manager Workbook — `Dana_Walters_12-12-2026.xlsx`

One workbook per hiring manager. Two tabs always present (Tab 2 shows headers
even if no data quality issues exist for that manager).

**Tab 1 — Candidate Follow-Ups**

Columns: Candidate Name, Email, Job Title, Status, Days Waiting, Why Flagged, Next Action

Rows included:
- `STUCK` candidates assigned to this manager
- `AGE_UNKNOWN` candidates assigned to this manager
- `NEEDS_REVIEW` candidates assigned to this manager

**Tab 2 — Data Quality Issues**

Columns: Candidate, Email, Job Title, Issue Type, Problem, What to do

Rows included:
- Any Warning or Conflict where the candidate's `manager_norm` matches this manager
- Always present, even if empty (headers shown, no data rows)

---

## Office Manager Workbook — `assignments_needed.xlsx`

One workbook, refreshed each run.

**Tab 1 — Assignment Required**

Columns: Candidate Name, Email, Job Title, Status, Days Waiting, Why Flagged

Rows: all `STUCK_UNASSIGNED`, `AGE_UNKNOWN` and `NEEDS_REVIEW` rows with no manager.

**Tab 2 — Data Issues to Delegate**

Columns: Candidate, Email, Job Title, Issue Type, Problem, What to do

Rows: Warnings and Conflicts where `manager_norm` is blank.

---

## Office Manager Trends File — `changes_this_week_MM-DD-YYYY.xlsx`

Single tab. Sourced from the existing Changes This Week logic.
Office manager only — hiring managers do not receive this.

Columns: Candidate Name, Email, Job Title, Status, Change vs Last Run, Days Waiting

---

## Routing Table

| Candidate state | Manager assigned? | Routes to |
|---|---|---|
| `STUCK` | Yes | Hiring manager workbook Tab 1 |
| `STUCK` | No | `assignments_needed.xlsx` Tab 1 |
| `AGE_UNKNOWN` | Yes | Hiring manager workbook Tab 1 |
| `AGE_UNKNOWN` | No | `assignments_needed.xlsx` Tab 1 |
| `NEEDS_REVIEW` | Yes | Hiring manager workbook Tab 1 |
| `NEEDS_REVIEW` | No | `assignments_needed.xlsx` Tab 1 |
| Data issue (Warning/Conflict) | Yes | Hiring manager workbook Tab 2 |
| Data issue (Warning/Conflict) | No | `assignments_needed.xlsx` Tab 2 |
| All rows | — | `summary.xlsx` (master, unchanged) |
| `new` / `moved on` rows | — | `changes_this_week.xlsx` (office manager) |

**Rule:** assignment takes priority over issue type. Manager on record → their workbook.

---

## Delegation Loop

```
Run tool
  │
  ├─ Assigned rows ──► Hiring manager workbook (emailed)
  │
  └─ Unassigned rows ─► assignments_needed.xlsx (emailed to office manager)
         │
         ▼
   python -m stuck_candidates assign
   (interactive prompt, groups by job title, writes config/assignments.csv)
         │
         ▼
   Re-run tool on same export
         │
         ├─ Newly assigned ─► Respective hiring manager workbook (emailed)
         └─ Still unassigned ─► assignments_needed.xlsx again (shrinking list)
```

### `assign` sub-command UX

Groups unassigned candidates by job title — one prompt per job, not per candidate.

```
3 unassigned job(s) found.

  Job: Senior Recruiter, Enterprise Sales (2 candidates)
    - Jordan Lee  (18 days)
    - Casey Park  (12 days)

    1. Dana Walters
    2. Mike Chen
    3. Priya Nair
    0. Skip
  Assign to > _
```

Writes to `config/assignments.csv` (append-only). Merged on next run.

---

## `managers.csv` Schema

Add a `role` column to distinguish the office manager from hiring managers.

| Column | Values |
|---|---|
| `normalized_name` | lowercase key |
| `display_name` | full name for display and filenames |
| `email` | send address |
| `role` | `hiring_manager` or `office_manager` |

The tool reads all rows; `office_manager` rows receive `assignments_needed.xlsx`
and `changes_this_week.xlsx`. `hiring_manager` rows receive their own workbook.
Both are emailed via SMTP.

---

## Tab Mapping — summary.xlsx → Output Files → Emails

| Tab in summary.xlsx | Output file | Tab in output | Email to | Notes |
|---|---|---|---|---|
| `[Dana Walters]` (per manager) | `Dana_Walters_12-12-2026.xlsx` | Tab 1 — Candidate Follow-Ups | Hiring manager | One file + email per manager |
| `Data Quality Issues` (rows where manager = Dana) | `Dana_Walters_12-12-2026.xlsx` | Tab 2 — Data Quality Issues | Hiring manager | Same email, same attachment |
| `No Hiring Manager` | `assignments_needed.xlsx` | Tab 1 — Assignment Required | Office manager | |
| `Data Quality Issues` (rows where no manager) | `assignments_needed.xlsx` | Tab 2 — Data Issues to Delegate | Office manager | Same attachment |
| `Changes This Week` | `changes_this_week_12-12-2026.xlsx` | Single tab | Office manager | Second attachment, same email |
| `Overview` | `summary.xlsx` only | — | Nobody | Internal only, no email |

---

## Email Specs

**Email A — one per hiring manager**

```
To:      dana@company.com
Subject: Your stuck candidates — 12 Dec 2026
Body:    Hi Dana, 4 candidates need follow-up and 2 data issues need correction in ATS.
Attach:  Dana_Walters_12-12-2026.xlsx
```

- Sent even if Tab 1 is empty (manager has data quality issues only) — Tab 1 shows headers, no data rows.
- Body counts are dynamic: pulled from the actual row counts at send time.

**Email B — one to the office manager**

```
To:      officemanager@company.com
Subject: Unassigned candidates + weekly changes — 12 Dec 2026
Body:    3 candidates need assignment. 1 data issue has no manager. 5 changes this week.
Attach:  assignments_needed.xlsx
         changes_this_week_12-12-2026.xlsx
```

---

## SMTP Config

Resolved: env vars for now. Full config mechanism to be decided later.

See `.env.example` at repo root for required vars.
