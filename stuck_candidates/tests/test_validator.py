import pytest
from pipeline.validator import validate


def test_missing_required_column_stops():
    # Email column absent → hard stop
    headers = ["Candidate Name", "Job Title", "Status", "Status Date", "Hiring Manager"]
    with pytest.raises(SystemExit):
        validate(headers, iter([]))


def test_empty_file_stops():
    headers = ["Candidate Name", "Email", "Job Title", "Status", "Status Date", "Hiring Manager"]
    with pytest.raises(SystemExit):
        validate(headers, iter([]))


def test_extra_columns_warned_rows_returned():
    headers = ["Candidate Name", "Email", "Job Title", "Status", "Status Date", "Hiring Manager", "Source"]
    row = {h: "x" for h in headers}
    rows, issues = validate(headers, iter([row]))
    assert len(rows) == 1
    assert len(issues) == 1
    assert "Source" in issues[0].message


def test_valid_input_no_issues():
    headers = ["Candidate Name", "Email", "Job Title", "Status", "Status Date", "Hiring Manager"]
    row = {h: "x" for h in headers}
    rows, issues = validate(headers, iter([row]))
    assert len(rows) == 1
    assert issues == []
