import json
import os
import tempfile

from pipeline.comparator import compare


def _row(email, job, outcome="stuck"):
    return {"email_norm": email, "job_norm": job, "outcome": outcome}


def test_first_run_all_stuck_labeled_first_run():
    with tempfile.TemporaryDirectory() as tmp:
        hist = os.path.join(tmp, "history.json")
        rows = [_row("a@b.com", "tech"), _row("c@d.com", "tech")]
        out, issues, _, _ = compare(rows, hist)
        assert all(r["wow_label"] == "first run" for r in out)
        assert issues == []


def test_first_run_writes_history():
    with tempfile.TemporaryDirectory() as tmp:
        hist = os.path.join(tmp, "history.json")
        rows = [_row("a@b.com", "tech"), _row("c@d.com", "tech", outcome="not_stuck")]
        _, _, _, new_stuck_keys = compare(rows, hist)
        # only stuck rows are in new_stuck_keys; write history manually as main() would
        with open(hist, "w") as fh:
            json.dump({"stuck_keys": sorted(new_stuck_keys), "last_run": "2024-01-01 00:00"}, fh)
        data = json.loads(open(hist).read())
        assert data["stuck_keys"] == ["a@b.com|tech"]


def test_second_run_still_stuck_vs_new():
    with tempfile.TemporaryDirectory() as tmp:
        hist = os.path.join(tmp, "history.json")
        _, _, _, keys = compare([_row("a@b.com", "tech")], hist)  # first run
        with open(hist, "w") as fh:
            json.dump({"stuck_keys": sorted(keys), "last_run": "2024-01-01 00:00"}, fh)
        rows = [_row("a@b.com", "tech"), _row("z@z.com", "tech")]
        out, _, _, _ = compare(rows, hist)
        labels = {r["email_norm"]: r["wow_label"] for r in out}
        assert labels["a@b.com"] == "still stuck"
        assert labels["z@z.com"] == "new"


def test_moved_on_label():
    with tempfile.TemporaryDirectory() as tmp:
        hist = os.path.join(tmp, "history.json")
        _, _, _, keys = compare([_row("a@b.com", "tech")], hist)  # first run, a@b.com stuck
        with open(hist, "w") as fh:
            json.dump({"stuck_keys": sorted(keys), "last_run": "2024-01-01 00:00"}, fh)
        rows = [_row("a@b.com", "tech", outcome="not_stuck")]
        out, _, _, _ = compare(rows, hist)
        assert out[0]["wow_label"] == "moved on"


def test_dropped_from_export_issues():
    with tempfile.TemporaryDirectory() as tmp:
        hist = os.path.join(tmp, "history.json")
        _, _, _, keys = compare([_row("a@b.com", "tech"), _row("gone@b.com", "tech")], hist)
        with open(hist, "w") as fh:
            json.dump({"stuck_keys": sorted(keys), "last_run": "2024-01-01 00:00"}, fh)
        rows = [_row("a@b.com", "tech")]  # gone@b.com absent this run
        _, issues, _, _ = compare(rows, hist)
        assert any("gone@b.com|tech" in i.raw_value for i in issues)


def test_non_stuck_on_first_run_has_no_label():
    with tempfile.TemporaryDirectory() as tmp:
        hist = os.path.join(tmp, "history.json")
        rows = [_row("a@b.com", "tech", outcome="not_stuck")]
        out, _, _, _ = compare(rows, hist)
        assert out[0]["wow_label"] is None
