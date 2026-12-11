import os
import tempfile

import yaml

from pipeline.classifier import classify
from pipeline.models import Outcome

_CFG = {
    "run_date": "2024-03-15",
    "day_limits": {"new candidate": 7, "send assessment": 7, "offer sent": 7},
    "terminal_statuses": ["rejected"],
}


def _write_cfg(tmp_dir: str) -> str:
    path = os.path.join(tmp_dir, "settings.yaml")
    with open(path, "w") as fh:
        yaml.dump(_CFG, fh)
    return path


def _row(status_norm, status_date, manager="dana wu"):
    return {
        "status_norm": status_norm, "status_date": status_date,
        "manager_norm": manager, "Status": status_norm,
        "Email": "a@b.com", "Candidate Name": "Test", "Job Title": "Tech",
    }


def test_stuck():
    with tempfile.TemporaryDirectory() as tmp:
        rows = [_row("new candidate", "2024-03-01")]  # 14 days > limit 7
        out, _ = classify(rows, _write_cfg(tmp))
        assert out[0]["outcome"] == Outcome.STUCK.value
        assert out[0]["days_stuck"] == 14


def test_not_stuck():
    with tempfile.TemporaryDirectory() as tmp:
        rows = [_row("new candidate", "2024-03-10")]  # 5 days < limit 7
        out, _ = classify(rows, _write_cfg(tmp))
        assert out[0]["outcome"] == Outcome.NOT_STUCK.value


def test_terminal_status():
    with tempfile.TemporaryDirectory() as tmp:
        rows = [_row("rejected", "2024-03-01")]
        out, _ = classify(rows, _write_cfg(tmp))
        assert out[0]["outcome"] == Outcome.FINISHED.value
        assert out[0]["days_stuck"] is None


def test_unknown_status_needs_review():
    with tempfile.TemporaryDirectory() as tmp:
        rows = [_row("some weird status", "2024-03-10")]
        out, _ = classify(rows, _write_cfg(tmp))
        assert out[0]["outcome"] == Outcome.NEEDS_REVIEW.value


def test_missing_date_age_unknown():
    with tempfile.TemporaryDirectory() as tmp:
        rows = [_row("new candidate", None)]
        out, _ = classify(rows, _write_cfg(tmp))
        assert out[0]["outcome"] == Outcome.AGE_UNKNOWN.value


def test_stuck_unassigned_when_no_manager():
    with tempfile.TemporaryDirectory() as tmp:
        rows = [_row("new candidate", "2024-03-01", manager="")]  # 14 days, no manager
        out, _ = classify(rows, _write_cfg(tmp))
        assert out[0]["outcome"] == Outcome.STUCK_UNASSIGNED.value
