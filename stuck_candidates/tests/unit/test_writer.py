"""
Phase 2 writer tests.

Change 1 (done): _load_managers reads 'role' column.
Change 2 (pending): per-manager workbooks, issue routing, write_outputs returns dict.

Tests for Change 2 will fail with AttributeError until the helpers are implemented.
"""
import csv
import os
import tempfile

import pytest
from openpyxl import load_workbook

import pipeline.writer as _writer
from pipeline.models import DataProfile, Outcome, Warning


# ── shared fixtures ──────────────────────────────────────────────────────────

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


def _stuck_row(manager_norm="dana wu", email="a@b.com", job="eng"):
    return {
        "Candidate Name": "Ann Smith",
        "Email": email,
        "Job Title": job,
        "Status": "New Candidate",
        "email_norm": email,
        "job_norm": job,
        "status_norm": "new candidate",
        "manager_norm": manager_norm,
        "Hiring Manager": "Dana Wu",
        "outcome": Outcome.STUCK.value,
        "days_stuck": 14,
        "reason": "Stuck in New Candidate for 14 days",
        "next_action": "Follow up",
        "wow_label": "",
    }


def _warning(email="a@b.com", job="eng"):
    return Warning(
        row_index=0, field="Status Date", raw_value="", message="blank date",
        name="Ann Smith", email=email,
    )


# ── Change 1: _load_managers role column ────────────────────────────────────

def test_load_managers_reads_role_column():
    with tempfile.TemporaryDirectory() as tmp:
        path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
            {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy",
             "email": "r@e.com", "role": "office_manager"},
        ])
        mgrs = _writer._load_managers(path)
    assert mgrs["dana wu"]["role"] == "hiring_manager"
    assert mgrs["riddhima reddy"]["role"] == "office_manager"


def test_load_managers_no_role_column_defaults_to_hiring_manager(capsys):
    with tempfile.TemporaryDirectory() as tmp:
        path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu", "email": "d@e.com"},
        ], with_role=False)
        mgrs = _writer._load_managers(path)
    assert mgrs["dana wu"]["role"] == "hiring_manager"
    assert "role" in capsys.readouterr().out.lower()


def test_load_managers_blank_role_defaults_to_hiring_manager():
    with tempfile.TemporaryDirectory() as tmp:
        path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": ""},
        ])
        mgrs = _writer._load_managers(path)
    assert mgrs["dana wu"]["role"] == "hiring_manager"


def test_load_managers_missing_file_returns_empty():
    assert _writer._load_managers("/does/not/exist.csv") == {}


# ── Change 2: _write_manager_workbook ───────────────────────────────────────

def _get(name):
    fn = getattr(_writer, name, None)
    if fn is None:
        pytest.fail(f"{name} not yet implemented in writer.py")
    return fn


def test_write_manager_workbook_has_two_named_tabs():
    fn = _get("_write_manager_workbook")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn("dana wu", [_stuck_row()], [],
                  {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026")
        wb = load_workbook(path)
        assert "Candidate Follow-Ups" in wb.sheetnames
        assert "Data Quality Issues" in wb.sheetnames


def test_write_manager_workbook_tab2_has_headers_with_zero_issues():
    fn = _get("_write_manager_workbook")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn("dana wu", [_stuck_row()], [],
                  {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026")
        ws = load_workbook(path)["Data Quality Issues"]
        assert ws.cell(1, 1).value is not None, "Tab 2 must always have a header row"


def test_write_manager_workbook_filename_format():
    fn = _get("_write_manager_workbook")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn("dana wu", [_stuck_row()], [],
                  {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026")
        assert os.path.basename(path) == "Dana_Wu_12-12-2026.xlsx"


def test_write_manager_workbook_skip_when_no_rows_no_issues():
    fn = _get("_write_manager_workbook")
    with tempfile.TemporaryDirectory() as tmp:
        result = fn("dana wu", [], [],
                    {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026")
        assert result is None
        xlsx = [f for f in os.listdir(tmp) if f.endswith(".xlsx")]
        assert xlsx == [], "no file should be written when rows and issues are both empty"


def test_write_manager_workbook_still_writes_when_issues_only():
    fn = _get("_write_manager_workbook")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn("dana wu", [], [_warning()],
                  {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026")
        assert path is not None and os.path.exists(path)


# ── Change 2: _write_assignments_needed ─────────────────────────────────────

def test_write_assignments_needed_has_two_tabs():
    fn = _get("_write_assignments_needed")
    row = _stuck_row(manager_norm="")
    row["outcome"] = Outcome.STUCK_UNASSIGNED.value
    with tempfile.TemporaryDirectory() as tmp:
        path = fn([row], [], tmp)
        wb = load_workbook(path)
        assert "Assignment Required" in wb.sheetnames
        assert "Data Issues to Delegate" in wb.sheetnames


def test_write_assignments_needed_skip_when_empty():
    fn = _get("_write_assignments_needed")
    with tempfile.TemporaryDirectory() as tmp:
        result = fn([], [], tmp)
        assert result is None


def test_write_assignments_needed_tab2_has_headers_with_zero_issues():
    fn = _get("_write_assignments_needed")
    row = _stuck_row(manager_norm="")
    row["outcome"] = Outcome.STUCK_UNASSIGNED.value
    with tempfile.TemporaryDirectory() as tmp:
        path = fn([row], [], tmp)
        ws = load_workbook(path)["Data Issues to Delegate"]
        assert ws.cell(1, 1).value is not None


# ── Change 2: _write_changes_this_week_file ──────────────────────────────────

def test_write_changes_this_week_filename_format():
    fn = _get("_write_changes_this_week_file")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn([], [], None, tmp, "12-12-2026")
        assert os.path.basename(path) == "changes_this_week_12-12-2026.xlsx"
        assert os.path.exists(path)


# ── Change 2: write_outputs return value ────────────────────────────────────

def test_write_outputs_returns_dict_not_none():
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
        ])
        result = _writer.write_outputs(
            [_stuck_row()], [], _profile(1), managers_path, tmp,
        )
        assert isinstance(result, dict), "write_outputs must return a dict in Phase 2"


def test_write_outputs_dict_has_manager_key_with_filepath():
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
        ])
        result = _writer.write_outputs(
            [_stuck_row()], [], _profile(1), managers_path, tmp,
        )
        assert "dana wu" in result
        assert os.path.exists(result["dana wu"])


# ── Change 2: issue routing ──────────────────────────────────────────────────

def test_issue_routing_manager_issue_appears_in_manager_workbook():
    """An issue linked to a manager's row must land in that manager's Tab 2."""
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
        ])
        rows = [_stuck_row(manager_norm="dana wu")]
        result = _writer.write_outputs(
            rows, [_warning(email="a@b.com", job="eng")],
            _profile(1), managers_path, tmp,
        )
        assert isinstance(result, dict)
        wb = load_workbook(result["dana wu"])
        ws = wb["Data Quality Issues"]
        assert ws.max_row >= 2, "issue row missing from manager's Data Quality Issues tab"


def test_issue_routing_blank_manager_to_assignments_needed():
    """An issue whose row has no manager must land in assignments_needed Tab 2."""
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
        ])
        row = _stuck_row(manager_norm="")
        row["outcome"] = Outcome.STUCK_UNASSIGNED.value
        result = _writer.write_outputs(
            [row], [_warning(email="a@b.com", job="eng")],
            _profile(1), managers_path, tmp,
        )
        assert isinstance(result, dict)
        asgn = os.path.join(tmp, "assignments_needed.xlsx")
        assert os.path.exists(asgn), "assignments_needed.xlsx not created"
        ws = load_workbook(asgn)["Data Issues to Delegate"]
        assert ws.max_row >= 2, "issue row missing from Data Issues to Delegate tab"
