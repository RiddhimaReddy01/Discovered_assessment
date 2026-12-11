from pipeline.profiler import profile


def _row(status, manager, date):
    return {"Status": status, "Hiring Manager": manager, "Status Date": date}


def test_rows_read_count():
    rows = [_row("New Candidate", "Dana Wu", "2024-01-01")] * 3
    p = profile(rows)
    assert p.rows_read == 3


def test_status_and_manager_counts():
    rows = [
        _row("New Candidate", "Dana Wu", "2024-01-01"),
        _row("New Candidate", "Mike Torres", "2024-01-02"),
        _row("Offer Sent", "Dana Wu", "2024-01-03"),
    ]
    p = profile(rows)
    assert p.status_counts == {"New Candidate": 2, "Offer Sent": 1}
    assert p.manager_counts == {"Dana Wu": 2, "Mike Torres": 1}


def test_date_range():
    rows = [
        {**_row("New Candidate", "Dana Wu", "2024-03-01"), "status_date": "2024-03-01"},
        {**_row("New Candidate", "Dana Wu", "2024-01-15"), "status_date": "2024-01-15"},
        {**_row("New Candidate", "Dana Wu", "2024-06-20"), "status_date": "2024-06-20"},
    ]
    p = profile(rows)
    assert p.date_min == "2024-01-15"
    assert p.date_max == "2024-06-20"


def test_messy_values_recorded_as_is():
    # profiler runs before normalization — raw/messy values must survive
    rows = [_row("NEW CANDIDATE ", "  dana wu", "03/15/2024")]
    p = profile(rows)
    assert "NEW CANDIDATE" in p.status_counts
    assert "dana wu" in p.manager_counts
