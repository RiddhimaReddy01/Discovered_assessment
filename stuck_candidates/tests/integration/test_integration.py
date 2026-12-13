"""Integration tests: ADR rules, happy path, edge cases, downstream failures."""
import csv
import glob
import json
import os
import tempfile

import pytest
import yaml

from pipeline.classifier import classify
from pipeline.comparator import compare
from pipeline.deduplicator import deduplicate
from pipeline.models import DataProfile, Outcome
from pipeline.normalizer import normalize
from pipeline.validator import validate
from pipeline.writer import write_outputs

_RUN_DATE = "2024-03-15"

_CFG = {
    "run_date": _RUN_DATE,
    "day_limits": {
        "new candidate": 7,
        "send assessment": 7,
        "assessment completed": 3,
        "interview requested": 3,
        "interview scheduled": 7,
        "offer sent": 7,
    },
    "terminal_statuses": ["rejected"],
}


def _row(email="test@x.com", status="New Candidate", date="2024-03-01",
         manager="dana wu", job="Engineer"):
    return {
        "Candidate Name": "Test User",
        "Email": email,
        "Job Title": job,
        "Status": status,
        "Status Date": date,
        "Hiring Manager": manager,
    }


def _make_config(tmp_dir):
    path = os.path.join(tmp_dir, "settings.yaml")
    with open(path, "w") as fh:
        yaml.dump(_CFG, fh)
    return path


def _pipeline(raw_rows, tmp_dir, managers_path=None, out_dir=None):
    """normalize → deduplicate → classify → compare → write.
    managers_path defaults to a non-existent path; _load_managers handles that gracefully."""
    cfg = _make_config(tmp_dir)
    hist = os.path.join(tmp_dir, "history.json")
    out = out_dir or os.path.join(tmp_dir, "output")
    mgr = managers_path if managers_path is not None else os.path.join(tmp_dir, "managers.csv")

    rows, _ = normalize(raw_rows)
    rows, conflicts = deduplicate(rows)
    rows, _ = classify(rows, cfg)
    rows, _, _, _ = compare(rows, hist)
    result = write_outputs(rows, [], DataProfile(rows_read=len(raw_rows)), mgr, out)
    return rows, conflicts, out, result


# ── Happy path ────────────────────────────────────────────────────────────────

def test_happy_path_e2e():
    raw = [
        _row("a@x.com", "New Candidate",  "2024-03-01", "dana wu"),  # 14d → stuck
        _row("b@x.com", "New Candidate",  "2024-03-10", "dana wu"),  # 5d  → not_stuck
        _row("c@x.com", "Rejected",       "2024-03-01", "dana wu"),  # terminal → finished
        _row("d@x.com", "Unknown Stage",  "2024-03-01", "dana wu"),  # → needs_review
        _row("e@x.com", "New Candidate",  "",           "dana wu"),  # no date → age_unknown
        _row("f@x.com", "New Candidate",  "2024-03-01", ""),         # no mgr → stuck_unassigned
    ]
    with tempfile.TemporaryDirectory() as tmp:
        rows, _, out, _ = _pipeline(raw, tmp)
        outcomes = {r["Email"]: r["outcome"] for r in rows}
        assert outcomes["a@x.com"] == Outcome.STUCK.value
        assert outcomes["b@x.com"] == Outcome.NOT_STUCK.value
        assert outcomes["c@x.com"] == Outcome.FINISHED.value
        assert outcomes["d@x.com"] == Outcome.NEEDS_REVIEW.value
        assert outcomes["e@x.com"] == Outcome.AGE_UNKNOWN.value
        assert outcomes["f@x.com"] == Outcome.STUCK_UNASSIGNED.value
        assert glob.glob(os.path.join(out, "summary_*.xlsx"))


# ── ADR rules ─────────────────────────────────────────────────────────────────

def test_adr_day_limit_boundary():
    # classifier uses days > limit, not >=; 7d is NOT stuck, 8d is stuck
    raw = [
        _row("at@x.com",  "New Candidate", "2024-03-08", "dana wu"),  # 7d == limit
        _row("ov@x.com",  "New Candidate", "2024-03-07", "dana wu"),  # 8d  > limit
    ]
    with tempfile.TemporaryDirectory() as tmp:
        rows, _, _, _ = _pipeline(raw, tmp)
    outcomes = {r["Email"]: r["outcome"] for r in rows}
    assert outcomes["at@x.com"] == Outcome.NOT_STUCK.value
    assert outcomes["ov@x.com"] == Outcome.STUCK.value


def test_adr_terminal_becomes_finished():
    raw = [_row("r@x.com", "Rejected", "2024-03-01", "dana wu")]
    with tempfile.TemporaryDirectory() as tmp:
        rows, _, out, _ = _pipeline(raw, tmp)
        assert rows[0]["outcome"] == Outcome.FINISHED.value
        # finished rows must never appear in per-manager workbooks
        assert not any(f.endswith("_stuck.xlsx") for f in os.listdir(out))


def test_adr_no_manager_is_stuck_unassigned():
    raw = [_row("x@x.com", "New Candidate", "2024-03-01", manager="")]
    with tempfile.TemporaryDirectory() as tmp:
        rows, _, _, _ = _pipeline(raw, tmp)
    assert rows[0]["outcome"] == Outcome.STUCK_UNASSIGNED.value


def test_adr_unknown_status_is_needs_review():
    raw = [_row("x@x.com", "Some Invented Status", "2024-03-01", "dana wu")]
    with tempfile.TemporaryDirectory() as tmp:
        rows, _, _, _ = _pipeline(raw, tmp)
    assert rows[0]["outcome"] == Outcome.NEEDS_REVIEW.value


# ── Edge cases / invalid inputs ───────────────────────────────────────────────

def test_empty_csv_stops():
    headers = ["Candidate Name", "Email", "Job Title", "Status", "Status Date", "Hiring Manager"]
    with pytest.raises(SystemExit):
        validate(headers, iter([]))


def test_missing_required_column_stops():
    headers = ["Candidate Name", "Email", "Job Title", "Status Date", "Hiring Manager"]  # "Status" absent
    with pytest.raises(SystemExit):
        validate(headers, iter([{}]))


def test_duplicate_rows_deduped_and_invariant_holds():
    raw = [
        _row("dup@x.com", "New Candidate", "2024-03-01", "dana wu"),
        _row("dup@x.com", "New Candidate", "2024-03-05", "dana wu"),  # same key, later date wins
        _row("ok@x.com",  "Rejected",      "2024-03-01", "dana wu"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        rows, conflicts, _, _ = _pipeline(raw, tmp)
    assert len(conflicts) == 1
    assert len(rows) + len(conflicts) == len(raw)


def test_future_date_becomes_needs_review():
    raw = [_row("x@x.com", "New Candidate", "9999-01-01", "dana wu")]
    with tempfile.TemporaryDirectory() as tmp:
        rows, _, _, _ = _pipeline(raw, tmp)
    assert rows[0]["outcome"] == Outcome.NEEDS_REVIEW.value


def test_malformed_date_becomes_age_unknown():
    raw = [_row("x@x.com", "New Candidate", "not-a-date", "dana wu")]
    with tempfile.TemporaryDirectory() as tmp:
        rows, _, _, _ = _pipeline(raw, tmp)
    assert rows[0]["outcome"] == Outcome.AGE_UNKNOWN.value


# ── Downstream dependency failures ────────────────────────────────────────────

def test_missing_config_file_raises():
    rows, _ = normalize([_row()])
    with pytest.raises(SystemExit):
        classify(rows, "/nonexistent/path/settings.yaml")


def test_missing_managers_csv_still_writes():
    raw = [_row("x@x.com", "New Candidate", "2024-03-01", "dana wu")]
    with tempfile.TemporaryDirectory() as tmp:
        _, _, out, _ = _pipeline(raw, tmp, managers_path="/nonexistent/managers.csv")
        assert glob.glob(os.path.join(out, "summary_*.xlsx"))


def test_manager_name_collision_no_oversized_sheet():
    """Two managers whose names share the first 31 chars must not produce a >31-char sheet tab."""
    import openpyxl
    long_a = "This Is An Extremely Long Manager Name A"
    long_b = "This Is An Extremely Long Manager Name B"
    raw = [
        _row("a@x.com", "New Candidate", "2024-03-01", long_a),
        _row("b@x.com", "New Candidate", "2024-03-01", long_b),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        _, _, out, _ = _pipeline(raw, tmp)
        wb = openpyxl.load_workbook(glob.glob(os.path.join(out, "summary_*.xlsx"))[0])
        for name in wb.sheetnames:
            assert len(name) <= 31, f"sheet '{name}' is {len(name)} chars (Excel max is 31)"


def test_corrupt_history_json_treated_as_first_run():
    # comparator.py catches JSONDecodeError and treats corrupt history as a first run
    # (see adversarial T3 regression suite for full coverage)
    with tempfile.TemporaryDirectory() as tmp:
        hist = os.path.join(tmp, "history.json")
        with open(hist, "w") as fh:
            fh.write("{ not valid json }")
        rows, _ = normalize([_row()])
        out, issues, last_run_date, _ = compare(rows, hist)
        assert last_run_date is None, "corrupt history must be treated as first run"


# ── Helpers for Phase 2 tests ─────────────────────────────────────────────────

def _make_managers_csv(tmp_dir, rows):
    path = os.path.join(tmp_dir, "managers.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["normalized_name", "display_name", "email", "role"])
        w.writeheader()
        w.writerows(rows)
    return path


# ── Phase 2 output shape tests ────────────────────────────────────────────────

def test_phase2_per_manager_workbook_exists():
    """After a full pipeline run with a stuck row, a per-manager .xlsx file appears in out_dir.
    FAILS until _write_manager_workbook is implemented."""
    with tempfile.TemporaryDirectory() as tmp:
        mgr_path = _make_managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "dana@x.com", "role": "hiring_manager"},
        ])
        raw = [_row("a@x.com", "New Candidate", "2024-03-01", "dana wu")]  # 14d → stuck
        _, _, out, _ = _pipeline(raw, tmp, managers_path=mgr_path)
        # per-manager files are named like dana_wu_2024-03-15.xlsx (not summary.xlsx)
        per_manager = [f for f in glob.glob(os.path.join(out, "*_*.xlsx"))
                       if not os.path.basename(f).startswith(("summary_", "changes_this_week_", "unassigned_"))]
        assert len(per_manager) >= 1, "expected at least one per-manager workbook"


def test_phase2_assignments_needed_exists_when_unassigned():
    """assignments_needed.xlsx is created when at least one row has no manager.
    FAILS until write_outputs Phase 2 impl is done."""
    with tempfile.TemporaryDirectory() as tmp:
        raw = [_row("x@x.com", "New Candidate", "2024-03-01", manager="")]
        _, _, out, _ = _pipeline(raw, tmp)
        assert glob.glob(os.path.join(out, "unassigned_*.xlsx"))


def test_phase2_summary_xlsx_still_exists():
    """summary.xlsx is still written in Phase 2 (regression guard).
    Should PASS today."""
    with tempfile.TemporaryDirectory() as tmp:
        raw = [_row("a@x.com", "New Candidate", "2024-03-10", "dana wu")]
        _, _, out, _ = _pipeline(raw, tmp)
        assert glob.glob(os.path.join(out, "summary_*.xlsx"))


def test_phase2_changes_this_week_file_written():
    """A changes_this_week_*.xlsx file is created in out_dir.
    FAILS until _write_changes_this_week_file is implemented."""
    with tempfile.TemporaryDirectory() as tmp:
        raw = [_row("a@x.com", "New Candidate", "2024-03-10", "dana wu")]
        _, _, out, _ = _pipeline(raw, tmp)
        matches = glob.glob(os.path.join(out, "changes_this_week_*.xlsx"))
        assert len(matches) == 1, f"expected exactly one changes_this_week_*.xlsx, got {matches}"
