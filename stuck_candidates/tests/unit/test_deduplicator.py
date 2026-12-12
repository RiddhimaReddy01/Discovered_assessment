from pipeline.deduplicator import deduplicate


def _row(email, job, date, status="new candidate"):
    return {
        "email_norm": email, "job_norm": job,
        "status_date": date, "status_norm": status,
        "Candidate Name": "Test", "Email": email, "Job Title": job, "Status": status,
    }


def test_no_duplicates_pass_through():
    rows = [_row("a@b.com", "tech", "2024-01-01"), _row("c@d.com", "tech", "2024-01-02")]
    out, conflicts = deduplicate(rows)
    assert len(out) == 2
    assert conflicts == []


def test_keeps_latest_date():
    rows = [_row("a@b.com", "tech", "2024-01-01"), _row("a@b.com", "tech", "2024-03-01")]
    out, conflicts = deduplicate(rows)
    assert len(out) == 1
    assert out[0]["status_date"] == "2024-03-01"
    assert len(conflicts) == 1


def test_multi_job_passes_through():
    rows = [_row("a@b.com", "tech", "2024-01-01"), _row("a@b.com", "manager", "2024-01-01")]
    out, conflicts = deduplicate(rows)
    assert len(out) == 2
    assert conflicts == []


def test_backward_move_flagged():
    # latest date has earlier stage (new candidate) vs older date had later stage (offer sent)
    rows = [
        _row("a@b.com", "tech", "2024-03-01", "new candidate"),   # latest date, earlier stage
        _row("a@b.com", "tech", "2024-01-01", "offer sent"),       # older date, later stage
    ]
    out, conflicts = deduplicate(rows)
    assert out[0].get("backward_move") is True
    assert "backward move" in conflicts[0].reason


def test_anonymous_rows_not_merged():
    # blank email + blank name — two distinct candidates that happen to share a job
    rows = [
        {**_row("", "tech", "2024-03-01"), "name_norm": ""},
        {**_row("", "tech", "2024-03-02"), "name_norm": ""},
    ]
    out, conflicts = deduplicate(rows)
    assert len(out) == 2, "anonymous rows must not be merged"
    assert conflicts == []


def test_three_rows_two_conflicts():
    rows = [
        _row("a@b.com", "tech", "2024-01-01"),
        _row("a@b.com", "tech", "2024-02-01"),
        _row("a@b.com", "tech", "2024-03-01"),
    ]
    out, conflicts = deduplicate(rows)
    assert len(out) == 1
    assert len(conflicts) == 2
    assert out[0]["status_date"] == "2024-03-01"
