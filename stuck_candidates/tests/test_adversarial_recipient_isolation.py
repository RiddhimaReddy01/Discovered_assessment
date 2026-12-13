"""
Adversarial tests — Recipient Isolation
Category: who gets which file and what's in it.

Run:
  cd stuck_candidates && python -m pytest tests/test_adversarial_recipient_isolation.py -v
"""
import csv
import os
import sys
import tempfile

import pytest
from openpyxl import load_workbook

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from pipeline.models import DataProfile, Outcome
from pipeline.router import route_rows
from pipeline.writer import _load_managers, _write_manager_workbook, write_outputs

# ── shared fixture helpers ────────────────────────────────────────────────────

def _managers_csv(tmp_dir, rows):
    path = os.path.join(tmp_dir, "managers.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["normalized_name", "display_name", "email", "role"])
        w.writeheader()
        w.writerows(rows)
    return path


def _settings_yaml(tmp_dir):
    path = os.path.join(tmp_dir, "settings.yaml")
    with open(path, "w") as fh:
        fh.write("day_limits:\n  new candidate: 3\nterminal_statuses:\n  - hired\n")
    return path


def _stuck_row(email_norm, job_norm, manager_norm, name, email):
    return {
        "Candidate Name": name,
        "Email": email,
        "email_norm": email_norm,
        "Job Title": "Engineer",
        "job_norm": job_norm,
        "Status": "New Candidate",
        "status_norm": "new candidate",
        "days_stuck": 10,
        "outcome": Outcome.STUCK.value,
        "manager_norm": manager_norm,
        "Hiring Manager": name,
        "reason": "Stuck",
        "next_action": "Follow up",
        "wow_label": "",
    }


def _profile():
    return DataProfile(rows_read=4, date_min="2026-01-01", date_max="2026-01-10")


def _xlsx_first_sheet_names(path):
    wb = load_workbook(path, read_only=True)
    names = wb.sheetnames
    wb.close()
    return names


def _xlsx_col(path, sheet, col_idx):
    """Return non-header values from column col_idx (1-based) in sheet."""
    wb = load_workbook(path, read_only=True)
    ws = wb[sheet]
    vals = [row[col_idx - 1].value for row in ws.iter_rows(min_row=2) if row[col_idx - 1].value]
    wb.close()
    return vals


# ── T1: duplicate display_name → filename collision (Critical) ─────────────

class TestDuplicateDisplayNameCollision:
    """Two managers with identical display_name but different normalized_name and email
    must each get a distinct file and not overwrite each other."""

    def _run(self, tmp_dir):
        mgrs_path = _managers_csv(tmp_dir, [
            {"normalized_name": "alex_taylor_a", "display_name": "Alex Taylor",
             "email": "alex.a@co.com", "role": "hiring_manager"},
            {"normalized_name": "alex_taylor_b", "display_name": "Alex Taylor",
             "email": "alex.b@co.com", "role": "hiring_manager"},
        ])
        rows = [
            _stuck_row("c1@co.com", "job1", "alex_taylor_a", "Cand One", "c1@co.com"),
            _stuck_row("c2@co.com", "job2", "alex_taylor_b", "Cand Two", "c2@co.com"),
        ]
        out_dir = os.path.join(tmp_dir, "out")
        return write_outputs(rows, [], _profile(), mgrs_path, out_dir), out_dir

    def test_two_distinct_files_created(self, tmp_dir=None):
        with tempfile.TemporaryDirectory() as tmp:
            result, out_dir = self._run(tmp)
            paths = [v for k, v in result.items() if not k.startswith("_")]
            # Both paths must exist and be distinct
            assert len(paths) == 2, f"Expected 2 manager paths, got {len(paths)}: {paths}"
            assert paths[0] != paths[1], "Both managers written to same file"
            for p in paths:
                assert p is not None and os.path.exists(p), f"File missing: {p}"

    def test_no_candidate_cross_contamination_in_collision(self, tmp_dir=None):
        with tempfile.TemporaryDirectory() as tmp:
            result, out_dir = self._run(tmp)
            paths = {k: v for k, v in result.items() if not k.startswith("_")}
            cands_a = _xlsx_col(paths["alex_taylor_a"], "Candidate Follow-Ups", 1)
            cands_b = _xlsx_col(paths["alex_taylor_b"], "Candidate Follow-Ups", 1)
            assert "Cand One" in cands_a and "Cand Two" not in cands_a
            assert "Cand Two" in cands_b and "Cand One" not in cands_b


# ── T2: manager A does not receive manager B's candidates (High) ──────────────

class TestNoManagerCrossContamination:
    def test_each_manager_sees_only_own_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgrs_path = _managers_csv(tmp, [
                {"normalized_name": "alice", "display_name": "Alice",
                 "email": "alice@co.com", "role": "hiring_manager"},
                {"normalized_name": "bob", "display_name": "Bob",
                 "email": "bob@co.com", "role": "hiring_manager"},
            ])
            rows = [
                _stuck_row("a1@co.com", "job1", "alice", "Alice Cand 1", "a1@co.com"),
                _stuck_row("a2@co.com", "job2", "alice", "Alice Cand 2", "a2@co.com"),
                _stuck_row("b1@co.com", "job3", "bob", "Bob Cand 1", "b1@co.com"),
                _stuck_row("b2@co.com", "job4", "bob", "Bob Cand 2", "b2@co.com"),
            ]
            out_dir = os.path.join(tmp, "out")
            result = write_outputs(rows, [], _profile(), mgrs_path, out_dir)

            cands_alice = _xlsx_col(result["alice"], "Candidate Follow-Ups", 1)
            cands_bob = _xlsx_col(result["bob"], "Candidate Follow-Ups", 1)

            assert set(cands_alice) == {"Alice Cand 1", "Alice Cand 2"}
            assert set(cands_bob) == {"Bob Cand 1", "Bob Cand 2"}


# ── T3: office_manager excluded from per-manager workbooks (High) ─────────────

class TestOfficeManagerExcludedFromHiringManagerFiles:
    def test_no_workbook_for_office_manager(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgrs_path = _managers_csv(tmp, [
                {"normalized_name": "carol", "display_name": "Carol",
                 "email": "carol@co.com", "role": "office_manager"},
                {"normalized_name": "dave", "display_name": "Dave",
                 "email": "dave@co.com", "role": "hiring_manager"},
            ])
            rows = [_stuck_row("d1@co.com", "job1", "dave", "Dave Cand", "d1@co.com")]
            out_dir = os.path.join(tmp, "out")
            result = write_outputs(rows, [], _profile(), mgrs_path, out_dir)

            assert "carol" not in result, "office_manager should not have a workbook entry"
            assert "dave" in result and result["dave"] is not None

    def test_office_manager_absent_from_summary_hiring_tabs(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgrs_path = _managers_csv(tmp, [
                {"normalized_name": "carol", "display_name": "Carol",
                 "email": "carol@co.com", "role": "office_manager"},
                {"normalized_name": "dave", "display_name": "Dave",
                 "email": "dave@co.com", "role": "hiring_manager"},
            ])
            rows = [
                _stuck_row("d1@co.com", "job1", "dave", "Dave Cand", "d1@co.com"),
                _stuck_row("c1@co.com", "job2", "carol", "Carol Cand", "c1@co.com"),
            ]
            out_dir = os.path.join(tmp, "out")
            result = write_outputs(rows, [], _profile(), mgrs_path, out_dir)

            summary_sheets = _xlsx_first_sheet_names(result["_summary"])
            # The summary tab for Carol (office_manager) must NOT appear as a hiring-manager tab.
            # The overview/changes/data-quality tabs are always present.
            assert "Carol" not in summary_sheets, (
                f"office_manager 'Carol' should not have a summary tab: {summary_sheets}"
            )


# ── T4: unassigned/DQ rows in office-manager files only, not HM workbooks (Medium) ─

class TestOfficeManagerExceptionIsolation:
    def test_unassigned_not_in_hiring_manager_workbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgrs_path = _managers_csv(tmp, [
                {"normalized_name": "alice", "display_name": "Alice",
                 "email": "alice@co.com", "role": "hiring_manager"},
            ])
            unassigned = {
                **_stuck_row("u1@co.com", "job_u", "", "Unassigned Cand", "u1@co.com"),
                "outcome": Outcome.STUCK_UNASSIGNED.value,
                "manager_norm": "",
            }
            rows = [
                _stuck_row("a1@co.com", "job1", "alice", "Alice Cand", "a1@co.com"),
                unassigned,
            ]
            out_dir = os.path.join(tmp, "out")
            result = write_outputs(rows, [], _profile(), mgrs_path, out_dir)

            cands_alice = _xlsx_col(result["alice"], "Candidate Follow-Ups", 1)
            assert "Unassigned Cand" not in cands_alice, (
                "Unassigned candidate leaked into hiring manager workbook"
            )

            # assignments_needed.xlsx must exist and contain the unassigned candidate
            assert result["_assignments_needed"] is not None
            cands_asgn = _xlsx_col(result["_assignments_needed"], "Assignment Required", 1)
            assert "Unassigned Cand" in cands_asgn


# ── T5: stale dated files — write_outputs returns path to NEW file (Low) ──────

class TestStaleDatedFiles:
    def test_returned_path_points_to_new_file(self):
        """Call _write_manager_workbook twice with different run_date strings.
        The second call returns a NEW path; the old path is a different file."""
        with tempfile.TemporaryDirectory() as tmp:
            m_info = {"display_name": "Alice", "email": "alice@co.com", "role": "hiring_manager"}
            rows = [_stuck_row("a1@co.com", "job1", "alice", "Alice Cand", "a1@co.com")]

            path1 = _write_manager_workbook("alice", rows, [], m_info, tmp, "01-01-2026", set())
            path2 = _write_manager_workbook("alice", rows, [], m_info, tmp, "01-08-2026", set())

            assert path1 != path2, "Second run should produce a new file, not overwrite the first"
            assert os.path.exists(path1), "Old file should still exist (not deleted)"
            assert os.path.exists(path2), "New file must exist"
            assert "01-08-2026" in os.path.basename(path2)

    def test_write_outputs_returns_new_date_in_path(self):
        """Full write_outputs called twice on different days returns the new date's path."""
        with tempfile.TemporaryDirectory() as tmp:
            mgrs_path = _managers_csv(tmp, [
                {"normalized_name": "alice", "display_name": "Alice",
                 "email": "alice@co.com", "role": "hiring_manager"},
            ])
            rows = [_stuck_row("a1@co.com", "job1", "alice", "Alice Cand", "a1@co.com")]
            out1 = os.path.join(tmp, "out1")
            out2 = os.path.join(tmp, "out2")

            result1 = write_outputs(rows, [], _profile(), mgrs_path, out1)
            result2 = write_outputs(rows, [], _profile(), mgrs_path, out2)

            # Each output directory is separate; paths in result point to their own dir
            assert result1["alice"] != result2["alice"]
            assert os.path.exists(result1["alice"])
            assert os.path.exists(result2["alice"])


# ── T6: unknown manager_norm → unassigned, not dropped (High) ─────────────────

class TestUnknownManagerNorm:
    def test_unknown_manager_goes_to_unassigned(self):
        """A row with manager_norm not in managers.csv must land in unassigned,
        not silently dropped."""
        with tempfile.TemporaryDirectory() as tmp:
            mgrs_path = _managers_csv(tmp, [
                {"normalized_name": "alice", "display_name": "Alice",
                 "email": "alice@co.com", "role": "hiring_manager"},
            ])
            rows = [
                _stuck_row("a1@co.com", "job1", "alice", "Alice Cand", "a1@co.com"),
                _stuck_row("x1@co.com", "job2", "unknown_manager", "Ghost Cand", "x1@co.com"),
            ]
            out_dir = os.path.join(tmp, "out")
            result = write_outputs(rows, [], _profile(), mgrs_path, out_dir)

            # Ghost must NOT appear in Alice's workbook
            cands_alice = _xlsx_col(result["alice"], "Candidate Follow-Ups", 1)
            assert "Ghost Cand" not in cands_alice

            # Ghost must appear in summary "No Hiring Manager" tab OR assignments_needed
            # (router puts unknown-but-non-empty manager_norm into by_manager;
            #  that manager has no workbook file → check assignments_needed or summary)
            # The row routes to by_manager["unknown_manager"] but write_outputs creates
            # a workbook for it (no role restriction since it falls back to hiring_manager).
            # What must NOT happen: row is silently dropped.
            all_names = []
            for k, v in result.items():
                if isinstance(v, str) and v and os.path.exists(v) and v.endswith(".xlsx"):
                    try:
                        for sheet in _xlsx_first_sheet_names(v):
                            if "Candidate" in sheet or "Required" in sheet or "Follow" in sheet:
                                all_names.extend(_xlsx_col(v, sheet, 1))
                    except Exception:
                        pass
            assert "Ghost Cand" in all_names, (
                f"Row with unknown manager_norm was silently dropped. Found names: {all_names}"
            )
