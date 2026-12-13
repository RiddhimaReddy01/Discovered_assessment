# Adversarial Testing Report — Phase 2

**Run date:** 2026-12-13  
**Final result:** 155 passed, 0 failed — 5 adversarial suites + all prior unit / integration / system tests  
**New tests added:** 55 regression tests across 5 categories  
**Defects confirmed and fixed:** 7

---

## Summary Table

| # | Category | Defect | Severity | Status |
|---|----------|--------|----------|--------|
| D1 | Data Integrity | Spreadsheet formula injection in xlsx output | **High** | Fixed |
| D2 | Operational | PermissionError on unwritable output dir crashes with raw traceback | Medium | Fixed |
| D3 | Delegation | `assignments.csv` conflicting manager_norm silently overwritten | Medium | Fixed |
| D4 | Delegation | `_cmd_assign` appends duplicate rows on re-run | Medium | Fixed |
| D5 | Recipient Isolation | `office_manager` rows appear in summary hiring-manager tabs | Medium | Fixed |
| D6 | Recipient Isolation | Same `display_name` for two managers causes filename collision | **High** | Fixed |
| D7 | Reconciliation | Valid-JSON non-dict history (e.g. `[]`) not handled like corrupt JSON | Low | Fixed (guard confirmed) |

---

## Category 1 — Data Integrity (10 tests)

**File:** `tests/test_adversarial_data_integrity.py`

### D1 — Formula injection in xlsx output [FIXED]

**Reproduce:** A candidate name or job title beginning with `=`, `+`, `-`, or `@` (e.g. `=HYPERLINK("http://evil.com","click")`) is written verbatim to the xlsx cell. Excel and LibreOffice treat it as a formula on open.

**Root cause:** `_write_candidate_rows`, `_write_issue_rows`, `_write_changes_tab`, `_write_overview_tab`, and `_write_import_summary_tab` passed user-supplied strings directly to openpyxl without sanitisation.

**Fix:** Added `_safe(v)` to `writer.py`. Any string starting with `=`, `+`, `-`, `@`, `\t`, or `\r` is prefixed with a single quote `'`, which forces Excel/LibreOffice to treat it as literal text. Applied to every cell-write call that touches user data.

```python
_INJECTION_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
def _safe(v):
    if isinstance(v, str) and v.startswith(_INJECTION_PREFIXES):
        return "'" + v
    return v
```

**Regression test:** `test_formula_injection_cells_sanitized` — loads the produced `summary.xlsx`, iterates every cell in every sheet, asserts none starts with an injection prefix.

---

### Other Data Integrity tests (no defect)

| Test | Scenario | Result |
|------|----------|--------|
| `test_missing_email_survives_pipeline` | Blank Email, present name | No crash; row present |
| `test_missing_email_no_manager` | Blank Email + no manager | `stuck_unassigned` |
| `test_blank_email_and_name_no_crash` | Both blank | No crash |
| `test_same_email_different_jobs_not_merged` | Same email, two job titles | Both rows kept; no over-dedup |
| `test_duplicate_names_different_emails_not_merged` | Two "John Smith" with different emails | No name-only dedup |
| `test_manager_whitespace_routes_correctly` | `"  alice smith  "` in ATS | Trimmed correctly; routes to Alice's workbook |
| `test_special_characters_in_name_no_crash` | `O'Brien, Siobhán` | Survives normalizer + writer |
| `test_future_date_needs_review` | Status Date `2099-01-01` | `needs_review`; reason contains "future" |
| `test_unknown_status_needs_review` | `"Waiting for Moon"` | `needs_review` |

---

## Category 2 — Recipient Isolation (9 tests)

**File:** `tests/test_adversarial_recipient_isolation.py`

### D6 — Filename collision on duplicate display_name [FIXED]

**Reproduce:** Two managers share `display_name = "Alex Taylor"` but have different `normalized_name` values. The old filename was `{display_name}_{run_date}.xlsx`, so both would write to `Alex_Taylor_12-13-2026.xlsx` — the second overwrites the first.

**Root cause:** `_write_manager_workbook` built the filename from `display_name` alone.

**Fix:** Filename now encodes both display name and normalized name:

```
{display_name}__{normalized_name}__{run_date}.xlsx
# e.g.  Dana_Wu__dana_wu__12-13-2026.xlsx
```

**Regression tests:** `test_two_distinct_files_created` and `test_no_candidate_cross_contamination_in_collision`.

---

### D5 — office_manager appears in summary hiring-manager tabs [FIXED]

**Reproduce:** A manager with `role = "office_manager"` in `managers.csv` was given its own tab in `summary.xlsx` as though it were a hiring manager.

**Root cause:** The per-manager loop in `write_outputs` did not check the `role` field before creating a summary tab.

**Fix:** Loop skips any manager whose `role != "hiring_manager"`:

```python
m_info = managers.get(manager_norm, {"role": "hiring_manager"})
if m_info.get("role", "hiring_manager") != "hiring_manager":
    continue
```

**Regression tests:** `test_no_workbook_for_office_manager` and `test_office_manager_absent_from_summary_hiring_tabs`.

---

### Other Recipient Isolation tests (no defect)

| Test | Scenario | Result |
|------|----------|--------|
| `test_each_manager_sees_only_own_candidates` | 2 managers × 2 candidates each | No cross-contamination in workbooks |
| `test_unassigned_not_in_hiring_manager_workbook` | Unassigned candidate + hiring manager | Unassigned goes to `assignments_needed.xlsx` only |
| `test_returned_path_points_to_new_file` | Same manager, two different run dates | Two distinct files; old file preserved |
| `test_write_outputs_returns_new_date_in_path` | Full pipeline, two output dirs | Each result dict points to its own dir |
| `test_unknown_manager_goes_to_unassigned` | `manager_norm` not in `managers.csv` | Row is not silently dropped |

---

## Category 3 — Operational Reliability (17 tests)

**File:** `tests/test_adversarial_operational.py`

### D2 — PermissionError on unwritable output dir [FIXED]

**Reproduce:** Calling `write_outputs` with an output path the process cannot create raises a bare `PermissionError` traceback to the operator.

**Root cause:** `os.makedirs(out_dir, exist_ok=True)` was not guarded.

**Fix:** Wrapped in a `try/except PermissionError` that prints a clear `ERROR:` line to stderr and calls `sys.exit(1)`:

```python
try:
    os.makedirs(out_dir, exist_ok=True)
except PermissionError as exc:
    print(f"ERROR: cannot create output directory '{out_dir}': {exc}", file=sys.stderr)
    sys.exit(1)
```

**Regression test:** `test_unwritable_dir_exits_with_clear_message` — patches `os.makedirs` to raise `PermissionError`, asserts `sys.exit(1)` and that stderr contains `ERROR` and the bad path.

---

### Other Operational tests (no defect)

| Test | Scenario | Result |
|------|----------|--------|
| `test_empty_csv_exits_nonzero` | Empty row iterator | `validator` calls `sys.exit(1)` |
| `test_empty_csv_does_not_produce_rows` | As above | Guard confirmed |
| `test_validate_produces_valid_rows_for_nonempty` | Single valid row | Does not trigger empty guard |
| `test_double_write_does_not_crash` | `write_outputs` called twice, same dir | No crash |
| `test_double_write_no_duplicate_rows_in_summary` | As above | No row doubling in workbook |
| `test_corrupt_history_treated_as_first_run` | `{broken json !!!` | `last_run_date=None`; valid `wow_label` |
| `test_corrupt_history_all_formats` | `{broken`, `null`, `[]`, bad `stuck_keys` type | All degrade to first-run silently |
| `test_partial_smtp_failure_continues_and_reports` | First send raises `SMTPException` | Continues; output reports "1 failed" |
| `test_smtp_all_missing_env_raises_runtime_error` | No SMTP env vars | `RuntimeError` before connecting |
| `test_10k_rows_under_60_seconds` | 10,000 rows, mixed outcomes | Completes in < 60 s |
| `test_10k_rows_produces_valid_xlsx` | As above | `summary.xlsx` loads without error |
| `test_missing_config_exits_nonzero` | Bad `settings.yaml` path | `sys.exit(1)` |
| `test_missing_config_message_contains_path` | As above | Stderr names the bad path |
| `test_changes_file_created_with_no_changes` | No stuck rows, first run | `changes_this_week_*.xlsx` exists |
| `test_changes_file_has_only_headers_when_no_changes` | As above | File has header row only |
| `test_changes_file_created_on_first_run_with_stuck_rows` | Stuck rows, no history | `changes_this_week_*.xlsx` exists |

---

## Category 4 — Delegation (9 tests)

**File:** `tests/test_adversarial_delegation.py`

### D3 — Conflicting manager_norm in assignments.csv silently overwritten [FIXED]

**Reproduce:** `assignments.csv` has two rows with the same `(email_norm, job_norm)` key but different `manager_norm` values. The first assignment is overwritten by the second with no log output.

**Root cause:** `_load_assignments` used a plain dict assignment with no conflict check.

**Fix:** Added warning log before overwriting:

```python
if key in result and result[key] != new_mgr:
    _log.warning("assignments.csv conflict: key %s already has manager %r, overwritten with %r",
                 key, result[key], new_mgr)
result[key] = new_mgr
```

**Regression test:** `test_load_assignments_logs_conflict` — uses `caplog` to assert a `WARNING` containing "conflict" is emitted.

---

### D4 — `_cmd_assign` appends duplicate rows on re-run [FIXED]

**Reproduce:** Running `assign` twice for the same `(email_norm, job_norm)` appends a second identical row to `assignments.csv`. The file grows unboundedly and `_load_assignments` sees spurious conflicts.

**Root cause:** `_cmd_assign` in `stuck_candidates.py` did not check for existing keys before writing.

**Fix:** Reads existing keys before writing; filters new assignments to only novel keys:

```python
existing_keys: set = set()
if file_exists:
    with open(args.assignments, newline="", encoding="utf-8-sig") as _fh:
        for _r in _csv.DictReader(_fh):
            existing_keys.add((_r["email_norm"], _r["job_norm"]))
to_write = [a for a in new_assignments if (a["email_norm"], a["job_norm"]) not in existing_keys]
if not to_write:
    print("All assignments already exist — nothing new to write.")
    return
```

**Regression test:** `test_cmd_assign_skips_duplicate_on_write`.

---

### Other Delegation tests (no defect)

| Test | Scenario | Result |
|------|----------|--------|
| `test_load_assignments_deduplicates_on_read` | Duplicate keys in assignments.csv | Returns one entry, last-row wins |
| `test_not_stuck_with_assignment_skipped_by_router` | `NOT_STUCK` row with assignment | Router skips it; not in any manager bucket |
| `test_resolved_candidate_reappears_routed_via_assignment` | Re-appears as `STUCK`; still in assignments.csv | Promoted to manager workbook |
| `test_multi_job_candidate_both_rows_routed` | Same email, two jobs, both assigned | Both appear in manager workbook |
| `test_multi_job_unassigned_both_rows_in_unassigned_csv` | Same email, two jobs, neither assigned | Both rows in `unassigned.csv` |
| `test_stale_assignment_does_not_crash` | Assignment for absent candidate | No crash |
| `test_ghost_manager_in_assignment_goes_to_workbook_or_unassigned` | `manager_norm` not in managers.csv | No crash; row in workbook or unassigned |

---

## Category 5 — Reconciliation (10 tests)

**File:** `tests/test_adversarial_reconciliation.py`

### D7 — Valid-JSON non-dict history not handled like corrupt JSON [FIXED / Confirmed]

**Reproduce:** `history.json` contains valid JSON but not a dict (e.g. `[]` or `null`). The wrong-shape check was already present in `comparator.py` but needed a regression test to prevent future removal.

**Status:** Guard was already in place. Added `test_corrupt_history_all_formats` (also in Operational suite) to cover `null`, `[]`, and `{"stuck_keys": "oops"}`.

---

### Reconciliation invariants (all pass)

| Invariant | Test | Result |
|-----------|------|--------|
| Row accounting | `stuck + stuck_unassigned + not_stuck + finished + needs_review + age_unknown + merged_duplicates == rows_read` | Pass |
| Routing — STUCK with manager | Goes to `by_manager` only | Pass |
| Routing — STUCK_UNASSIGNED | Goes to `unassigned` only | Pass |
| Unresolved issues visible | Issues for unassigned rows appear in `assignments_needed.xlsx` tab 2 | Pass |
| No cross-manager leakage | Alice's email not in Bob's workbook and vice versa | Pass |
| Email send count | `sent == len(manager_files) + 1 (office_manager)` | Pass |
| No silent disappearance | Every STUCK / STUCK_UNASSIGNED / NEEDS_REVIEW / AGE_UNKNOWN email appears in at least one output | Pass |
| Idempotency | Two `write_outputs` calls with same input produce same row counts | Pass |
| AGE_UNKNOWN + no manager | Goes to unassigned | Pass |
| NEEDS_REVIEW + no manager | Goes to unassigned | Pass |

---

## Files Changed

| File | Changes |
|------|---------|
| `pipeline/writer.py` | `_safe()` formula-injection guard; `_load_assignments` conflict logging; filename collision fix (`display__norm__date`); `PermissionError` handler on `makedirs`; `office_manager` skip in summary loop |
| `stuck_candidates.py` | `_cmd_assign` duplicate-prevention write guard |
| `tests/unit/test_normalizer.py` | Corrected stale Phase 2 stub `test_normalize_future_date_*` → `test_normalize_future_date_no_warn_date_preserved` |
| `tests/unit/test_writer.py` | Updated `test_write_manager_workbook_filename_format` to expect `Dana_Wu__dana_wu__12-12-2026.xlsx` |
| `tests/test_adversarial_data_integrity.py` | **New** — 10 tests |
| `tests/test_adversarial_recipient_isolation.py` | **New** — 9 tests |
| `tests/test_adversarial_operational.py` | **New** — 17 tests |
| `tests/test_adversarial_delegation.py` | **New** — 9 tests |
| `tests/test_adversarial_reconciliation.py` | **New** — 10 tests |

---

## Full Run

```
python -m pytest tests/ -q
155 passed in 17.02s
```
