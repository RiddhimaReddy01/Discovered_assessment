"""§7 row accounting invariant: rows_read == sum of all outcome buckets + merged_duplicates."""
import os
import tempfile

import yaml

from pipeline.classifier import classify
from pipeline.deduplicator import deduplicate
from pipeline.models import Outcome
from pipeline.normalizer import normalize

_CFG = {
    "run_date": "2024-03-15",
    "day_limits": {"new candidate": 7, "send assessment": 7, "offer sent": 7},
    "terminal_statuses": ["rejected"],
}

_REQUIRED = {"Status Date": "", "Status": "", "Candidate Name": "Test", "Email": "", "Job Title": "", "Hiring Manager": ""}


def _row(email, job, status, date, manager="dana wu"):
    return {**_REQUIRED, "Email": email, "Job Title": job, "Status": status, "Status Date": date, "Hiring Manager": manager}


def _run(raw_rows, tmp_dir):
    cfg_path = os.path.join(tmp_dir, "settings.yaml")
    with open(cfg_path, "w") as fh:
        yaml.dump(_CFG, fh)
    rows, _ = normalize(raw_rows)
    rows, conflicts = deduplicate(rows)
    merged_duplicates = len(conflicts)
    rows, _ = classify(rows, cfg_path)
    return rows, merged_duplicates


def _assert_invariant(rows, rows_read, merged_duplicates):
    counts = {o: 0 for o in Outcome}
    for row in rows:
        counts[Outcome(row["outcome"])] += 1
    total = sum(counts.values()) + merged_duplicates
    assert total == rows_read, (
        f"invariant broken: read={rows_read} accounted={total} "
        f"counts={dict(counts)} merged={merged_duplicates}"
    )


def test_invariant_mixed_outcomes():
    raw = [
        _row("a@b.com", "tech", "New Candidate", "2024-03-01"),           # stuck (14d > 7)
        _row("b@b.com", "tech", "New Candidate", "2024-03-10"),           # not_stuck (5d)
        _row("c@b.com", "tech", "Rejected", "2024-03-01"),                # finished
        _row("d@b.com", "tech", "Some Weird Status", "2024-03-10"),       # needs_review
        _row("e@b.com", "tech", "New Candidate", ""),                     # age_unknown
        _row("f@b.com", "tech", "New Candidate", "2024-03-01", manager=""),  # stuck_unassigned
    ]
    with tempfile.TemporaryDirectory() as tmp:
        rows, merged = _run(raw, tmp)
    _assert_invariant(rows, len(raw), merged)


def test_invariant_with_duplicates():
    raw = [
        _row("a@b.com", "tech", "New Candidate", "2024-03-01"),
        _row("a@b.com", "tech", "New Candidate", "2024-03-05"),  # duplicate — will be merged
        _row("b@b.com", "tech", "Rejected", "2024-03-01"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        rows, merged = _run(raw, tmp)
    _assert_invariant(rows, len(raw), merged)
