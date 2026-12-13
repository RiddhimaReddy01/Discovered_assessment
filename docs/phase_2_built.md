# Phase 2 — What to Build

Source: `docs/revised_design_plan.md` + `docs/HLD.md`
Pipeline baseline (Phase 1): reader → validator → profiler → normalizer → deduplicator → classifier → comparator → writer → history

---

## Phase 1 baseline — what already works

| Component | Status |
|---|---|
| Full pipeline (read → classify → compare) | Done |
| `summary.xlsx` master workbook | Done |
| Row accounting invariant | Done |
| `assign` sub-command (grouped by job, writes assignments.csv) | Done |
| `_load_assignments` + manager_norm patching in writer | Done |
| `output/unassigned.csv` for assign sub-command | Done |

---

## What needs to be built

Three changes to existing files, one new module.

---

### Change 1 — `config/managers.csv` schema

Add a `role` column.

```
normalized_name,display_name,email,role
dana wu,Dana Wu,dana.wu@example.com,hiring_manager
mike torres,Mike Torres,mike.torres@example.com,hiring_manager
jan smith,Jan Smith,jan.smith@example.com,office_manager
```

- `_load_managers` in `writer.py` must read and return `role`
- Tool needs exactly one `office_manager` row to send Email B; warn and skip email if absent
- Existing two-column files will break — handle missing `role` column gracefully (default to `hiring_manager`, warn)

---

### Change 2 — `writer.py` — split output generation

This is the biggest change. `write_outputs` currently produces one `summary.xlsx`. It needs to produce five output types.

#### What changes inside `write_outputs`

**Keep:** summary.xlsx written exactly as today — master record, untouched.

**Add:** per-manager workbooks loop

```
for each manager_norm in by_manager:
    if role == 'hiring_manager':
        write {First}_{Last}_MM-DD-YYYY.xlsx
            Tab 1 — Candidate Follow-Ups   (Path A rows for this manager)
            Tab 2 — Data Quality Issues    (issues where manager_norm matches; always write headers)
```

**Add:** `assignments_needed.xlsx`

```
Tab 1 — Assignment Required       (Path B rows — STUCK_UNASSIGNED + unmanaged AGE_UNKNOWN/NEEDS_REVIEW)
Tab 2 — Data Issues to Delegate   (issues where manager_norm is blank; always write headers)
```

**Add:** `changes_this_week_MM-DD-YYYY.xlsx`

```
Single tab — same data as the Changes This Week tab in summary.xlsx
Recipient: office manager only
```

#### Issue routing — the key problem

Currently all issues go to one flat "Data Quality Issues" tab in summary.xlsx. Phase 2 must split them:

```
for each issue (Warning or Conflict):
    look up row by (email_norm, job_norm) → manager_norm
    if manager_norm present → goes into that manager's Tab 2
    if manager_norm blank   → goes into assignments_needed.xlsx Tab 2
```

The `key_lookup` dict already built in `_write_import_summary_tab` provides this — move it up to `write_outputs` scope so both paths can use it.

#### Key points

- **Tab 2 always present** — write headers even with zero issue rows; never skip the tab
- **Filename format** — `Dana_Walters_12-12-2026.xlsx` (MM-DD-YYYY, underscores, no spaces)
- **Manager with only data quality issues (zero stuck)** — still writes Tab 1 with headers, still sends email
- **`summary.xlsx` unchanged** — all existing tabs kept as-is; this is the internal master

#### New helper signatures needed

```python
def _write_manager_workbook(manager_norm, m_rows, m_issues, manager_info, out_dir, run_date) -> str:
    # returns file path written

def _write_assignments_needed(unassigned_rows, unassigned_issues, out_dir) -> str:
    # returns file path written

def _write_changes_this_week_file(rows, issues, last_run_date, out_dir, run_date) -> str:
    # returns file path written
```

Return the file path from each so the emailer knows what to attach.

---

### Change 3 — `stuck_candidates.py` — wire email send

After `write_outputs` returns the file paths, call `send_emails`:

```python
manager_files = write_outputs(...)   # returns {manager_norm: filepath}
send_emails(manager_files, managers, office_files, run_date)
```

`write_outputs` currently returns `None` — change it to return a dict of paths so the emailer has them without re-scanning the output directory.

---

### New module — `pipeline/emailer.py`

One public function: `send_emails`.

```python
def send_emails(
    manager_files: dict,      # {manager_norm: filepath}
    managers: dict,           # from _load_managers
    office_files: list,       # [assignments_needed path, changes_this_week path]
    run_date: str,
) -> None
```

#### Internals

```
1. Load SMTP config from env vars
   SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, SMTP_FROM
   → abort with clear error listing any missing vars before opening any connection

2. For each hiring_manager in managers with a file in manager_files:
   Build Email A
     To:      manager email
     Subject: "Your stuck candidates — {DD Mon YYYY}"
     Body:    "Hi {First}, {N} candidates need follow-up and {M} data issues need correction in ATS."
     Attach:  manager file path
   Send via smtplib (STARTTLS on 587, SSL on 465)
   On failure: log error, continue to next manager

3. Find office_manager row in managers
   If none: warn "no office_manager in managers.csv — skipping office manager email"
   Else build Email B
     To:      office manager email
     Subject: "Unassigned candidates + weekly changes — {DD Mon YYYY}"
     Body:    "{N} candidates need assignment. {M} data issues have no manager. {K} changes this week."
     Attach:  assignments_needed.xlsx + changes_this_week file
   Send; on failure: log error

4. At end: print summary — X emails sent, Y failed (list failed names)
```

#### Key points

- Use `smtplib` + `email.mime` — both stdlib, no new dependency
- One SMTP connection for the whole run, not one per email
- Body counts (`N`, `M`, `K`) are passed in from `write_outputs` return value — do not re-read files
- `shortcut: plain-text body only, no HTML; upgrade to HTML template when branding is needed`

---

## Build order

Dependencies flow left to right — build in this order:

```
1. managers.csv schema update  (unblocks everything else)
        │
        ▼
2. writer.py issue routing + per-manager workbooks + assignments_needed + changes_this_week file
        │
        ▼
3. emailer.py
        │
        ▼
4. stuck_candidates.py — wire write_outputs return value → send_emails
```

Each step is independently testable before the next.

---

## Key invariants to preserve across all changes

| Invariant | Where enforced |
|---|---|
| Row accounting: `rows_read == sum(all outcomes) + merged_duplicates` | `stuck_candidates.py` — do not touch |
| No stage raises for recoverable data problems — annotate and pass on | All pipeline stages |
| `summary.xlsx` is the master — written first, unchanged by email logic | `write_outputs` |
| Tab 2 always present in every hiring manager workbook | `_write_manager_workbook` |
| SMTP failure for one manager does not abort others | `emailer.py` per-manager try/except |
| Missing `assignments.csv` is not an error — skip silently | `_load_assignments` — already correct |

---

## What is NOT in scope for Phase 2

- ATS API integration
- HTML email templates
- Scheduling / cron
- Multi-tenant / auth
- UI
- Retry logic for failed emails (log and move on is enough for now)
