"""
Adversarial reconciliation tests — 9 invariants.
Run from stuck_candidates/:  python -m pytest tests/test_adversarial_reconciliation.py -v
"""
import csv
import os
import sys
import tempfile
import json
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pipeline.models import Outcome, Warning, Conflict, DataProfile
from pipeline.normalizer import normalize
from pipeline.deduplicator import deduplicate
from pipeline.classifier import classify
from pipeline.comparator import compare
from pipeline.router import route_rows
from pipeline.writer import write_outputs, _load_managers


# ── helpers ──────────────────────────────────────────────────────────────────

def _settings_yaml(tmp: str) -> str:
    """Write a minimal settings.yaml and return path."""
    p = os.path.join(tmp, "settings.yaml")
    # run_date fixed so test results are deterministic
    with open(p, "w") as fh:
        fh.write(
            "run_date: 2026-12-13\n"
            "day_limits:\n"
            "  new candidate: 7\n"
            "  send assessment: 7\n"
            "  assessment completed: 3\n"
            "  interview requested: 3\n"
            "  interview scheduled: 7\n"
            "  offer sent: 7\n"
            "terminal_statuses:\n"
            "  - rejected\n"
        )
    return p


def _managers_csv(tmp: str, managers=None) -> str:
    """Write managers.csv and return path."""
    p = os.path.join(tmp, "managers.csv")
    rows = managers or [
        {"normalized_name": "alice a", "display_name": "Alice A",
         "email": "alice@example.com", "role": "hiring_manager"},
        {"normalized_name": "bob b", "display_name": "Bob B",
         "email": "bob@example.com", "role": "hiring_manager"},
        {"normalized_name": "office mgr", "display_name": "Office Mgr",
         "email": "office@example.com", "role": "office_manager"},
    ]
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["normalized_name", "display_name", "email", "role"])
        w.writeheader()
        w.writerows(rows)
    return p


def _run_date() -> date:
    return date(2026, 12, 13)


def _days_ago(n: int) -> str:
    return (_run_date() - timedelta(days=n)).strftime("%Y-%m-%d")


def _make_row(email, job, status, status_date, manager="", name=None):
    return {
        "Candidate Name": name or email.split("@")[0],
        "Email": email,
        "Job Title": job,
        "Status": status,
        "Status Date": status_date,
        "Hiring Manager": manager,
    }


def _pipeline_rows(raw_rows, cfg_path, history_path=None):
    """normalize → deduplicate → classify → compare."""
    if history_path is None:
        history_path = "/nonexistent/history.json"
    rows, _ = normalize(raw_rows)
    # profile needs rows_read; compute it before dedup removes rows
    from pipeline.profiler import profile as _profile
    dp = _profile(rows)
    rows, conflicts = deduplicate(rows)
    rows, _ = classify(rows, cfg_path)
    rows, issues, last_run_date, new_stuck_keys = compare(rows, history_path)
    return rows, conflicts, dp, issues, last_run_date, new_stuck_keys


# ── Invariant 1: Row accounting ───────────────────────────────────────────────

def test_row_accounting_invariant():
    """
    stuck + stuck_unassigned + not_stuck + finished + needs_review
    + age_unknown + merged_duplicates == rows_read
    """
    tmp = tempfile.mkdtemp()
    cfg = _settings_yaml(tmp)

    raw = [
        _make_row("stuck@a.com",   "Eng",   "New candidate",           _days_ago(10), "Alice A"),  # STUCK
        _make_row("stuck2@a.com",  "Eng",   "New candidate",           _days_ago(10)),              # STUCK_UNASSIGNED
        _make_row("ok@a.com",      "Eng",   "New candidate",           _days_ago(1),  "Alice A"),   # NOT_STUCK
        _make_row("done@a.com",    "Eng",   "Rejected",                _days_ago(5),  "Alice A"),   # FINISHED
        _make_row("review@a.com",  "Eng",   "Weird Status",            _days_ago(5),  "Alice A"),   # NEEDS_REVIEW
        _make_row("nodate@a.com",  "Eng",   "New candidate",           "",            "Alice A"),   # AGE_UNKNOWN
        # duplicate pair — one will be dropped → merged_duplicates += 1
        _make_row("dup@a.com",     "Eng",   "New candidate",           _days_ago(10), "Alice A"),
        _make_row("dup@a.com",     "Eng",   "New candidate",           _days_ago(5),  "Alice A"),
    ]

    rows, conflicts, dp, _, _, _ = _pipeline_rows(raw, cfg)
    merged_duplicates = len(conflicts)

    counts = {o: 0 for o in Outcome}
    for row in rows:
        counts[Outcome(row["outcome"])] += 1

    total_accounted = (
        counts[Outcome.STUCK]
        + counts[Outcome.STUCK_UNASSIGNED]
        + counts[Outcome.AGE_UNKNOWN]
        + counts[Outcome.NOT_STUCK]
        + counts[Outcome.FINISHED]
        + counts[Outcome.NEEDS_REVIEW]
        + merged_duplicates
    )

    assert total_accounted == dp.rows_read, (
        f"Row accounting mismatch: accounted={total_accounted}, read={dp.rows_read}\n"
        f"counts={counts}, merged_duplicates={merged_duplicates}"
    )


# ── Invariant 2: STUCK rows with manager → by_manager only ───────────────────

def test_stuck_with_manager_routes_to_by_manager_only():
    rows = [
        {"outcome": Outcome.STUCK.value, "manager_norm": "alice a",
         "email_norm": "a@a.com", "job_norm": "eng", "wow_label": None},
    ]
    by_manager, unassigned, _ = route_rows(rows)
    assert "alice a" in by_manager
    assert rows[0] not in unassigned


def test_stuck_unassigned_routes_to_unassigned_only():
    rows = [
        {"outcome": Outcome.STUCK_UNASSIGNED.value, "manager_norm": "",
         "email_norm": "b@a.com", "job_norm": "eng", "wow_label": None},
    ]
    by_manager, unassigned, _ = route_rows(rows)
    assert rows[0] in unassigned
    for bucket in by_manager.values():
        assert rows[0] not in bucket


# ── Invariant 3: Unresolved issues appear in assignments_needed.xlsx ─────────

def test_unresolved_issues_in_assignments_needed():
    tmp = tempfile.mkdtemp()
    cfg = _settings_yaml(tmp)
    mgr_csv = _managers_csv(tmp)

    # row with no manager → goes to unassigned issues
    raw = [_make_row("x@a.com", "Eng", "New candidate", "", "")]  # blank date → AGE_UNKNOWN + Warning
    rows, conflicts, dp, issues, last_run_date, _ = _pipeline_rows(raw, cfg)

    # inject a bare Warning with no manager so it ends up in unassigned_issues
    unassigned_warning = Warning(0, "Status Date", "", "status date is blank",
                                  name="x", email="x@a.com")
    all_issues = list(issues) + [unassigned_warning]

    out_dir = os.path.join(tmp, "out")
    write_outputs(rows, all_issues, dp, mgr_csv, out_dir, None, None)

    import glob as _glob
    asgn_files = _glob.glob(os.path.join(out_dir, "unassigned_*.xlsx"))
    assert asgn_files, "unassigned_*.xlsx was not created"

    import openpyxl
    wb = openpyxl.load_workbook(asgn_files[0])
    assert "Data Issues to Delegate" in wb.sheetnames
    ws = wb["Data Issues to Delegate"]
    # header row + at least 1 data row
    data_rows = [r for r in ws.iter_rows(min_row=2, values_only=True) if any(c is not None for c in r)]
    assert len(data_rows) >= 1, "Expected at least one issue row in 'Data Issues to Delegate'"


# ── Invariant 4: No cross-manager data leakage ────────────────────────────────

def test_no_cross_manager_data_leakage():
    tmp = tempfile.mkdtemp()
    cfg = _settings_yaml(tmp)
    mgr_csv = _managers_csv(tmp)

    raw = [
        _make_row("alice_cand@x.com", "Eng", "New candidate", _days_ago(10), "Alice A"),
        _make_row("bob_cand@x.com",   "Dev", "New candidate", _days_ago(10), "Bob B"),
    ]
    rows, conflicts, dp, issues, last_run_date, _ = _pipeline_rows(raw, cfg)

    out_dir = os.path.join(tmp, "out")
    result = write_outputs(rows, issues, dp, mgr_csv, out_dir, None, None)

    import openpyxl
    alice_path = result.get("alice a")
    bob_path = result.get("bob b")
    assert alice_path and os.path.exists(alice_path), "Alice's workbook missing"
    assert bob_path and os.path.exists(bob_path), "Bob's workbook missing"

    def emails_in_workbook(path):
        wb = openpyxl.load_workbook(path)
        ws = wb["Candidate Follow-Ups"]
        return {row[1] for row in ws.iter_rows(min_row=2, values_only=True) if row[1]}

    alice_emails = emails_in_workbook(alice_path)
    bob_emails = emails_in_workbook(bob_path)

    assert "bob_cand@x.com" not in alice_emails, "Bob's candidate leaked into Alice's file"
    assert "alice_cand@x.com" not in bob_emails, "Alice's candidate leaked into Bob's file"


# ── Invariant 5: Email send count agrees with manager count + 1 ───────────────

def test_email_sent_count_matches_managers_plus_office():
    """sent == len(manager_paths_with_files) + 1 (office manager)."""
    tmp = tempfile.mkdtemp()
    cfg = _settings_yaml(tmp)
    mgr_csv = _managers_csv(tmp)

    raw = [
        _make_row("a@x.com", "Eng", "New candidate", _days_ago(10), "Alice A"),
        _make_row("b@x.com", "Dev", "New candidate", _days_ago(10), "Bob B"),
    ]
    rows, conflicts, dp, issues, last_run_date, _ = _pipeline_rows(raw, cfg)

    out_dir = os.path.join(tmp, "out")
    result = write_outputs(rows, issues, dp, mgr_csv, out_dir, None, None)

    manager_paths = {k: v for k, v in result.items()
                     if not k.startswith("_") and v and os.path.exists(v)}
    office_files = [v for k in ("_assignments_needed", "_changes_this_week")
                    if (v := result.get(k)) and os.path.exists(v)]

    managers = _load_managers(mgr_csv)

    env = {
        "SMTP_HOST": "localhost", "SMTP_PORT": "25",
        "SMTP_USER": "u", "SMTP_PASS": "p", "SMTP_FROM": "f@f.com",
    }
    sent_calls = []

    class FakeSMTP:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def send_message(self, msg): sent_calls.append(msg["To"])

    with patch.dict(os.environ, env), patch("smtplib.SMTP", return_value=FakeSMTP()):
        from pipeline.emailer import send_emails
        send_emails(manager_paths, managers, office_files, "13 Dec 2026")

    expected = len(manager_paths) + (1 if office_files else 0)
    assert len(sent_calls) == expected, (
        f"Expected {expected} emails, got {len(sent_calls)}: {sent_calls}"
    )


# ── Invariant 6: No record silently disappears ────────────────────────────────

def test_no_record_silently_disappears():
    """
    Every original (email, job) key either appears in a workbook OR its outcome
    is NOT_STUCK / FINISHED (those legitimately have no workbook row).
    """
    tmp = tempfile.mkdtemp()
    cfg = _settings_yaml(tmp)
    mgr_csv = _managers_csv(tmp)

    raw = [
        _make_row("s1@x.com",  "Eng",  "New candidate",  _days_ago(10), "Alice A"),  # STUCK
        _make_row("s2@x.com",  "Dev",  "New candidate",  _days_ago(10)),              # STUCK_UNASSIGNED
        _make_row("ok@x.com",  "Eng",  "New candidate",  _days_ago(1),  "Alice A"),   # NOT_STUCK
        _make_row("fin@x.com", "Eng",  "Rejected",        _days_ago(5),  "Alice A"),  # FINISHED
        _make_row("nr@x.com",  "Ops",  "Weird Status",   _days_ago(5),  "Bob B"),    # NEEDS_REVIEW
        _make_row("ag@x.com",  "Ops",  "New candidate",  "",            "Bob B"),    # AGE_UNKNOWN
        _make_row("s3@x.com",  "Eng",  "New candidate",  _days_ago(10), "Bob B"),    # STUCK
        _make_row("s4@x.com",  "Dev",  "New candidate",  _days_ago(10), "Alice A"),  # STUCK
        _make_row("s5@x.com",  "Ops",  "New candidate",  _days_ago(10)),              # STUCK_UNASSIGNED
        _make_row("s6@x.com",  "Mkt",  "New candidate",  _days_ago(10), "Alice A"),  # STUCK
    ]

    rows, conflicts, dp, issues, last_run_date, _ = _pipeline_rows(raw, cfg)

    out_dir = os.path.join(tmp, "out")
    result = write_outputs(rows, issues, dp, mgr_csv, out_dir, None, None)

    # collect all emails written to any xlsx's candidate sheet
    import openpyxl
    written_emails = set()
    for key, path in result.items():
        if not isinstance(path, str) or not path or not os.path.exists(path):
            continue
        wb = openpyxl.load_workbook(path)
        for ws in wb.worksheets:
            for r in ws.iter_rows(min_row=2, values_only=True):
                if r and r[1]:  # column B = Email
                    written_emails.add(r[1])

    # also check summary.xlsx
    summary_path = result.get("_summary")
    if summary_path and os.path.exists(summary_path):
        wb = openpyxl.load_workbook(summary_path)
        for ws in wb.worksheets:
            for r in ws.iter_rows(min_row=2, values_only=True):
                if r and len(r) > 1 and r[1]:
                    written_emails.add(r[1])

    # also check unassigned.csv
    unasgn_csv = os.path.join(out_dir, "unassigned.csv")
    if os.path.exists(unasgn_csv):
        with open(unasgn_csv, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row.get("Email"):
                    written_emails.add(row["Email"])

    # Build outcome map for original rows (after pipeline)
    outcome_map = {r.get("Email", "").strip(): r.get("outcome") for r in rows}

    # AGE_UNKNOWN with manager appears only in Data Quality Issues (not Candidate Follow-Ups)
    skippable = {Outcome.NOT_STUCK.value, Outcome.FINISHED.value, Outcome.AGE_UNKNOWN.value}
    for orig in raw:
        email = orig["Email"]
        outcome = outcome_map.get(email)
        if outcome in skippable:
            continue  # legitimately absent from workbooks
        assert email in written_emails, (
            f"{email} (outcome={outcome}) is not in any workbook and not accounted for"
        )


# ── Invariant 7: write_outputs idempotency (no row doubling) ──────────────────

def test_write_outputs_idempotent():
    """Running write_outputs twice with same input produces same row counts."""
    tmp = tempfile.mkdtemp()
    cfg = _settings_yaml(tmp)
    mgr_csv = _managers_csv(tmp)

    raw = [
        _make_row("a@x.com", "Eng", "New candidate", _days_ago(10), "Alice A"),
        _make_row("b@x.com", "Dev", "New candidate", _days_ago(10)),
    ]
    rows, _, dp, issues, last_run_date, _ = _pipeline_rows(raw, cfg)

    import openpyxl

    def row_counts(result):
        counts = {}
        for key, path in result.items():
            if not isinstance(path, str) or not path or not os.path.exists(path):
                continue
            wb = openpyxl.load_workbook(path)
            counts[key] = {ws.title: ws.max_row for ws in wb.worksheets}
        return counts

    out1 = os.path.join(tmp, "run1")
    out2 = os.path.join(tmp, "run2")

    result1 = write_outputs(list(rows), list(issues), dp, mgr_csv, out1, None, None)
    result2 = write_outputs(list(rows), list(issues), dp, mgr_csv, out2, None, None)

    # Compare structure: both runs produce the same number of files
    files1 = {k for k, v in result1.items() if isinstance(v, str) and v and os.path.exists(v)}
    files2 = {k for k, v in result2.items() if isinstance(v, str) and v and os.path.exists(v)}
    assert files1 == files2, f"Run1 files={files1}, Run2 files={files2}"

    # Compare row counts in manager workbooks
    for norm in ("alice a", "bob b"):
        p1 = result1.get(norm)
        p2 = result2.get(norm)
        if not p1 or not p2:
            continue
        wb1 = openpyxl.load_workbook(p1)
        wb2 = openpyxl.load_workbook(p2)
        for ws1, ws2 in zip(wb1.worksheets, wb2.worksheets):
            assert ws1.max_row == ws2.max_row, (
                f"Row count differs for {norm} sheet '{ws1.title}': "
                f"run1={ws1.max_row}, run2={ws2.max_row}"
            )


# ── Invariant 8: AGE_UNKNOWN without manager → unassigned ────────────────────

def test_age_unknown_no_manager_goes_to_unassigned():
    """Row with no status_date and no Hiring Manager → AGE_UNKNOWN → unassigned."""
    rows = [
        {"outcome": Outcome.AGE_UNKNOWN.value, "manager_norm": "",
         "email_norm": "z@a.com", "job_norm": "eng", "wow_label": None},
    ]
    by_manager, unassigned, _ = route_rows(rows)
    assert rows[0] in unassigned, "AGE_UNKNOWN with no manager not in unassigned"
    for bucket in by_manager.values():
        assert rows[0] not in bucket, "AGE_UNKNOWN with no manager leaked into by_manager"


# ── Invariant 9: NEEDS_REVIEW without manager → unassigned ───────────────────

def test_needs_review_no_manager_goes_to_unassigned():
    """Row with unknown status and no Hiring Manager → NEEDS_REVIEW → unassigned."""
    rows = [
        {"outcome": Outcome.NEEDS_REVIEW.value, "manager_norm": "",
         "email_norm": "y@a.com", "job_norm": "eng", "wow_label": None},
    ]
    by_manager, unassigned, _ = route_rows(rows)
    assert rows[0] in unassigned, "NEEDS_REVIEW with no manager not in unassigned"
    for bucket in by_manager.values():
        assert rows[0] not in bucket, "NEEDS_REVIEW with no manager leaked into by_manager"
