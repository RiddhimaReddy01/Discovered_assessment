from pipeline.normalizer import _parse_date, normalize


def test_parse_iso():
    assert _parse_date("2024-03-15") == "2024-03-15"


def test_parse_us():
    assert _parse_date("03/15/2024") == "2024-03-15"


def test_parse_written():
    assert _parse_date("March 15, 2024") == "2024-03-15"


def test_parse_excel_serial():
    # 45366 days after 1899-12-30 = 2024-03-15
    assert _parse_date("45366") == "2024-03-15"


def test_parse_empty():
    assert _parse_date("") is None


def test_parse_garbage():
    assert _parse_date("not a date") is None


def test_normalize_warns_on_bad_date():
    rows = [{
        "Status Date": "not a date", "Status": "New Candidate",
        "Candidate Name": "A B", "Email": "a@b.com",
        "Job Title": "Tech", "Hiring Manager": "",
    }]
    out, warnings = normalize(rows)
    assert len(warnings) == 1
    assert warnings[0].field == "Status Date"
    assert out[0]["status_date"] is None


def test_normalize_future_date_warns_but_keeps_status_date():
    rows = [{
        "Status Date": "9999-01-01", "Status": "New Candidate",
        "Candidate Name": "A B", "Email": "a@b.com",
        "Job Title": "Tech", "Hiring Manager": "",
    }]
    out, warnings = normalize(rows)
    assert any(w.message == "status date is in the future" for w in warnings)
    # kept so classifier can emit NEEDS_REVIEW (not AGE_UNKNOWN) using its run_date
    assert out[0]["status_date"] == "9999-01-01"


def test_normalize_builds_norm_keys():
    rows = [{
        "Status Date": "2024-01-01", "Status": "New Candidate",
        "Candidate Name": "  Alice  Johnson  ", "Email": "ALICE@EXAMPLE.COM",
        "Job Title": "HVAC Technician", "Hiring Manager": "Dana Wu",
    }]
    out, _ = normalize(rows)
    assert out[0]["email_norm"] == "alice@example.com"
    assert out[0]["name_norm"] == "alice johnson"
    assert out[0]["status_norm"] == "new candidate"
