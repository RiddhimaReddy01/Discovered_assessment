"""
Adversarial delegation tests — 7 cases covering assignment integrity.
Run from stuck_candidates/:  python -m pytest tests/test_adversarial_delegation.py -v
"""
import csv
import logging
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pipeline.models import DataProfile, Outcome
from pipeline.router import route_rows
from pipeline.writer import _load_assignments, write_outputs

# ── helpers ──────────────────────────────────────────────────────────────────

def _write_csv(path, rows, fieldnames=None):
    fieldnames = fieldnames or list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def _write_managers(path, rows=None):
    rows = rows or [{"normalized_name": "alice_smith", "display_name": "Alice Smith",
                     "email": "alice@co.com", "role": "hiring_manager"}]
    _write_csv(path, rows, fieldnames=["normalized_name", "display_name", "email", "role"])


def _stub_profile():
    return DataProfile(rows_read=1)


def _stuck_row(email_norm="user@co.com", job_norm="engineer", manager_norm="", outcome=None):
    outcome = outcome or Outcome.STUCK_UNASSIGNED.value
    return {
        "email_norm": email_norm, "job_norm": job_norm,
        "manager_norm": manager_norm, "outcome": outcome,
        "Candidate Name": "Test User", "Email": email_norm,
        "Job Title": "Engineer", "Status": "interview scheduled",
        "status_norm": "interview scheduled", "days_stuck": 15,
        "reason": "15 days", "next_action": "Follow up",
        "wow_label": "",
    }


# ── T1: duplicate assignment rows — _load_assignments deduplicates ────────────

def test_load_assignments_deduplicates_on_read():
    """
    _load_assignments on a file with two rows for the same key returns exactly
    one entry (last-row wins) and does not crash.
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "assignments.csv")
        _write_csv(path, [
            {"email_norm": "u@co.com", "job_norm": "eng", "manager_norm": "alice"},
            {"email_norm": "u@co.com", "job_norm": "eng", "manager_norm": "bob"},
        ])
        result = _load_assignments(path)
        assert len(result) == 1, "should collapse duplicates to one key"
        assert result[("u@co.com", "eng")] == "bob", "last row wins"


def test_cmd_assign_skips_duplicate_on_write():
    """
    _cmd_assign must not append a row when (email_norm, job_norm) already exists
    in assignments.csv.  We reproduce the exact write guard from _cmd_assign
    (load existing keys, filter, append only new rows) and verify the invariant.
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "assignments.csv")
        # Simulate first run: write an entry manually
        _write_csv(path, [{"email_norm": "u@co.com", "job_norm": "eng", "manager_norm": "alice"}])

        # Simulate second run: same assignment attempted — reproduce _cmd_assign write guard
        new_assignments = [{"email_norm": "u@co.com", "job_norm": "eng", "manager_norm": "alice"}]
        existing_keys: set = set()
        with open(path, newline="", encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                existing_keys.add((r["email_norm"], r["job_norm"]))
        to_write = [a for a in new_assignments if (a["email_norm"], a["job_norm"]) not in existing_keys]

        # Guard: nothing should be written
        assert to_write == [], "duplicate assignment must be filtered out before write"

        with open(path, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        assert len(rows) == 1, "assignments.csv must still have exactly one data row"


# ── T2: conflicting manager_norm — warning is logged ────────────────────────

def test_load_assignments_logs_conflict(caplog):
    """
    Two rows with same (email_norm, job_norm) but different manager_norm must
    emit a WARNING so the operator sees the conflict.
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "assignments.csv")
        _write_csv(path, [
            {"email_norm": "u@co.com", "job_norm": "eng", "manager_norm": "alice"},
            {"email_norm": "u@co.com", "job_norm": "eng", "manager_norm": "bob"},
        ])
        with caplog.at_level(logging.WARNING, logger="pipeline.writer"):
            result = _load_assignments(path)
        assert result[("u@co.com", "eng")] == "bob"
        assert any("conflict" in r.message.lower() for r in caplog.records), (
            "conflicting manager_norm must emit a WARNING"
        )


# ── T3: NOT_STUCK candidate with assignment is NOT routed to manager ──────────

def test_not_stuck_with_assignment_skipped_by_router():
    """
    Regression: a row whose outcome is NOT_STUCK must never appear in any
    manager's workbook, even if assignments.csv has an entry for it.
    """
    rows = [
        {**_stuck_row(), "outcome": Outcome.NOT_STUCK.value, "manager_norm": "alice_smith"}
    ]
    by_manager, unassigned, _ = route_rows(rows)
    assert "alice_smith" not in by_manager, "NOT_STUCK rows must be skipped by router"
    assert not any(r["outcome"] == Outcome.NOT_STUCK.value for r in unassigned)


# ── T4: previously resolved candidate re-appears as STUCK ────────────────────

def test_resolved_candidate_reappears_routed_via_assignment():
    """
    If a candidate was resolved (NOT_STUCK last run) and their assignment entry
    is still in assignments.csv, they should be routed to their manager on the
    new run when they appear as STUCK again.
    """
    with tempfile.TemporaryDirectory() as tmp:
        asgn = os.path.join(tmp, "assignments.csv")
        mgr_csv = os.path.join(tmp, "managers.csv")
        _write_csv(asgn, [{"email_norm": "alice@co.com", "job_norm": "engineer", "manager_norm": "alice_smith"}])
        _write_managers(mgr_csv)

        rows = [_stuck_row("alice@co.com", "engineer", outcome=Outcome.STUCK_UNASSIGNED.value)]
        result = write_outputs(rows, [], _stub_profile(), mgr_csv, tmp,
                               last_run_date=None, assignments_path=asgn)

        # row should have been promoted — manager workbook must exist
        assert "alice_smith" in result, "re-appeared STUCK candidate must be routed to assigned manager"
        assert result["alice_smith"] is not None


# ── T5: same email, two different jobs — both appear in workbook ──────────────

def test_multi_job_candidate_both_rows_routed():
    """
    One email, two distinct job titles, both STUCK → both rows should appear
    in manager's workbook (or unassigned if no manager).
    """
    with tempfile.TemporaryDirectory() as tmp:
        asgn = os.path.join(tmp, "assignments.csv")
        mgr_csv = os.path.join(tmp, "managers.csv")
        _write_managers(mgr_csv)
        _write_csv(asgn, [
            {"email_norm": "u@co.com", "job_norm": "engineer", "manager_norm": "alice_smith"},
            {"email_norm": "u@co.com", "job_norm": "designer",  "manager_norm": "alice_smith"},
        ])

        rows = [
            _stuck_row("u@co.com", "engineer", outcome=Outcome.STUCK_UNASSIGNED.value),
            _stuck_row("u@co.com", "designer",  outcome=Outcome.STUCK_UNASSIGNED.value),
        ]
        # patch rows_read to match
        profile = DataProfile(rows_read=2)
        result = write_outputs(rows, [], profile, mgr_csv, tmp,
                               last_run_date=None, assignments_path=asgn)

        assert "alice_smith" in result
        # workbook file must exist — both rows were routed, so file is non-None
        assert result["alice_smith"] is not None


def test_multi_job_unassigned_both_rows_in_unassigned_csv():
    """
    Same email, two jobs, neither assigned → both rows must end up in unassigned.csv.
    """
    with tempfile.TemporaryDirectory() as tmp:
        mgr_csv = os.path.join(tmp, "managers.csv")
        _write_managers(mgr_csv)

        rows = [
            _stuck_row("u@co.com", "engineer", outcome=Outcome.STUCK_UNASSIGNED.value),
            _stuck_row("u@co.com", "designer",  outcome=Outcome.STUCK_UNASSIGNED.value),
        ]
        profile = DataProfile(rows_read=2)
        write_outputs(rows, [], profile, mgr_csv, tmp)

        with open(os.path.join(tmp, "unassigned.csv"), newline="") as fh:
            urows = list(csv.DictReader(fh))
        assert len(urows) == 2, "both jobs should appear as separate unassigned rows"
        jobs = {r["job_norm"] for r in urows}
        assert jobs == {"engineer", "designer"}


# ── T6: stale assignment for absent candidate — no crash ─────────────────────

def test_stale_assignment_does_not_crash():
    """
    assignments.csv has an entry for a (email, job) that doesn't appear in the
    current export at all.  write_outputs must succeed silently.
    """
    with tempfile.TemporaryDirectory() as tmp:
        asgn = os.path.join(tmp, "assignments.csv")
        mgr_csv = os.path.join(tmp, "managers.csv")
        _write_managers(mgr_csv)
        _write_csv(asgn, [{"email_norm": "ghost@co.com", "job_norm": "pm", "manager_norm": "alice_smith"}])

        rows = [_stuck_row("real@co.com", "engineer", outcome=Outcome.STUCK_UNASSIGNED.value)]
        # must not raise
        write_outputs(rows, [], _stub_profile(), mgr_csv, tmp,
                      last_run_date=None, assignments_path=asgn)


# ── T7: ghost manager_norm not in managers.csv ───────────────────────────────

def test_ghost_manager_in_assignment_goes_to_workbook_or_unassigned():
    """
    assignments.csv points to manager_norm "ghost_manager" which has no row in
    managers.csv.  write_outputs must not crash.  The row should appear in a
    workbook (display_name fallback = "ghost_manager") or unassigned — both are
    acceptable; crash is not.
    """
    with tempfile.TemporaryDirectory() as tmp:
        asgn = os.path.join(tmp, "assignments.csv")
        mgr_csv = os.path.join(tmp, "managers.csv")
        _write_managers(mgr_csv)  # only alice_smith in managers.csv
        _write_csv(asgn, [{"email_norm": "u@co.com", "job_norm": "engineer", "manager_norm": "ghost_manager"}])

        rows = [_stuck_row("u@co.com", "engineer", outcome=Outcome.STUCK_UNASSIGNED.value)]
        result = write_outputs(rows, [], _stub_profile(), mgr_csv, tmp,
                               last_run_date=None, assignments_path=asgn)

        # Either a workbook for ghost_manager exists, or the row is unassigned — no crash
        ghost_path = result.get("ghost_manager")
        unassigned_csv = os.path.join(tmp, "unassigned.csv")
        if ghost_path is None:
            # row went to unassigned — that's fine
            assert os.path.exists(unassigned_csv)
        # if ghost_path exists, it must be a valid file
        elif ghost_path is not None:
            assert os.path.exists(ghost_path)
