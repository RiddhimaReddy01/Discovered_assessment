"""
Phase 2 workbook content and naming tests.

Covers gaps not in test_writer.py:
- assignments_needed filename
- Tab 1 first data row content (both workbook types)
- changes_this_week sheet count and disk existence
- write_outputs integration: changes_this_week file created, assignments_needed suppressed
"""
import csv
import glob
import os
import tempfile

import pytest
from openpyxl import load_workbook

import pipeline.writer as _writer
from pipeline.models import DataProfile, Outcome, Warning


# ── shared fixtures ──────────────────────────────────────────────────────────

def _managers_csv(tmp_dir, rows):
    path = os.path.join(tmp_dir, "managers.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["normalized_name", "display_name", "email", "role"])
        w.writeheader()
        w.writerows(rows)
    return path


def _profile(n=1):
    return DataProfile(rows_read=n, date_min="2024-01-01", date_max="2024-03-01")


def _stuck_row(manager_norm="dana wu", email="a@b.com", job="eng"):
    return {
        "Candidate Name": "Ann Smith", "Email": email, "Job Title": job,
        "Status": "New Candidate", "email_norm": email, "job_norm": job,
        "status_norm": "new candidate", "manager_norm": manager_norm,
        "Hiring Manager": "Dana Wu", "outcome": Outcome.STUCK.value,
        "days_stuck": 14, "reason": "Stuck 14 days", "next_action": "Follow up", "wow_label": "",
    }


def _warning(email="a@b.com", job="eng"):
    return Warning(row_index=0, field="Status Date", raw_value="", message="blank date",
                   name="Ann Smith", email=email)


def _get(name):
    fn = getattr(_writer, name, None)
    if fn is None:
        pytest.fail(f"{name} not yet implemented in writer.py")
    return fn


# ── _write_assignments_needed ────────────────────────────────────────────────

def test_write_assignments_needed_filename():
    fn = _get("_write_assignments_needed")
    row = _stuck_row(manager_norm="")
    row["outcome"] = Outcome.STUCK_UNASSIGNED.value
    with tempfile.TemporaryDirectory() as tmp:
        path = fn([row], [], tmp, "12-12-2026")
        assert os.path.basename(path) == "unassigned_12-12-2026.xlsx"


def test_write_assignments_needed_tab1_first_data_row_candidate_name():
    fn = _get("_write_assignments_needed")
    row = _stuck_row(manager_norm="")
    row["outcome"] = Outcome.STUCK_UNASSIGNED.value
    with tempfile.TemporaryDirectory() as tmp:
        path = fn([row], [], tmp, "12-12-2026")
        ws = load_workbook(path)["Assignment Required"]
        # row 1 is headers; row 2 is first data row — candidate name must appear somewhere
        data_row = [ws.cell(2, c).value for c in range(1, ws.max_column + 1)]
        assert "Ann Smith" in data_row, f"Candidate name missing from Tab 1 row 2; got {data_row}"


# ── _write_changes_this_week_file ────────────────────────────────────────────

def test_write_changes_this_week_exactly_one_sheet():
    fn = _get("_write_changes_this_week_file")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn([], [], None, tmp, "12-12-2026")
        wb = load_workbook(path)
        assert len(wb.sheetnames) == 1, f"Expected 1 sheet, got {wb.sheetnames}"


def test_write_changes_this_week_file_exists_on_disk():
    fn = _get("_write_changes_this_week_file")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn([_stuck_row()], [], None, tmp, "12-12-2026")
        assert os.path.exists(path), f"File not found at returned path: {path}"


# ── write_outputs integration ────────────────────────────────────────────────

def test_write_outputs_creates_changes_this_week_file():
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
        ])
        _writer.write_outputs([_stuck_row()], [], _profile(1), managers_path, tmp)
        matches = glob.glob(os.path.join(tmp, "changes_this_week_*.xlsx"))
        assert matches, "write_outputs did not create a changes_this_week_*.xlsx file"


def test_write_outputs_no_assignments_needed_when_all_assigned():
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
        ])
        _writer.write_outputs([_stuck_row(manager_norm="dana wu")], [], _profile(1), managers_path, tmp)
        assert not glob.glob(os.path.join(tmp, "unassigned_*.xlsx")), \
            "unassigned_*.xlsx must not be created when all rows have a manager"


# ── _write_manager_workbook ──────────────────────────────────────────────────

def test_write_manager_workbook_tab1_first_data_row_candidate_name():
    fn = _get("_write_manager_workbook")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn("dana wu", [_stuck_row()], [],
                  {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026", set())
        ws = load_workbook(path)["Candidate Follow-Ups"]
        data_row = [ws.cell(2, c).value for c in range(1, ws.max_column + 1)]
        assert "Ann Smith" in data_row, f"Candidate name missing from Tab 1 row 2; got {data_row}"
