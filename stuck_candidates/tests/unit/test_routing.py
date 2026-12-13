"""
Phase 2 routing tests for write_outputs.

All six tests call write_outputs and inspect files on disk.
They will fail with AttributeError / NotImplementedError until
_write_manager_workbook and _write_assignments_needed are implemented
in pipeline.writer — that is the expected failure mode.
"""
import csv
import glob
import os
import tempfile

from openpyxl import load_workbook

import pipeline.writer as _writer
from pipeline.models import DataProfile, Outcome


# ── shared helpers (mirror test_writer.py) ───────────────────────────────────

def _managers_csv(tmp_dir, rows, with_role=True):
    path = os.path.join(tmp_dir, "managers.csv")
    fieldnames = ["normalized_name", "display_name", "email"] + (["role"] if with_role else [])
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            row = {k: v for k, v in r.items() if k in fieldnames}
            w.writerow(row)
    return path


def _profile(n=1):
    return DataProfile(rows_read=n, date_min="2024-01-01", date_max="2024-03-01")


def _row(outcome, manager_norm="dana wu", email="a@b.com", job="eng"):
    return {
        "Candidate Name": "Ann Smith",
        "Email": email,
        "Job Title": job,
        "Status": "New Candidate",
        "email_norm": email,
        "job_norm": job,
        "status_norm": "new candidate",
        "manager_norm": manager_norm,
        "Hiring Manager": "Dana Wu" if manager_norm else "",
        "outcome": outcome,
        "days_stuck": 14,
        "reason": "Stuck in New Candidate for 14 days",
        "next_action": "Follow up",
        "wow_label": "",
    }


def _dana_managers_csv(tmp_dir):
    return _managers_csv(tmp_dir, [
        {"normalized_name": "dana wu", "display_name": "Dana Wu",
         "email": "d@e.com", "role": "hiring_manager"},
    ])


# ── test 1: AGE_UNKNOWN + manager → manager workbook, NOT assignments_needed ─

def test_age_unknown_with_manager_not_in_candidate_followups():
    """Option A: age_unknown with manager must NOT appear in Candidate Follow-Ups."""
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _dana_managers_csv(tmp)
        rows = [_row(Outcome.AGE_UNKNOWN.value, manager_norm="dana wu")]
        _writer.write_outputs(rows, [], _profile(1), managers_path, tmp)
        # no unassigned file — row has a manager
        assert not glob.glob(os.path.join(tmp, "unassigned_*.xlsx"))
        # manager workbook may or may not exist; if it does, Follow-Ups tab must be empty
        xlsx = [f for f in os.listdir(tmp) if f.startswith("Dana_Wu") and f.endswith(".xlsx")]
        for path in xlsx:
            from openpyxl import load_workbook as _lw
            ws = _lw(os.path.join(tmp, path))["Candidate Follow-Ups"]
            assert ws.max_row < 2, "age_unknown row must not appear in Candidate Follow-Ups"


# ── test 2: NEEDS_REVIEW + manager → manager workbook, NOT assignments_needed ─

def test_needs_review_with_manager_goes_to_manager_workbook():
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _dana_managers_csv(tmp)
        rows = [_row(Outcome.NEEDS_REVIEW.value, manager_norm="dana wu")]
        _writer.write_outputs(rows, [], _profile(1), managers_path, tmp)
        xlsx = [f for f in os.listdir(tmp) if f.startswith("Dana_Wu") and f.endswith(".xlsx")]
        assert xlsx, "manager workbook not written for needs_review row with a manager"
        assert not glob.glob(os.path.join(tmp, "unassigned_*.xlsx"))


# ── test 3: AGE_UNKNOWN + no manager → assignments_needed ────────────────────

def test_age_unknown_without_manager_goes_to_assignments_needed():
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _dana_managers_csv(tmp)
        rows = [_row(Outcome.AGE_UNKNOWN.value, manager_norm="")]
        _writer.write_outputs(rows, [], _profile(1), managers_path, tmp)
        asgn_files = glob.glob(os.path.join(tmp, "unassigned_*.xlsx"))
        assert asgn_files, "unassigned_*.xlsx not written for age_unknown row without manager"
        ws = load_workbook(asgn_files[0])["Assignment Required"]
        assert ws.max_row >= 2, "age_unknown row missing from unassigned Tab 1"


# ── test 4: NEEDS_REVIEW + no manager → assignments_needed ───────────────────

def test_needs_review_without_manager_goes_to_assignments_needed():
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _dana_managers_csv(tmp)
        rows = [_row(Outcome.NEEDS_REVIEW.value, manager_norm="")]
        _writer.write_outputs(rows, [], _profile(1), managers_path, tmp)
        asgn_files = glob.glob(os.path.join(tmp, "unassigned_*.xlsx"))
        assert asgn_files, "unassigned_*.xlsx not written for needs_review row without manager"
        ws = load_workbook(asgn_files[0])["Assignment Required"]
        assert ws.max_row >= 2, "needs_review row missing from unassigned Tab 1"


# ── test 5: FINISHED rows → no per-manager file written ──────────────────────

def test_finished_row_does_not_produce_manager_workbook():
    """A manager who only appears on FINISHED rows must not get a workbook."""
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _dana_managers_csv(tmp)
        rows = [_row(Outcome.FINISHED.value, manager_norm="dana wu")]
        _writer.write_outputs(rows, [], _profile(1), managers_path, tmp)
        xlsx = [f for f in os.listdir(tmp) if f.startswith("Dana_Wu") and f.endswith(".xlsx")]
        assert not xlsx, "no workbook should be written when the manager's only rows are finished"


# ── test 6: two managers → rows go only to their own file ────────────────────

def test_manager_rows_do_not_appear_in_other_managers_workbook():
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
            {"normalized_name": "alex jones", "display_name": "Alex Jones",
             "email": "a@e.com", "role": "hiring_manager"},
        ])
        dana_row = _row(Outcome.STUCK.value, manager_norm="dana wu", email="dana_cand@b.com")
        alex_row = _row(Outcome.STUCK.value, manager_norm="alex jones", email="alex_cand@b.com")
        _writer.write_outputs([dana_row, alex_row], [], _profile(2), managers_path, tmp)

        dana_files = [f for f in os.listdir(tmp) if f.startswith("Dana_Wu") and f.endswith(".xlsx")]
        alex_files = [f for f in os.listdir(tmp) if f.startswith("Alex_Jones") and f.endswith(".xlsx")]
        assert dana_files, "Dana Wu workbook not written"
        assert alex_files, "Alex Jones workbook not written"

        # Dana's candidate must NOT appear in Alex's workbook
        wb_alex = load_workbook(os.path.join(tmp, alex_files[0]))
        ws_alex = wb_alex["Candidate Follow-Ups"]
        alex_emails = [ws_alex.cell(r, 2).value for r in range(2, ws_alex.max_row + 1)]
        assert "dana_cand@b.com" not in alex_emails, "Dana's candidate leaked into Alex's workbook"
