"""
Phase 2 writer tests.

Change 1 (done): _load_managers reads 'role' column.
Change 2 (pending): per-manager workbooks, issue routing, write_outputs returns dict.

Tests for Change 2 will fail with AttributeError until the helpers are implemented.
"""
import csv
import glob
import os
import tempfile

import pytest
from openpyxl import load_workbook

import pipeline.writer as _writer
from pipeline.models import DataProfile, Outcome, Warning


# ── shared fixtures ──────────────────────────────────────────────────────────

def _managers_csv(tmp_dir, rows, with_role=True):
    path = os.path.join(tmp_dir, "managers.csv")
    fieldnames = ["normalized_name", "display_name", "email"] + (["role"] if with_role else [])
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            row = {k: v for k, v in r.items() if k in fieldnames}
            w.writerow(row)
    return path


def _profile(n=1):
    return DataProfile(rows_read=n, date_min="2024-01-01", date_max="2024-03-01")


def _stuck_row(manager_norm="dana wu", email="a@b.com", job="eng"):
    return {
        "Candidate Name": "Ann Smith",
        "Email": email,
        "Job Title": job,
        "Status": "New Candidate",
        "email_norm": email,
        "job_norm": job,
        "status_norm": "new candidate",
        "manager_norm": manager_norm,
        "Hiring Manager": "Dana Wu",
        "outcome": Outcome.STUCK.value,
        "days_stuck": 14,
        "reason": "Stuck in New Candidate for 14 days",
        "next_action": "Follow up",
        "wow_label": "",
    }


def _warning(email="a@b.com", job="eng"):
    return Warning(
        row_index=0, field="Status Date", raw_value="", message="blank date",
        name="Ann Smith", email=email, job_title=job,
    )


# ── Change 1: _load_managers role column ────────────────────────────────────

def test_load_managers_reads_role_column():
    with tempfile.TemporaryDirectory() as tmp:
        path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
            {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy",
             "email": "r@e.com", "role": "office_manager"},
        ])
        mgrs = _writer._load_managers(path)
    assert mgrs["dana wu"]["role"] == "hiring_manager"
    assert mgrs["riddhima reddy"]["role"] == "office_manager"


def test_load_managers_no_role_column_defaults_to_hiring_manager(capsys):
    with tempfile.TemporaryDirectory() as tmp:
        path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu", "email": "d@e.com"},
        ], with_role=False)
        mgrs = _writer._load_managers(path)
    assert mgrs["dana wu"]["role"] == "hiring_manager"
    assert "role" in capsys.readouterr().out.lower()


def test_load_managers_blank_role_defaults_to_hiring_manager():
    with tempfile.TemporaryDirectory() as tmp:
        path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": ""},
        ])
        mgrs = _writer._load_managers(path)
    assert mgrs["dana wu"]["role"] == "hiring_manager"


def test_load_managers_missing_file_returns_empty():
    assert _writer._load_managers("/does/not/exist.csv") == {}


# ── Change 2: _write_manager_workbook ───────────────────────────────────────

def _get(name):
    fn = getattr(_writer, name, None)
    if fn is None:
        pytest.fail(f"{name} not yet implemented in writer.py")
    return fn


def test_write_manager_workbook_has_two_named_tabs():
    fn = _get("_write_manager_workbook")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn("dana wu", [_stuck_row()], [],
                  {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026", set())
        wb = load_workbook(path)
        assert "Candidate Follow-Ups" in wb.sheetnames
        assert "Data Quality Issues" in wb.sheetnames


def test_write_manager_workbook_tab2_has_headers_with_zero_issues():
    fn = _get("_write_manager_workbook")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn("dana wu", [_stuck_row()], [],
                  {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026", set())
        ws = load_workbook(path)["Data Quality Issues"]
        assert ws.cell(1, 1).value is not None, "Tab 2 must always have a header row"


def test_write_manager_workbook_filename_format():
    fn = _get("_write_manager_workbook")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn("dana wu", [_stuck_row()], [],
                  {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026", set())
        assert os.path.basename(path) == "Dana_Wu_12-12-2026.xlsx"


def test_write_manager_workbook_skip_when_no_rows_no_issues():
    fn = _get("_write_manager_workbook")
    with tempfile.TemporaryDirectory() as tmp:
        result = fn("dana wu", [], [],
                    {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026", set())
        assert result is None
        xlsx = [f for f in os.listdir(tmp) if f.endswith(".xlsx")]
        assert xlsx == [], "no file should be written when rows and issues are both empty"


def test_write_manager_workbook_still_writes_when_issues_only():
    fn = _get("_write_manager_workbook")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn("dana wu", [], [_warning()],
                  {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026", set())
        assert path is not None and os.path.exists(path)


# ── Change 2: _write_assignments_needed ─────────────────────────────────────

def test_write_assignments_needed_has_two_tabs():
    fn = _get("_write_assignments_needed")
    row = _stuck_row(manager_norm="")
    row["outcome"] = Outcome.STUCK_UNASSIGNED.value
    with tempfile.TemporaryDirectory() as tmp:
        path = fn([row], [], tmp, "12-12-2026")
        wb = load_workbook(path)
        assert "Assignment Required" in wb.sheetnames
        assert "Data Issues to Delegate" in wb.sheetnames


def test_write_assignments_needed_skip_when_empty():
    fn = _get("_write_assignments_needed")
    with tempfile.TemporaryDirectory() as tmp:
        result = fn([], [], tmp, "12-12-2026")
        assert result is None


def test_write_assignments_needed_tab2_has_headers_with_zero_issues():
    fn = _get("_write_assignments_needed")
    row = _stuck_row(manager_norm="")
    row["outcome"] = Outcome.STUCK_UNASSIGNED.value
    with tempfile.TemporaryDirectory() as tmp:
        path = fn([row], [], tmp, "12-12-2026")
        ws = load_workbook(path)["Data Issues to Delegate"]
        assert ws.cell(1, 1).value is not None


# ── Change 2: _write_changes_this_week_file ──────────────────────────────────

def test_write_changes_this_week_filename_format():
    fn = _get("_write_changes_this_week_file")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn([], [], None, tmp, "12-12-2026")
        assert os.path.basename(path) == "changes_this_week_12-12-2026.xlsx"
        assert os.path.exists(path)


# ── Change 2: write_outputs return value ────────────────────────────────────

def test_write_outputs_returns_dict_not_none():
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
        ])
        result = _writer.write_outputs(
            [_stuck_row()], [], _profile(1), managers_path, tmp,
        )
        assert isinstance(result, dict), "write_outputs must return a dict in Phase 2"


def test_write_outputs_dict_has_manager_key_with_filepath():
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
        ])
        result = _writer.write_outputs(
            [_stuck_row()], [], _profile(1), managers_path, tmp,
        )
        assert "dana wu" in result
        assert os.path.exists(result["dana wu"])


# ── Change 2: issue routing ──────────────────────────────────────────────────

def test_issue_routing_manager_issue_appears_in_manager_workbook():
    """An issue linked to a manager's row must land in that manager's Tab 2."""
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
        ])
        rows = [_stuck_row(manager_norm="dana wu")]
        result = _writer.write_outputs(
            rows, [_warning(email="a@b.com", job="eng")],
            _profile(1), managers_path, tmp,
        )
        assert isinstance(result, dict)
        wb = load_workbook(result["dana wu"])
        ws = wb["Data Quality Issues"]
        assert ws.max_row >= 2, "issue row missing from manager's Data Quality Issues tab"


def test_issue_routing_blank_manager_to_assignments_needed():
    """An issue whose row has no manager must land in assignments_needed Tab 2."""
    with tempfile.TemporaryDirectory() as tmp:
        managers_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@e.com", "role": "hiring_manager"},
        ])
        row = _stuck_row(manager_norm="")
        row["outcome"] = Outcome.STUCK_UNASSIGNED.value
        result = _writer.write_outputs(
            [row], [_warning(email="a@b.com", job="eng")],
            _profile(1), managers_path, tmp,
        )
        assert isinstance(result, dict)
        asgn_files = glob.glob(os.path.join(tmp, "unassigned_*.xlsx"))
        assert asgn_files, "unassigned_*.xlsx not created"
        ws = load_workbook(asgn_files[0])["Data Issues to Delegate"]
        assert ws.max_row >= 2, "issue row missing from Data Issues to Delegate tab"


# ── issue rendering: _issue_type / _plain_message / _what_to_do ──────────────

def _w(field="Status Date", raw="", msg="", job_title="Electrician"):
    return Warning(row_index=0, field=field, raw_value=raw, message=msg,
                   name="A", email="a@b.com", job_title=job_title)


def test_issue_type_blank_date():
    assert _writer._issue_type(_w(raw="", msg="status date is blank")) == "Missing or invalid date"


def test_issue_type_unrecognised_date():
    assert _writer._issue_type(_w(raw="99/99/99", msg="unrecognised date format")) == "Missing or invalid date"


def test_issue_type_ambiguous_date():
    assert _writer._issue_type(_w(raw="12/11/2026",
                                   msg="ambiguous date — parsed as US (MM/DD); verify if EU (DD/MM) was intended")) == "Ambiguous date"


def test_plain_message_blank_date():
    assert _writer._plain_message(_w(raw="", msg="status date is blank")) == "Status date is blank"


def test_plain_message_unrecognised():
    w = _w(raw="99/99/99", msg="unrecognised date format")
    assert _writer._plain_message(w) == 'unrecognised date format: "99/99/99"'


def test_plain_message_ambiguous():
    w = _w(raw="12/11/2026", msg="ambiguous date — parsed as US (MM/DD); verify if EU (DD/MM) was intended")
    assert "ambiguous" in _writer._plain_message(w).lower()
    assert "12/11/2026" in _writer._plain_message(w)


def test_what_to_do_blank_date():
    assert "ATS" in _writer._what_to_do(_w(raw="", msg="status date is blank"))


def test_what_to_do_ambiguous_date():
    w = _w(raw="12/11/2026", msg="ambiguous date — parsed as US (MM/DD); verify if EU (DD/MM) was intended")
    result = _writer._what_to_do(w)
    assert "verify" in result.lower() or "format" in result.lower()
    assert result != _writer._what_to_do(_w(raw="", msg="status date is blank"))


def test_data_quality_tab_shows_job_title():
    fn = _get("_write_manager_workbook")
    row = _stuck_row()
    row["Job Title"] = "Electrician"
    w = Warning(row_index=0, field="Status Date", raw_value="", message="status date is blank",
                name="Ann Smith", email="a@b.com", job_title="Electrician")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn("dana wu", [row], [w],
                  {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026", set())
        ws = load_workbook(path)["Data Quality Issues"]
        data_row = [ws.cell(2, c).value for c in range(1, 7)]
    assert data_row[2] == "Electrician", f"Job Title missing from Data Quality Issues; got {data_row}"


def test_data_quality_tab_blank_job_title_shows_dash():
    fn = _get("_write_manager_workbook")
    row = _stuck_row()
    w = Warning(row_index=0, field="Status Date", raw_value="", message="status date is blank",
                name="Ann Smith", email="a@b.com", job_title="")
    with tempfile.TemporaryDirectory() as tmp:
        path = fn("dana wu", [row], [w],
                  {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026", set())
        ws = load_workbook(path)["Data Quality Issues"]
        assert ws.cell(2, 3).value == "—"


# ── Delegation logic tests (T1–T5) ──────────────────────────────────────────

def _assignments_csv(tmp_dir, rows):
    path = os.path.join(tmp_dir, "assignments.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["email_norm", "job_norm", "manager_norm"])
        w.writeheader()
        w.writerows(rows)
    return path


def _unassigned_row(email="c@d.com", job="plumber", name="Chris Doe"):
    return {
        "Candidate Name": name,
        "Email": email,
        "Job Title": "Plumber",
        "Status": "New Candidate",
        "email_norm": email,
        "job_norm": job,
        "status_norm": "new candidate",
        "manager_norm": "",
        "Hiring Manager": "",
        "outcome": Outcome.STUCK_UNASSIGNED.value,
        "days_stuck": 20,
        "reason": "stuck",
        "next_action": "",
        "wow_label": "",
        "status_date": "",
    }


# T1a — write_outputs routes the row to Riddhima and creates her workbook
def test_T1_new_manager_gets_workbook_after_assignment():
    with tempfile.TemporaryDirectory() as tmp:
        mgr_path = _managers_csv(tmp, [
            {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy",
             "email": "r@co.com", "role": "hiring_manager"},
        ])
        asgn_path = _assignments_csv(tmp, [
            {"email_norm": "c@d.com", "job_norm": "plumber", "manager_norm": "riddhima reddy"},
        ])
        result = _writer.write_outputs(
            [_unassigned_row()], [], _profile(1), mgr_path, tmp,
            assignments_path=asgn_path,
        )
        assert "riddhima reddy" in result
        assert result["riddhima reddy"] is not None
        assert os.path.exists(result["riddhima reddy"])


# T1b — the assigned candidate actually appears in Riddhima's Follow-Ups tab
def test_T1_assigned_candidate_in_manager_workbook():
    with tempfile.TemporaryDirectory() as tmp:
        mgr_path = _managers_csv(tmp, [
            {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy",
             "email": "r@co.com", "role": "hiring_manager"},
        ])
        asgn_path = _assignments_csv(tmp, [
            {"email_norm": "c@d.com", "job_norm": "plumber", "manager_norm": "riddhima reddy"},
        ])
        result = _writer.write_outputs(
            [_unassigned_row()], [], _profile(1), mgr_path, tmp,
            assignments_path=asgn_path,
        )
        wb = load_workbook(result["riddhima reddy"])
        ws = wb["Candidate Follow-Ups"]
        names = [ws.cell(r, 1).value for r in range(2, ws.max_row + 1)]
        assert "Chris Doe" in names, f"Assigned candidate missing from Follow-Ups; got {names}"


# T1c — send_emails stages an .eml for Riddhima after assignment
def test_T1_new_manager_gets_email_after_assignment():
    from pipeline.emailer import send_emails
    with tempfile.TemporaryDirectory() as tmp:
        eml_dir = os.path.join(tmp, "emails")
        mgr_path = _managers_csv(tmp, [
            {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy",
             "email": "r@co.com", "role": "hiring_manager"},
        ])
        asgn_path = _assignments_csv(tmp, [
            {"email_norm": "c@d.com", "job_norm": "plumber", "manager_norm": "riddhima reddy"},
        ])
        result = _writer.write_outputs(
            [_unassigned_row()], [], _profile(1), mgr_path, tmp,
            assignments_path=asgn_path,
        )
        managers = _writer._load_managers(mgr_path)
        mgr_files = {k: v for k, v in result.items() if not k.startswith("_") and v}
        send_emails(mgr_files, managers, [], "13 Dec 2026", eml_dir=eml_dir)
        assert os.path.exists(os.path.join(eml_dir, "hiring_riddhima_reddy.eml"))


# T2 — candidate with blank job title (job_norm='') can be assigned
def test_T2_blank_job_title_candidate_assignable():
    with tempfile.TemporaryDirectory() as tmp:
        mgr_path = _managers_csv(tmp, [
            {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy",
             "email": "r@co.com", "role": "hiring_manager"},
        ])
        asgn_path = _assignments_csv(tmp, [
            {"email_norm": "nojob@co.com", "job_norm": "", "manager_norm": "riddhima reddy"},
        ])
        row = _unassigned_row(email="nojob@co.com", job="", name="No Job Person")
        row["Job Title"] = ""
        result = _writer.write_outputs(
            [row], [], _profile(1), mgr_path, tmp,
            assignments_path=asgn_path,
        )
        assert "riddhima reddy" in result and result["riddhima reddy"] is not None
        wb = load_workbook(result["riddhima reddy"])
        ws = wb["Candidate Follow-Ups"]
        names = [ws.cell(r, 1).value for r in range(2, ws.max_row + 1)]
        assert "No Job Person" in names, f"Blank-job candidate not in workbook; got {names}"


# T3 — assignment does not override a manager_norm already set from the source data
def test_T3_assignment_does_not_override_ats_manager():
    with tempfile.TemporaryDirectory() as tmp:
        mgr_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@co.com", "role": "hiring_manager"},
            {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy",
             "email": "r@co.com", "role": "hiring_manager"},
        ])
        asgn_path = _assignments_csv(tmp, [
            {"email_norm": "a@b.com", "job_norm": "eng", "manager_norm": "riddhima reddy"},
        ])
        row = _stuck_row(manager_norm="dana wu")  # manager already set from ATS
        result = _writer.write_outputs(
            [row], [], _profile(1), mgr_path, tmp,
            assignments_path=asgn_path,
        )
        assert "dana wu" in result and result["dana wu"] is not None
        wb = load_workbook(result["dana wu"])
        ws = wb["Candidate Follow-Ups"]
        names = [ws.cell(r, 1).value for r in range(2, ws.max_row + 1)]
        assert "Ann Smith" in names, "ATS-assigned candidate must stay with original manager"
        # Must NOT appear in Riddhima's workbook
        if result.get("riddhima reddy"):
            ws2 = load_workbook(result["riddhima reddy"])["Candidate Follow-Ups"]
            names2 = [ws2.cell(r, 1).value for r in range(2, ws2.max_row + 1)]
            assert "Ann Smith" not in names2


# T4 — duplicate key in assignments.csv → last row wins, no crash
def test_T4_duplicate_assignment_last_write_wins():
    with tempfile.TemporaryDirectory() as tmp:
        asgn_path = _assignments_csv(tmp, [
            {"email_norm": "a@b.com", "job_norm": "eng", "manager_norm": "dana wu"},
            {"email_norm": "a@b.com", "job_norm": "eng", "manager_norm": "riddhima reddy"},
        ])
        result = _writer._load_assignments(asgn_path)
        assert result[("a@b.com", "eng")] == "riddhima reddy"


# T5a — manager in assignments.csv but not in managers.csv → redirected to unassigned, no crash
def test_T5_unknown_manager_workbook_created():
    with tempfile.TemporaryDirectory() as tmp:
        mgr_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@co.com", "role": "hiring_manager"},
        ])
        asgn_path = _assignments_csv(tmp, [
            {"email_norm": "c@d.com", "job_norm": "plumber", "manager_norm": "ghost manager"},
        ])
        result = _writer.write_outputs(
            [_unassigned_row()], [], _profile(1), mgr_path, tmp,
            assignments_path=asgn_path,
        )

        # No workbook is generated for an unknown manager
        assert "ghost manager" not in result

        # Candidate appears in unassigned.csv (no silent data loss)
        unassigned_csv = os.path.join(tmp, "unassigned.csv")
        assert os.path.exists(unassigned_csv)
        with open(unassigned_csv, newline="") as fh:
            csv_rows = list(csv.DictReader(fh))
        assert any(r.get("email_norm") == "c@d.com" for r in csv_rows)

        # Candidate appears in unassigned Excel workbook
        xlsx_path = result.get("_assignments_needed")
        assert xlsx_path is not None
        assert os.path.exists(xlsx_path)
        wb = load_workbook(xlsx_path)
        ws = wb["Assignment Required"]
        emails_in_xlsx = [ws.cell(row, 2).value for row in range(2, ws.max_row + 1)]
        assert "c@d.com" in emails_in_xlsx

        # No email is addressed to an unknown manager (only known manager keys present)
        manager_keys = {k for k in result if not k.startswith("_")}
        assert "ghost manager" not in manager_keys


# Fix 1: data-issue-only candidates appear in unassigned.csv after pipeline run
def test_data_issue_only_candidate_included_in_unassigned_csv():
    """NOT_STUCK candidate with an unassigned warning appears in unassigned.csv so it can be assigned."""
    with tempfile.TemporaryDirectory() as tmp:
        mgr_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@co.com", "role": "hiring_manager"},
        ])
        # candidate is NOT_STUCK but has a warning referencing them
        row = _stuck_row(manager_norm="")
        row["outcome"] = "not_stuck"
        w = _warning(email="a@b.com", job="eng")
        _writer.write_outputs([row], [w], _profile(1), mgr_path, tmp)
        csv_path = os.path.join(tmp, "unassigned.csv")
        assert os.path.exists(csv_path), "unassigned.csv must be written"
        with open(csv_path, newline="") as fh:
            rows = list(csv.DictReader(fh))
        emails = [r["email_norm"] for r in rows]
        assert "a@b.com" in emails, f"data-issue-only candidate missing from unassigned.csv; got {emails}"


# Fix 1b: after assigning a data-issue-only candidate, warning routes to manager's workbook
def test_data_issue_only_candidate_warning_routes_after_assignment():
    """After assigning a NOT_STUCK candidate, their warning appears in the manager's Data Quality Issues tab."""
    with tempfile.TemporaryDirectory() as tmp:
        mgr_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@co.com", "role": "hiring_manager"},
        ])
        asgn_path = _assignments_csv(tmp, [
            {"email_norm": "a@b.com", "job_norm": "eng", "manager_norm": "dana wu"},
        ])
        row = _stuck_row(manager_norm="")
        row["outcome"] = "not_stuck"
        w = _warning(email="a@b.com", job="eng")
        result = _writer.write_outputs([row], [w], _profile(1), mgr_path, tmp,
                                       assignments_path=asgn_path)
        assert "dana wu" in result and result["dana wu"] is not None
        ws = load_workbook(result["dana wu"])["Data Quality Issues"]
        assert ws.max_row >= 2, "warning must appear in manager's Data Quality Issues tab"


# Fix 2: assign command only shows hiring managers, not office managers
def test_assign_excludes_office_managers(capsys):
    """Office managers must not appear as assignment targets in _cmd_assign."""
    import stuck_candidates as sc
    with tempfile.TemporaryDirectory() as tmp:
        _write_csv = lambda path, fields, rows_: [
            open(path, "w", newline="", encoding="utf-8").__exit__(None,None,None)
            or open(path, "w", newline="", encoding="utf-8")
        ]
        # write unassigned.csv
        unassigned_path = os.path.join(tmp, "unassigned.csv")
        _FIELDS = ["Candidate Name","Email","Job Title","Status","days_stuck","reason","email_norm","job_norm"]
        with open(unassigned_path, "w", newline="", encoding="utf-8") as fh:
            import csv as _csv2
            w2 = _csv2.DictWriter(fh, fieldnames=_FIELDS)
            w2.writeheader()
            w2.writerow({"Candidate Name":"Ann","Email":"a@b.com","Job Title":"Eng",
                         "Status":"New","days_stuck":"5","reason":"stuck",
                         "email_norm":"a@b.com","job_norm":"eng"})
        mgr_path = os.path.join(tmp, "mgr.csv")
        with open(mgr_path, "w", newline="", encoding="utf-8") as fh:
            import csv as _csv2
            w2 = _csv2.DictWriter(fh, fieldnames=["normalized_name","display_name","email","role"])
            w2.writeheader()
            w2.writerow({"normalized_name":"dana wu","display_name":"Dana Wu","email":"d@co.com","role":"hiring_manager"})
            w2.writerow({"normalized_name":"riddhima reddy","display_name":"Riddhima Reddy","email":"r@co.com","role":"office_manager"})
        from unittest.mock import patch
        asgn_path = os.path.join(tmp, "asgn.csv")
        with patch("builtins.input", return_value="1"):
            sc._cmd_assign(["--out", tmp, "--managers", mgr_path, "--assignments", asgn_path])
        out = capsys.readouterr().out
        assert "Riddhima Reddy" not in out, "Office manager must not appear in assignment options"
        assert "Dana Wu" in out, "Hiring manager must still appear"


# ── Formula injection prevention ─────────────────────────────────────────────

def test_formula_injection_candidate_name_prefixed():
    """Candidate name starting with '=' must be written as "'=..." to block spreadsheet injection."""
    fn = _get("_write_manager_workbook")
    row = _stuck_row()
    row["Candidate Name"] = "=SUM(A1:A10)"
    with tempfile.TemporaryDirectory() as tmp:
        path = fn("dana wu", [row], [],
                  {"display_name": "Dana Wu", "email": ""}, tmp, "12-12-2026", set())
        ws = load_workbook(path)["Candidate Follow-Ups"]
        assert ws.cell(2, 1).value == "'=SUM(A1:A10)"


# T5b — that unknown manager never gets an .eml (no email address to send to)
def test_T5_unknown_manager_no_email_staged():
    from pipeline.emailer import send_emails
    with tempfile.TemporaryDirectory() as tmp:
        eml_dir = os.path.join(tmp, "emails")
        mgr_path = _managers_csv(tmp, [
            {"normalized_name": "dana wu", "display_name": "Dana Wu",
             "email": "d@co.com", "role": "hiring_manager"},
        ])
        asgn_path = _assignments_csv(tmp, [
            {"email_norm": "c@d.com", "job_norm": "plumber", "manager_norm": "ghost manager"},
        ])
        result = _writer.write_outputs(
            [_unassigned_row()], [], _profile(1), mgr_path, tmp,
            assignments_path=asgn_path,
        )
        managers = _writer._load_managers(mgr_path)
        mgr_files = {k: v for k, v in result.items() if not k.startswith("_") and v}
        send_emails(mgr_files, managers, [], "13 Dec 2026", eml_dir=eml_dir)
        staged = os.listdir(eml_dir) if os.path.exists(eml_dir) else []
        ghost_emls = [f for f in staged if "ghost" in f]
        assert ghost_emls == [], f"No .eml should be staged for unknown manager; got {ghost_emls}"
