"""System test: real data file → full CLI → output written, no crash."""
import glob
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent.parent.parent  # stuck_candidates/
XLSX = HERE / "data" / "Given_data.xlsx"


def _run_cli(*extra_args):
    return subprocess.run(
        [sys.executable, str(HERE / "stuck_candidates.py"), str(XLSX), "--no-email", *extra_args],
        capture_output=True, text=True, cwd=str(HERE),
    )


def test_given_data_runs_without_error():
    with tempfile.TemporaryDirectory() as tmp:
        result = _run_cli("--out", tmp)
    assert result.returncode in (0, 1), result.stderr


def test_given_data_produces_summary_xlsx():
    with tempfile.TemporaryDirectory() as tmp:
        _run_cli("--out", tmp)
        assert glob.glob(os.path.join(tmp, "summary_*.xlsx"))


def test_given_data_reports_stuck_candidates():
    with tempfile.TemporaryDirectory() as tmp:
        result = _run_cli("--out", tmp)
    # output line: "Done. 47 rows read -> N stuck candidates."
    assert "rows read" in result.stdout
    assert "stuck candidates" in result.stdout


def test_given_data_nonzero_stuck_count():
    with tempfile.TemporaryDirectory() as tmp:
        result = _run_cli("--out", tmp)
    # extract the stuck count — must be > 0 for real data
    import re
    m = re.search(r"(\d+) stuck candidates", result.stdout)
    assert m and int(m.group(1)) > 0
