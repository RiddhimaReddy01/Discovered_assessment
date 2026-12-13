"""
Adversarial Data Integrity Tests
Category: Data Integrity
Run: cd stuck_candidates && python -m pytest tests/test_adversarial_data_integrity.py -v
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from pipeline.normalizer import normalize
from pipeline.deduplicator import deduplicate
from pipeline.classifier import classify
from pipeline.writer import write_outputs
from pipeline.models import DataProfile


# ── shared fixtures ──────────────────────────────────────────────────────────

def _make_tmpdir():
    return tempfile.mkdtemp()


def _write_managers(tmp_dir):
    path = os.path.join(tmp_dir, "managers.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        fh.write("normalized_name,display_name,email,role\n")
        fh.write("alice smith,Alice Smith,alice@co.com,hiring_manager\n")
    return path


def _write_settings(tmp_dir):
    path = os.path.join(tmp_dir, "settings.yaml")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("day_limits:\n")
        fh.write("  new candidate: 3\n")
        fh.write("  send assessment: 5\n")
        fh.write("terminal_statuses:\n")
        fh.write("  - hired\n")
        fh.write("  - rejected\n")
    return path


def _run_pipeline(raw_rows, tmp_dir):
    """normalize → deduplicate → classify → write_outputs"""
    managers_path = _write_managers(tmp_dir)
    settings_path = _write_settings(tmp_dir)
    out_dir = os.path.join(tmp_dir, "output")

    rows, warnings = normalize(raw_rows)
    rows, conflicts = deduplicate(rows)
    rows, clf_warnings = classify(rows, settings_path)
    all_issues = warnings + conflicts + clf_warnings

    profile = DataProfile(rows_read=len(raw_rows))
    write_outputs(rows, all_issues, profile, managers_path, out_dir)
    return rows, all_issues


# ── T1: Formula injection ────────────────────────────────────────────────────

def test_formula_injection_cells_sanitized():
    """
    Cells starting with =, +, -, @, \\t, \\r must be prefixed with a single quote
    so Excel/LibreOffice does not interpret them as formulas.
    """
    import openpyxl

    tmp = _make_tmpdir()
    raw = [{
        "Candidate Name": '=HYPERLINK("http://evil.com","click")',
        "Email": "evil@test.com",
        "Job Title": '=CMD|"/C calc"!A1',
        "Status": "new candidate",
        "Status Date": "2026-12-01",
        "Hiring Manager": "Alice Smith",
    }]
    rows, _ = _run_pipeline(raw, tmp)

    out_dir = os.path.join(tmp, "output")
    import glob as _glob
    summary_files = _glob.glob(os.path.join(out_dir, "summary_*.xlsx"))
    assert summary_files, "summary_*.xlsx not created"

    wb = openpyxl.load_workbook(summary_files[0])
    # Check all sheets for cells that look like formulas
    injection_chars = ("=", "+", "-", "@", "\t", "\r")
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith(injection_chars):
                    # Header row values like "Candidate Name" etc are fine — they don't start with injection chars
                    # This catches actual data cells
                    assert False, (
                        f"Potential formula injection in sheet={ws.title!r} "
                        f"cell={cell.coordinate}: {cell.value!r}"
                    )


# ── T2: Missing email ────────────────────────────────────────────────────────

def test_missing_email_survives_pipeline():
    """Row with blank Email but present name: no crash, lands in unassigned."""
    tmp = _make_tmpdir()
    raw = [{
        "Candidate Name": "Jane Doe",
        "Email": "",
        "Job Title": "Engineer",
        "Status": "new candidate",
        "Status Date": "2026-12-01",
        "Hiring Manager": "",
    }]
    rows, issues = _run_pipeline(raw, tmp)
    # Must not crash; row must be present
    assert len(rows) == 1


def test_missing_email_no_manager():
    """Blank email → no manager assigned → outcome is stuck_unassigned."""
    tmp = _make_tmpdir()
    raw = [{
        "Candidate Name": "Jane Doe",
        "Email": "",
        "Job Title": "Engineer",
        "Status": "new candidate",
        "Status Date": "2026-11-01",   # old enough to be stuck
        "Hiring Manager": "",
    }]
    rows, _ = _run_pipeline(raw, tmp)
    assert rows[0]["outcome"] == "stuck_unassigned", f"expected stuck_unassigned, got {rows[0]['outcome']}"


def test_blank_email_and_name_no_crash():
    """Both email and name blank: pipeline must not crash."""
    tmp = _make_tmpdir()
    raw = [{
        "Candidate Name": "",
        "Email": "",
        "Job Title": "Engineer",
        "Status": "new candidate",
        "Status Date": "2026-12-01",
        "Hiring Manager": "",
    }]
    # Should not raise
    rows, issues = _run_pipeline(raw, tmp)
    assert len(rows) == 1


# ── T3: Same email, different jobs ──────────────────────────────────────────

def test_same_email_different_jobs_not_merged():
    """Two rows with same email but different job titles must both pass through."""
    tmp = _make_tmpdir()
    raw = [
        {
            "Candidate Name": "Bob Brown",
            "Email": "bob@test.com",
            "Job Title": "Engineer",
            "Status": "new candidate",
            "Status Date": "2026-12-01",
            "Hiring Manager": "",
        },
        {
            "Candidate Name": "Bob Brown",
            "Email": "bob@test.com",
            "Job Title": "Designer",
            "Status": "send assessment",
            "Status Date": "2026-12-01",
            "Hiring Manager": "",
        },
    ]
    rows, _ = _run_pipeline(raw, tmp)
    job_titles = {r.get("Job Title") for r in rows}
    assert "Engineer" in job_titles, "Engineer job missing after dedup"
    assert "Designer" in job_titles, "Designer job missing after dedup"
    assert len(rows) == 2, f"expected 2 rows, got {len(rows)}"


# ── T4: Duplicate names, different emails ────────────────────────────────────

def test_duplicate_names_different_emails_not_merged():
    """Two 'John Smith' rows with different emails must NOT be deduplicated."""
    tmp = _make_tmpdir()
    raw = [
        {
            "Candidate Name": "John Smith",
            "Email": "john1@test.com",
            "Job Title": "Analyst",
            "Status": "new candidate",
            "Status Date": "2026-12-01",
            "Hiring Manager": "",
        },
        {
            "Candidate Name": "John Smith",
            "Email": "john2@test.com",
            "Job Title": "Analyst",
            "Status": "new candidate",
            "Status Date": "2026-12-01",
            "Hiring Manager": "",
        },
    ]
    rows, _ = _run_pipeline(raw, tmp)
    emails = {r.get("Email") for r in rows}
    assert "john1@test.com" in emails, "john1 merged away"
    assert "john2@test.com" in emails, "john2 merged away"
    assert len(rows) == 2, f"name-only dedup fired: got {len(rows)} rows"


# ── T5: Whitespace and capitalisation in Hiring Manager ──────────────────────

def test_manager_whitespace_routes_correctly():
    """'  alice smith  ' in ATS must route to alice's workbook."""
    tmp = _make_tmpdir()
    raw = [{
        "Candidate Name": "Carol White",
        "Email": "carol@test.com",
        "Job Title": "Manager",
        "Status": "new candidate",
        "Status Date": "2026-11-01",   # old, will be stuck
        "Hiring Manager": "  alice smith  ",
    }]
    rows, _ = _run_pipeline(raw, tmp)
    assert rows[0]["manager_norm"] == "alice smith", (
        f"whitespace not trimmed: {rows[0]['manager_norm']!r}"
    )
    assert rows[0]["outcome"] == "stuck", (
        f"expected stuck (assigned), got {rows[0]['outcome']!r}"
    )
    # manager workbook must exist
    out_dir = os.path.join(tmp, "output")
    files = os.listdir(out_dir)
    assert any("Alice_Smith" in f for f in files), (
        f"No Alice_Smith workbook found in {files}"
    )


# ── T6: Special characters in name ──────────────────────────────────────────

def test_special_characters_in_name_no_crash():
    """O'Brien, Siobhán must round-trip through normalizer and writer without crash."""
    tmp = _make_tmpdir()
    raw = [{
        "Candidate Name": "O'Brien, Siobhán",
        "Email": "siobhan@test.com",
        "Job Title": "Analyst",
        "Status": "new candidate",
        "Status Date": "2026-12-01",
        "Hiring Manager": "",
    }]
    # Must not raise
    rows, issues = _run_pipeline(raw, tmp)
    assert len(rows) == 1
    assert rows[0].get("Candidate Name") == "O'Brien, Siobhán"


# ── T7: Future date ─────────────────────────────────────────────────────────

def test_future_date_needs_review():
    """Status Date in the future must produce needs_review with reason mentioning 'future'."""
    tmp = _make_tmpdir()
    raw = [{
        "Candidate Name": "Future Person",
        "Email": "future@test.com",
        "Job Title": "Engineer",
        "Status": "new candidate",
        "Status Date": "2099-01-01",
        "Hiring Manager": "",
    }]
    rows, _ = _run_pipeline(raw, tmp)
    r = rows[0]
    assert r["outcome"] == "needs_review", f"expected needs_review, got {r['outcome']!r}"
    assert "future" in r.get("reason", "").lower(), (
        f"reason does not mention 'future': {r.get('reason')!r}"
    )


# ── T8: Unknown status ──────────────────────────────────────────────────────

def test_unknown_status_needs_review():
    """Status 'Waiting for Moon' must produce needs_review."""
    tmp = _make_tmpdir()
    raw = [{
        "Candidate Name": "Moon Watcher",
        "Email": "moon@test.com",
        "Job Title": "Engineer",
        "Status": "Waiting for Moon",
        "Status Date": "2026-12-01",
        "Hiring Manager": "",
    }]
    rows, _ = _run_pipeline(raw, tmp)
    r = rows[0]
    assert r["outcome"] == "needs_review", f"expected needs_review, got {r['outcome']!r}"
