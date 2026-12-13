"""Unit tests for _cmd_assign in stuck_candidates.py."""
import csv
import os
import tempfile
from unittest.mock import patch

import pytest


def _has_cmd_assign():
    try:
        import stuck_candidates as sc
        return hasattr(sc, "_cmd_assign")
    except ImportError:
        return False


pytestmark = pytest.mark.skipif(
    not _has_cmd_assign(),
    reason="_cmd_assign not found in stuck_candidates.py"
)


def _get_fn():
    import stuck_candidates as sc
    return sc._cmd_assign


def _write_csv(path, fieldnames, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


_UNASSIGNED_FIELDS = [
    "Candidate Name", "Email", "Job Title", "Status",
    "days_stuck", "reason", "email_norm", "job_norm",
]


def test_assign_no_unassigned_csv_prints_message(capsys):
    """No unassigned.csv → prints 'No unassigned candidates found'."""
    with tempfile.TemporaryDirectory() as tmp:
        _get_fn()(["--out", tmp])
    out = capsys.readouterr().out
    assert "No unassigned candidates found" in out


def test_assign_empty_csv_prints_message(capsys):
    """unassigned.csv with headers only → 'No unassigned candidates to assign.'"""
    with tempfile.TemporaryDirectory() as tmp:
        _write_csv(os.path.join(tmp, "unassigned.csv"), _UNASSIGNED_FIELDS, [])
        _get_fn()(["--out", tmp])
    out = capsys.readouterr().out
    assert "No unassigned candidates to assign" in out


def test_assign_no_managers_csv_prints_message(capsys):
    """unassigned.csv with 1 row + no managers.csv → 'No managers found'."""
    with tempfile.TemporaryDirectory() as tmp:
        _write_csv(os.path.join(tmp, "unassigned.csv"), _UNASSIGNED_FIELDS,
                   [{"Candidate Name": "Ann", "Email": "a@b.com", "Job Title": "Eng",
                     "Status": "New Candidate", "days_stuck": "14", "reason": "stuck",
                     "email_norm": "a@b.com", "job_norm": "eng"}])
        _get_fn()(["--out", tmp, "--managers", os.path.join(tmp, "no_managers.csv")])
    out = capsys.readouterr().out
    assert "No managers found" in out


def test_assign_writes_assignments_csv():
    """With valid inputs + user picks '1', assignments.csv is written correctly."""
    with tempfile.TemporaryDirectory() as tmp:
        _write_csv(os.path.join(tmp, "unassigned.csv"), _UNASSIGNED_FIELDS,
                   [{"Candidate Name": "Ann Smith", "Email": "a@b.com", "Job Title": "Eng",
                     "Status": "New Candidate", "days_stuck": "14", "reason": "stuck",
                     "email_norm": "a@b.com", "job_norm": "eng"}])
        mgr_path = os.path.join(tmp, "managers.csv")
        _write_csv(mgr_path,
                   ["normalized_name", "display_name", "email", "role"],
                   [{"normalized_name": "dana wu", "display_name": "Dana Wu",
                     "email": "dana@co.com", "role": "hiring_manager"}])
        asgn_path = os.path.join(tmp, "assignments.csv")
        with patch("builtins.input", return_value="1"):
            _get_fn()(["--out", tmp, "--managers", mgr_path, "--assignments", asgn_path])
        assert os.path.exists(asgn_path), "assignments.csv not created"
        with open(asgn_path, newline="") as fh:
            rows = list(csv.DictReader(fh))
        assert len(rows) == 1
        assert rows[0]["email_norm"] == "a@b.com"
        assert rows[0]["manager_norm"] == "dana wu"
