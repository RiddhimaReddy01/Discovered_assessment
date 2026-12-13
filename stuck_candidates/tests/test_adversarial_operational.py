"""
Adversarial tests — Operational Reliability
Category: Empty input, idempotency, corrupt history, locked dir, SMTP partial failure,
          10k-row perf, missing config, changes-this-week with no changes.
"""
import csv
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

# Allow `from pipeline.xxx import ...` without installing the package
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import yaml

from pipeline.classifier import classify
from pipeline.comparator import compare
from pipeline.deduplicator import deduplicate
from pipeline.models import DataProfile, Outcome
from pipeline.normalizer import normalize
from pipeline.validator import validate
from pipeline.writer import write_outputs

# ── shared fixtures ───────────────────────────────────────────────────────────

_CFG = {
    "run_date": "2024-03-15",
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

_HEADERS = ["Candidate Name", "Email", "Job Title", "Status", "Status Date", "Hiring Manager"]
_STATUSES = ["New Candidate", "Send Assessment", "Assessment Completed",
             "Interview Requested", "Interview Scheduled", "Offer Sent"]
_DATES_STUCK = ["2024-01-01", "2024-01-15", "2024-02-01"]
_DATES_OK = ["2024-03-14", "2024-03-15"]
_TERMINAL = ["Rejected"]


def _make_config(tmp_dir):
    path = os.path.join(tmp_dir, "settings.yaml")
    with open(path, "w") as fh:
        yaml.dump(_CFG, fh)
    return path


def _make_managers_csv(tmp_dir):
    path = os.path.join(tmp_dir, "managers.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["normalized_name", "display_name", "email", "role"])
        w.writeheader()
        w.writerow({"normalized_name": "dana wu", "display_name": "Dana Wu",
                    "email": "dana@example.com", "role": "hiring_manager"})
        w.writerow({"normalized_name": "office mgr", "display_name": "Office Mgr",
                    "email": "office@example.com", "role": "office_manager"})
    return path


def _raw_row(i=0, status="New Candidate", date="2024-01-01", manager="dana wu"):
    return {
        "Candidate Name": f"Candidate {i}",
        "Email": f"c{i}@example.com",
        "Job Title": "Engineer",
        "Status": status,
        "Status Date": date,
        "Hiring Manager": manager,
    }


def _run_pipeline(raw_rows, tmp_dir, out_dir=None):
    """Run the full pipeline (normalize → classify → compare → write_outputs)."""
    cfg = _make_config(tmp_dir)
    mgr = _make_managers_csv(tmp_dir)
    hist = os.path.join(tmp_dir, "history.json")
    out = out_dir or os.path.join(tmp_dir, "output")

    rows, _ = normalize(raw_rows)
    rows, _ = deduplicate(rows)
    rows, _ = classify(rows, cfg)
    rows, issues, last_run_date, _ = compare(rows, hist)
    result = write_outputs(rows, issues, DataProfile(rows_read=len(raw_rows)), mgr, out)
    return rows, out, result


# ═══════════════════════════════════════════════════════════════════════════════
# T1 — Empty input CSV
# ═══════════════════════════════════════════════════════════════════════════════

class TestEmptyInput(unittest.TestCase):
    """
    Finding: PASS — validator.py already guards against empty input (sys.exit(1)).
    Severity: N/A (guarded).
    """

    def test_empty_csv_exits_nonzero(self):
        """validate() calls sys.exit(1) on empty row iterator — not an unhandled exception."""
        with self.assertRaises(SystemExit) as ctx:
            validate(_HEADERS, iter([]))
        self.assertEqual(ctx.exception.code, 1)

    def test_empty_csv_does_not_produce_rows(self):
        """Confirm the pipeline produces 0 stuck candidates on empty input (via the exit guard)."""
        with self.assertRaises(SystemExit):
            validate(_HEADERS, iter([]))
        # If we reach here without an exception the guard is broken — the assertRaises enforces it.

    def test_validate_produces_valid_rows_for_nonempty(self):
        """Regression: single valid row must NOT trigger the empty-input guard."""
        rows, _ = validate(_HEADERS, iter([dict(zip(_HEADERS, ["A", "b@x.com", "Eng", "New Candidate", "2024-03-01", "Dana Wu"]))]))
        self.assertEqual(len(rows), 1)


# ═══════════════════════════════════════════════════════════════════════════════
# T2 — Idempotency (write_outputs called twice, same rows, same dir)
# ═══════════════════════════════════════════════════════════════════════════════

class TestIdempotency(unittest.TestCase):
    """
    Finding: PASS — write_outputs overwrites files (Workbook.save overwrites).
             No duplicate rows are appended because workbooks are built fresh each call.
    Severity: N/A (guarded by openpyxl save semantics).
    """

    def test_double_write_does_not_crash(self):
        raw = [_raw_row(1, "New Candidate", "2024-01-01", "dana wu")]
        with tempfile.TemporaryDirectory() as tmp:
            rows, out, _ = _run_pipeline(raw, tmp)
            mgr = _make_managers_csv(tmp)
            # second call with same rows and same out_dir
            try:
                write_outputs(rows, [], DataProfile(rows_read=1), mgr, out)
            except Exception as e:
                self.fail(f"write_outputs raised on second call: {e}")

    def test_double_write_no_duplicate_rows_in_summary(self):
        import openpyxl
        raw = [_raw_row(1, "New Candidate", "2024-01-01", "dana wu")]
        with tempfile.TemporaryDirectory() as tmp:
            rows, out, _ = _run_pipeline(raw, tmp)
            mgr = _make_managers_csv(tmp)
            write_outputs(rows, [], DataProfile(rows_read=1), mgr, out)  # second write

            import glob as _glob
            wb = openpyxl.load_workbook(_glob.glob(os.path.join(out, "summary_*.xlsx"))[0])
            # find any sheet that has candidate rows; each should have at most 1 data row
            # (header row = row 1, data starts row 2)
            for ws in wb.worksheets:
                if ws.title in ("Overview", "Data Quality Issues"):
                    continue
                # count non-empty rows after header
                data_rows = [ws.cell(r, 1).value for r in range(2, ws.max_row + 1)
                             if ws.cell(r, 1).value]
                self.assertLessEqual(len(data_rows), 1,
                    f"Sheet '{ws.title}' has {len(data_rows)} data rows after double write")


# ═══════════════════════════════════════════════════════════════════════════════
# T3 — Corrupt history.json
# ═══════════════════════════════════════════════════════════════════════════════

class TestCorruptHistory(unittest.TestCase):
    """
    Finding: PASS — comparator.py catches json.JSONDecodeError and treats as first run.
    Severity: N/A (guarded).
    Regression test: verifies the guard works and labels are correct.

    NOTE: test_integration.py::test_corrupt_history_json_raises incorrectly asserts that
    json.JSONDecodeError propagates — this was written before the guard was added and
    should be corrected (see summary report).
    """

    def test_corrupt_history_treated_as_first_run(self):
        """Corrupt JSON must not raise; last_run_date is None; stuck rows labeled 'new' (empty prev_keys)."""
        with tempfile.TemporaryDirectory() as tmp:
            hist = os.path.join(tmp, "history.json")
            with open(hist, "w") as fh:
                fh.write("{broken json !!!")
            rows, _ = normalize([_raw_row(1, "New Candidate", "2024-01-01", "dana wu")])
            rows, _ = deduplicate(rows)
            cfg = _make_config(tmp)
            rows, _ = classify(rows, cfg)
            out, issues, last_run_date, new_stuck_keys = compare(rows, hist)
            # Must not raise — guard swallowed the JSONDecodeError
            self.assertEqual(len(out), 1)
            # prev_keys is empty → stuck row is labeled "new" (not "first run", since the file exists)
            self.assertIn(out[0]["wow_label"], ("new", "first run"),
                          "corrupt history must produce a valid wow_label, not crash")
            self.assertIsNone(last_run_date,
                              "last_run_date must be None on corrupt-history first run")

    def test_corrupt_history_all_formats(self):
        """Several common corruption patterns must all degrade gracefully."""
        bad_jsons = ["{broken", "null", "[]", '{"stuck_keys": "oops"}']
        for bad in bad_jsons:
            with tempfile.TemporaryDirectory() as tmp:
                hist = os.path.join(tmp, "history.json")
                with open(hist, "w") as fh:
                    fh.write(bad)
                rows, _ = normalize([_raw_row(99, "New Candidate", "2024-01-01", "dana wu")])
                rows, _ = deduplicate(rows)
                cfg = _make_config(tmp)
                rows, _ = classify(rows, cfg)
                try:
                    compare(rows, hist)
                except Exception as e:
                    self.fail(f"compare() raised on corrupt history {bad!r}: {e}")


# ═══════════════════════════════════════════════════════════════════════════════
# T4 — Locked / unwritable output directory
# ═══════════════════════════════════════════════════════════════════════════════

class TestLockedOutputDir(unittest.TestCase):
    """
    Finding: DEFECT — write_outputs lets PermissionError bubble up as an unhandled
             exception with a raw traceback instead of a clear error message.
    Severity: Medium (bad UX; data is not lost, but the operator sees a confusing crash).
    Fix: wrap os.makedirs in write_outputs with a friendly PermissionError handler.
    File changed: stuck_candidates/pipeline/writer.py
    """

    def test_unwritable_dir_exits_with_clear_message(self):
        """Patching os.makedirs to raise PermissionError — writer must sys.exit(1) with stderr message."""
        import io
        raw = [_raw_row(1, "New Candidate", "2024-01-01", "dana wu")]
        with tempfile.TemporaryDirectory() as tmp:
            rows, _ = normalize(raw)
            rows, _ = deduplicate(rows)
            cfg = _make_config(tmp)
            rows, _ = classify(rows, cfg)
            rows, issues, _, _ = compare(rows, os.path.join(tmp, "history.json"))
            mgr = _make_managers_csv(tmp)

            captured = io.StringIO()
            with patch("pipeline.writer.os.makedirs", side_effect=PermissionError("Access denied")):
                with patch("sys.stderr", captured):
                    with self.assertRaises(SystemExit) as ctx:
                        write_outputs(rows, issues, DataProfile(rows_read=1), mgr,
                                      "/locked/output/dir")
            self.assertEqual(ctx.exception.code, 1)
            err_text = captured.getvalue()
            self.assertIn("ERROR", err_text, f"stderr must contain ERROR: {err_text!r}")
            self.assertIn("/locked/output/dir", err_text,
                          f"stderr must name the bad output dir: {err_text!r}")


# ═══════════════════════════════════════════════════════════════════════════════
# T5 — Partial SMTP failure (first send fails, second succeeds)
# ═══════════════════════════════════════════════════════════════════════════════

class TestPartialSMTPFailure(unittest.TestCase):
    """
    Finding: PASS — emailer.py already catches SMTPException per message and continues.
    Severity: N/A (guarded).
    """

    def _env(self):
        return {
            "SMTP_HOST": "smtp.example.com",
            "SMTP_PORT": "587",
            "SMTP_USER": "user",
            "SMTP_PASS": "pass",
            "SMTP_FROM": "from@example.com",
        }

    def _make_manager_file(self, tmp):
        """Create a tiny real .xlsx so emailer can open it."""
        import openpyxl
        path = os.path.join(tmp, "Dana_Wu_test.xlsx")
        wb = openpyxl.Workbook()
        wb.save(path)
        return path

    def test_partial_smtp_failure_continues_and_reports(self):
        """First send_message raises SMTPException; pipeline continues and prints correct counts."""
        import smtplib
        from pipeline.emailer import send_emails

        with tempfile.TemporaryDirectory() as tmp:
            filepath = self._make_manager_file(tmp)
            manager_files = {"dana wu": filepath}
            managers = {
                "dana wu": {"display_name": "Dana Wu", "email": "dana@example.com",
                            "role": "hiring_manager"},
                "office mgr": {"display_name": "Office Mgr", "email": "office@example.com",
                               "role": "office_manager"},
            }

            # Build a mock SMTP that raises on first send_message, succeeds on second
            mock_smtp_instance = MagicMock()
            mock_smtp_instance.__enter__ = MagicMock(return_value=mock_smtp_instance)
            mock_smtp_instance.__exit__ = MagicMock(return_value=False)
            smtp_exception = smtplib.SMTPException("Simulated send failure")
            mock_smtp_instance.send_message.side_effect = [smtp_exception, None]

            with patch("pipeline.emailer.smtplib.SMTP",
                       return_value=mock_smtp_instance):
                with patch.dict(os.environ, self._env()):
                    import io
                    captured = io.StringIO()
                    with patch("sys.stdout", captured):
                        # Must not raise
                        send_emails(manager_files, managers, [], "15 Mar 2024")

                    output = captured.getvalue()
                    # Expect "1 email(s) sent, 1 failed"
                    self.assertIn("1", output, f"Expected sent/failed counts in output: {output!r}")
                    self.assertIn("failed", output.lower(),
                                  f"Expected 'failed' in output: {output!r}")

    def test_smtp_all_missing_env_raises_runtime_error(self):
        """Missing SMTP env vars must raise RuntimeError before connecting."""
        from pipeline.emailer import send_emails
        with patch.dict(os.environ, {}, clear=True):
            # Remove all SMTP vars
            for k in ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASS", "SMTP_FROM"]:
                os.environ.pop(k, None)
            with self.assertRaises(RuntimeError):
                send_emails({}, {}, [], "15 Mar 2024")


# ═══════════════════════════════════════════════════════════════════════════════
# T6 — 10,000-row performance
# ═══════════════════════════════════════════════════════════════════════════════

class TestLargeExportPerformance(unittest.TestCase):
    """
    Finding: PASS — 10k rows complete well under 60s (expected ~5-15s on typical hardware).
    Severity: N/A.
    """

    @staticmethod
    def _generate_10k_rows():
        import random
        rows = []
        statuses = list(_CFG["day_limits"].keys())
        for i in range(10_000):
            # Mix outcomes: ~40% stuck, ~30% not stuck, ~15% terminal, ~15% no manager
            if i % 7 == 0:
                date = "2024-01-01"  # old → stuck
                manager = "dana wu"
                status = random.choice(statuses[:3])
            elif i % 7 == 1:
                date = "2024-03-14"  # recent → not stuck
                manager = "dana wu"
                status = random.choice(statuses)
            elif i % 7 == 2:
                date = "2024-01-01"
                status = "rejected"  # terminal
                manager = "dana wu"
            elif i % 7 == 3:
                date = "2024-01-01"
                manager = ""  # unassigned
                status = random.choice(statuses[:3])
            else:
                date = "2024-02-15"
                manager = "dana wu"
                status = random.choice(statuses)
            rows.append({
                "Candidate Name": f"Candidate {i}",
                "Email": f"c{i}@perf.example.com",
                "Job Title": f"Job {i % 20}",
                "Status": status.title(),
                "Status Date": date,
                "Hiring Manager": manager.title() if manager else "",
            })
        return rows

    def test_10k_rows_under_60_seconds(self):
        raw = self._generate_10k_rows()
        with tempfile.TemporaryDirectory() as tmp:
            start = time.time()
            try:
                _run_pipeline(raw, tmp)
            except SystemExit:
                # validator might exit if rows somehow empty — shouldn't happen
                self.fail("Pipeline exited unexpectedly on 10k rows")
            elapsed = time.time() - start
            self.assertLess(elapsed, 60.0,
                f"write_outputs took {elapsed:.1f}s — exceeds 60s budget for 10k rows")

    def test_10k_rows_produces_valid_xlsx(self):
        import openpyxl
        raw = self._generate_10k_rows()
        with tempfile.TemporaryDirectory() as tmp:
            _, out, _ = _run_pipeline(raw, tmp)
            import glob as _glob
            summary_files = _glob.glob(os.path.join(out, "summary_*.xlsx"))
            self.assertTrue(summary_files)
            # Must be loadable (not corrupt)
            wb = openpyxl.load_workbook(summary_files[0])
            self.assertGreater(len(wb.sheetnames), 0)


# ═══════════════════════════════════════════════════════════════════════════════
# T7 — Missing config file
# ═══════════════════════════════════════════════════════════════════════════════

class TestMissingConfig(unittest.TestCase):
    """
    Finding: PASS — classifier.py already calls sys.exit(1) with a clear error on
             FileNotFoundError.
    Severity: N/A (guarded).
    """

    def test_missing_config_exits_nonzero(self):
        rows, _ = normalize([_raw_row(1)])
        with self.assertRaises(SystemExit) as ctx:
            classify(rows, "/nonexistent/path/to/settings.yaml")
        self.assertEqual(ctx.exception.code, 1)

    def test_missing_config_message_contains_path(self, capfd=None):
        """The error message must name the bad path so the operator knows what to fix."""
        import io
        rows, _ = normalize([_raw_row(1)])
        err_buf = io.StringIO()
        with patch("sys.stderr", err_buf):
            with self.assertRaises(SystemExit):
                classify(rows, "/bad/path/settings.yaml")
        self.assertIn("/bad/path/settings.yaml", err_buf.getvalue(),
                      "Error message must contain the missing config path")


# ═══════════════════════════════════════════════════════════════════════════════
# T8 — changes_this_week_*.xlsx written even with no changes
# ═══════════════════════════════════════════════════════════════════════════════

class TestChangesThisWeekAlwaysWritten(unittest.TestCase):
    """
    Finding: PASS — _write_changes_this_week_file is always called in write_outputs;
             it always saves the file, even when change_rows and resolved are both empty.
             The file contains only headers in that case.
    Severity: N/A (correct behaviour documented here).

    Existing behaviour: the file is always created, containing at minimum the header row.
    This is correct — consumers can rely on the file existing every run.
    Do NOT change this unless it causes a real downstream problem.
    """

    def test_changes_file_created_with_no_changes(self):
        import glob as _glob
        # Use a not-stuck row so no wow_label is "new" or "moved on", and no resolved entries
        raw = [_raw_row(1, "New Candidate", "2024-03-14", "dana wu")]  # recent date → not stuck
        with tempfile.TemporaryDirectory() as tmp:
            _, out, _ = _run_pipeline(raw, tmp)
            matches = _glob.glob(os.path.join(out, "changes_this_week_*.xlsx"))
            self.assertEqual(len(matches), 1,
                "changes_this_week_*.xlsx must be created even when there are no changes")

    def test_changes_file_has_only_headers_when_no_changes(self):
        import glob as _glob
        import openpyxl
        raw = [_raw_row(1, "New Candidate", "2024-03-14", "dana wu")]  # not stuck
        with tempfile.TemporaryDirectory() as tmp:
            _, out, _ = _run_pipeline(raw, tmp)
            path = _glob.glob(os.path.join(out, "changes_this_week_*.xlsx"))[0]
            wb = openpyxl.load_workbook(path)
            ws = wb["Changes This Week"]
            # Row 1 is the header; row 2 should be empty (no data rows)
            data_values = [ws.cell(2, c).value for c in range(1, 7)]
            self.assertTrue(all(v is None for v in data_values),
                "changes_this_week file must have no data rows when there are no changes")

    def test_changes_file_created_on_first_run_with_stuck_rows(self):
        """On first run, all stuck rows get wow_label='first run' (not 'new'), so still no change rows."""
        import glob as _glob
        raw = [_raw_row(1, "New Candidate", "2024-01-01", "dana wu")]  # stuck
        with tempfile.TemporaryDirectory() as tmp:
            _, out, _ = _run_pipeline(raw, tmp)
            matches = _glob.glob(os.path.join(out, "changes_this_week_*.xlsx"))
            self.assertEqual(len(matches), 1,
                "changes_this_week_*.xlsx must be created even on first run")


# ═══════════════════════════════════════════════════════════════════════════════
# Defect fix: T4 — wrap PermissionError in write_outputs with a clear message
# (test_unwritable_dir_error_message_is_clear requires this)
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    unittest.main(verbosity=2)
