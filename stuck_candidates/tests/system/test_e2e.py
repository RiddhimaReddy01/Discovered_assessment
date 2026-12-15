"""
13 E2E scenarios for the stuck_candidates CLI.
Uses --eml-dir to capture emails as .eml files instead of sending via SMTP.
"""
import csv
import email as email_lib
import glob
import json
import os
import subprocess
import sys
import tempfile
import datetime
from pathlib import Path

from openpyxl import load_workbook

HERE = Path(__file__).parent.parent.parent  # stuck_candidates/
SAMPLE_CSV = HERE / "data" / "exercise_sample.csv"
SETTINGS = HERE / "config" / "settings.yaml"

HEADERS = ["Candidate Name", "Email", "Job Title", "Hiring Manager", "Status", "Status Date"]


def _run(csv_path, tmp_dir, extra_args=(), env=None):
    """Run the CLI as a subprocess from stuck_candidates/. Returns CompletedProcess."""
    merged_env = {**os.environ, **(env or {})}
    # Clear SMTP vars so no live email is attempted (empty string is falsy to the SMTP check;
    # load_dotenv(override=False) won't re-add them because they're already present in env)
    for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASS", "SMTP_FROM"):
        merged_env[k] = ""
    merged_env.update(env or {})
    return subprocess.run(
        [sys.executable, str(HERE / "stuck_candidates.py"), str(csv_path), *extra_args],
        capture_output=True, text=True, cwd=str(HERE), env=merged_env,
    )


def _make_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=HEADERS)
        w.writeheader()
        w.writerows(rows)


def _make_managers(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["normalized_name", "display_name", "email", "role"])
        w.writeheader()
        w.writerows(rows)


def _old_date(days=10):
    return (datetime.date.today() - datetime.timedelta(days=days)).strftime("%Y-%m-%d")


def _today():
    return datetime.date.today().strftime("%Y-%m-%d")


def _parse_eml(path):
    """Return parsed email.message.Message from a .eml file."""
    with open(path, "rb") as fh:
        return email_lib.message_from_bytes(fh.read())


def _attachments(msg):
    """Return list of (filename, bytes) for all attachments in a parsed email."""
    result = []
    for part in msg.walk():
        cd = part.get_content_disposition()
        if cd and "attachment" in cd:
            result.append((part.get_filename(), part.get_payload(decode=True)))
    return result


FOUR_MANAGERS = [
    {"normalized_name": "dana wu", "display_name": "Dana Wu", "email": "dana@test.com", "role": "hiring_manager"},
    {"normalized_name": "mike torres", "display_name": "Mike Torres", "email": "mike@test.com", "role": "hiring_manager"},
    {"normalized_name": "jan smith", "display_name": "Jan Smith", "email": "jan@test.com", "role": "hiring_manager"},
    {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy", "email": "riddhima@test.com", "role": "office_manager"},
]


# ── E2E-01: Normal weekly run ────────────────────────────────────────────────

def test_e2e_01_normal_weekly_run():
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "out")
        eml_dir = os.path.join(tmp, "eml")
        mgr_csv = os.path.join(tmp, "managers.csv")
        hist = os.path.join(tmp, "history.json")
        _make_managers(mgr_csv, FOUR_MANAGERS)
        result = _run(SAMPLE_CSV, tmp, [
            "--out", out, "--managers", mgr_csv, "--config", str(SETTINGS),
            "--history", hist, "--eml-dir", eml_dir
        ])
        assert result.returncode in (0, 1), f"returncode={result.returncode}\nstdout={result.stdout}\nstderr={result.stderr}"
        assert "Done." in result.stdout
        assert "rows read" in result.stdout
        assert glob.glob(os.path.join(out, "summary_*.xlsx"))

        mgr_files = (
            glob.glob(os.path.join(out, "Dana_Wu_*.xlsx")) +
            glob.glob(os.path.join(out, "Mike_Torres_*.xlsx")) +
            glob.glob(os.path.join(out, "Jan_Smith_*.xlsx"))
        )
        assert len(mgr_files) >= 1, f"No per-manager workbook found in {out}; files: {os.listdir(out)}"

        ctw = glob.glob(os.path.join(out, "changes_this_week_*.xlsx"))
        assert len(ctw) >= 1, "No changes_this_week_*.xlsx found"

        emls = glob.glob(os.path.join(eml_dir, "*.eml"))
        assert len(emls) >= 1, f"No .eml files in {eml_dir}"

        for eml_path in glob.glob(os.path.join(eml_dir, "hiring_*.eml")):
            msg = _parse_eml(eml_path)
            assert msg["To"], f"Empty To: in {eml_path}"
            atts = _attachments(msg)
            assert len(atts) == 1, f"Expected 1 attachment in {eml_path}, got {len(atts)}"
            assert atts[0][0].endswith(".xlsx"), f"Attachment not .xlsx: {atts[0][0]}"

        om_eml = os.path.join(eml_dir, "office_manager.eml")
        if os.path.exists(om_eml):
            msg = _parse_eml(om_eml)
            assert msg["To"], "Empty To: in office_manager.eml"
            assert len(_attachments(msg)) >= 1, "office_manager.eml has no attachments"


# ── E2E-02: Missing manager ──────────────────────────────────────────────────

def test_e2e_02_missing_manager():
    rows = [{"Candidate Name": "Jo Brown", "Email": "jo@test.com", "Job Title": "Eng",
             "Hiring Manager": "Mike Torres", "Status": "New Candidate",
             "Status Date": _old_date(10)}]
    managers = [
        {"normalized_name": "dana wu", "display_name": "Dana Wu", "email": "dana@test.com", "role": "hiring_manager"},
        {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy", "email": "riddhima@test.com", "role": "office_manager"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = os.path.join(tmp, "data.csv")
        mgr_csv = os.path.join(tmp, "managers.csv")
        out = os.path.join(tmp, "out")
        hist = os.path.join(tmp, "history.json")
        _make_csv(csv_path, rows)
        _make_managers(mgr_csv, managers)
        result = _run(csv_path, tmp, [
            "--out", out, "--managers", mgr_csv, "--config", str(SETTINGS), "--history", hist
        ])
        assert result.returncode in (0, 1), f"returncode={result.returncode}\nstderr={result.stderr}"
        assert glob.glob(os.path.join(out, "summary_*.xlsx"))
        # Mike Torres is not in managers.csv, so the candidate must be escalated to the office manager.
        asgn_files = glob.glob(os.path.join(out, "unassigned_*.xlsx"))
        assert asgn_files, "unassigned_*.xlsx not found — missing-manager candidate was not escalated"
        wb = load_workbook(asgn_files[0])
        assert "Assignment Required" in wb.sheetnames
        ws = wb["Assignment Required"]
        names = [ws.cell(r, 1).value for r in range(2, ws.max_row + 1)]
        assert "Jo Brown" in names, f"Jo Brown not in Assignment Required tab; names: {names}"
        # No separate Mike_Torres workbook should be created (manager not in directory)
        assert not glob.glob(os.path.join(out, "Mike_Torres_*.xlsx")), \
            "Mike_Torres_*.xlsx should not exist when manager is not in managers.csv"


# ── E2E-03: Known manager, blank Status Date ─────────────────────────────────

def test_e2e_03_known_manager_unclear_data():
    rows = [{"Candidate Name": "Ann Smith", "Email": "ann@test.com", "Job Title": "Eng",
             "Hiring Manager": "Dana Wu", "Status": "New Candidate", "Status Date": ""}]
    managers = [
        {"normalized_name": "dana wu", "display_name": "Dana Wu", "email": "dana@test.com", "role": "hiring_manager"},
        {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy", "email": "riddhima@test.com", "role": "office_manager"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = os.path.join(tmp, "data.csv")
        mgr_csv = os.path.join(tmp, "managers.csv")
        out = os.path.join(tmp, "out")
        hist = os.path.join(tmp, "history.json")
        _make_csv(csv_path, rows)
        _make_managers(mgr_csv, managers)
        result = _run(csv_path, tmp, [
            "--out", out, "--managers", mgr_csv, "--config", str(SETTINGS), "--history", hist
        ])
        assert result.returncode in (0, 1), f"returncode={result.returncode}\nstderr={result.stderr}"
        dana_files = glob.glob(os.path.join(out, "Dana_Wu_*.xlsx"))
        assert len(dana_files) >= 1, f"No Dana_Wu_*.xlsx in {out}; files: {os.listdir(out)}"
        wb = load_workbook(dana_files[0])
        assert "Data Quality Issues" in wb.sheetnames
        ws = wb["Data Quality Issues"]
        assert ws.max_row >= 2, f"Data Quality Issues tab has only {ws.max_row} row(s)"
        assert not glob.glob(os.path.join(out, "unassigned_*.xlsx")), \
            "unassigned_*.xlsx should not exist when manager is known"


# ── E2E-04: Unknown manager, blank Status Date ───────────────────────────────

def test_e2e_04_unknown_manager_unclear_data():
    rows = [{"Candidate Name": "Ann Smith", "Email": "ann@test.com", "Job Title": "Eng",
             "Hiring Manager": "", "Status": "New Candidate", "Status Date": ""}]
    managers = [
        {"normalized_name": "dana wu", "display_name": "Dana Wu", "email": "dana@test.com", "role": "hiring_manager"},
        {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy", "email": "riddhima@test.com", "role": "office_manager"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = os.path.join(tmp, "data.csv")
        mgr_csv = os.path.join(tmp, "managers.csv")
        out = os.path.join(tmp, "out")
        hist = os.path.join(tmp, "history.json")
        _make_csv(csv_path, rows)
        _make_managers(mgr_csv, managers)
        result = _run(csv_path, tmp, [
            "--out", out, "--managers", mgr_csv, "--config", str(SETTINGS), "--history", hist
        ])
        assert result.returncode in (0, 1), f"returncode={result.returncode}\nstderr={result.stderr}"
        asgn_files = glob.glob(os.path.join(out, "unassigned_*.xlsx"))
        assert asgn_files, f"unassigned_*.xlsx not found; files: {os.listdir(out)}"
        wb = load_workbook(asgn_files[0])
        assert "Data Issues to Delegate" in wb.sheetnames
        ws = wb["Data Issues to Delegate"]
        assert ws.max_row >= 2, f"Data Issues to Delegate tab has only {ws.max_row} row(s)"
        assert len(glob.glob(os.path.join(out, "Dana_Wu_*.xlsx"))) == 0


# ── E2E-05: No stuck candidates ──────────────────────────────────────────────

def test_e2e_05_no_stuck_candidates():
    rows = [
        {"Candidate Name": "Ann Smith", "Email": "ann@test.com", "Job Title": "Eng",
         "Hiring Manager": "Dana Wu", "Status": "New Candidate", "Status Date": _today()},
        {"Candidate Name": "Bob Jones", "Email": "bob@test.com", "Job Title": "Eng",
         "Hiring Manager": "Mike Torres", "Status": "New Candidate", "Status Date": _today()},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = os.path.join(tmp, "data.csv")
        mgr_csv = os.path.join(tmp, "managers.csv")
        out = os.path.join(tmp, "out")
        hist = os.path.join(tmp, "history.json")
        eml_dir = os.path.join(tmp, "eml")
        _make_csv(csv_path, rows)
        _make_managers(mgr_csv, FOUR_MANAGERS)
        result = _run(csv_path, tmp, [
            "--out", out, "--managers", mgr_csv, "--config", str(SETTINGS),
            "--history", hist, "--eml-dir", eml_dir
        ])
        assert result.returncode in (0, 1), f"returncode={result.returncode}\nstderr={result.stderr}"
        assert "0 stuck candidates" in result.stdout, f"stdout: {result.stdout}"
        assert len(glob.glob(os.path.join(out, "Dana_Wu_*.xlsx"))) == 0
        assert len(glob.glob(os.path.join(out, "Mike_Torres_*.xlsx"))) == 0
        assert len(glob.glob(os.path.join(out, "Jan_Smith_*.xlsx"))) == 0
        assert glob.glob(os.path.join(out, "summary_*.xlsx"))
        assert not glob.glob(os.path.join(out, "unassigned_*.xlsx"))
        assert len(glob.glob(os.path.join(eml_dir, "hiring_*.eml"))) == 0


# ── E2E-06: No office manager configured ─────────────────────────────────────

def test_e2e_06_no_office_manager_configured():
    managers_no_om = [
        {"normalized_name": "dana wu", "display_name": "Dana Wu", "email": "dana@test.com", "role": "hiring_manager"},
        {"normalized_name": "mike torres", "display_name": "Mike Torres", "email": "mike@test.com", "role": "hiring_manager"},
        {"normalized_name": "jan smith", "display_name": "Jan Smith", "email": "jan@test.com", "role": "hiring_manager"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        mgr_csv = os.path.join(tmp, "managers.csv")
        out = os.path.join(tmp, "out")
        hist = os.path.join(tmp, "history.json")
        eml_dir = os.path.join(tmp, "eml")
        _make_managers(mgr_csv, managers_no_om)
        result = _run(SAMPLE_CSV, tmp, [
            "--out", out, "--managers", mgr_csv, "--config", str(SETTINGS),
            "--history", hist, "--eml-dir", eml_dir
        ])
        assert result.returncode in (0, 1), f"returncode={result.returncode}\nstderr={result.stderr}"
        assert "office_manager" in result.stdout.lower() or "office manager" in result.stdout.lower(), \
            f"Expected office_manager warning; stdout: {result.stdout}"
        assert len(glob.glob(os.path.join(eml_dir, "hiring_*.eml"))) >= 1
        assert not os.path.exists(os.path.join(eml_dir, "office_manager.eml"))


# ── E2E-07: All candidates unassigned ────────────────────────────────────────

def test_e2e_07_all_candidates_unassigned():
    rows = [
        {"Candidate Name": "Ann Smith", "Email": "ann@test.com", "Job Title": "Eng",
         "Hiring Manager": "", "Status": "New Candidate", "Status Date": _old_date(10)},
        {"Candidate Name": "Bob Jones", "Email": "bob@test.com", "Job Title": "Eng",
         "Hiring Manager": "", "Status": "New Candidate", "Status Date": _old_date(10)},
    ]
    managers = [
        {"normalized_name": "dana wu", "display_name": "Dana Wu", "email": "dana@test.com", "role": "hiring_manager"},
        {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy", "email": "riddhima@test.com", "role": "office_manager"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = os.path.join(tmp, "data.csv")
        mgr_csv = os.path.join(tmp, "managers.csv")
        out = os.path.join(tmp, "out")
        hist = os.path.join(tmp, "history.json")
        eml_dir = os.path.join(tmp, "eml")
        _make_csv(csv_path, rows)
        _make_managers(mgr_csv, managers)
        result = _run(csv_path, tmp, [
            "--out", out, "--managers", mgr_csv, "--config", str(SETTINGS),
            "--history", hist, "--eml-dir", eml_dir
        ])
        assert result.returncode in (0, 1), f"returncode={result.returncode}\nstderr={result.stderr}"
        asgn_files = glob.glob(os.path.join(out, "unassigned_*.xlsx"))
        assert asgn_files, f"unassigned_*.xlsx not found; files: {os.listdir(out)}"
        wb = load_workbook(asgn_files[0])
        assert "Assignment Required" in wb.sheetnames
        ws = wb["Assignment Required"]
        assert ws.max_row >= 3, f"Assignment Required has {ws.max_row} rows, expected >= 3"
        assert len(glob.glob(os.path.join(out, "Dana_Wu_*.xlsx"))) == 0
        assert len(glob.glob(os.path.join(eml_dir, "hiring_*.eml"))) == 0
        om_eml = os.path.join(eml_dir, "office_manager.eml")
        assert os.path.exists(om_eml), f"office_manager.eml not found"
        atts = _attachments(_parse_eml(om_eml))
        assert len(atts) >= 1, "office_manager.eml has no attachments"
        att_names = [a[0] for a in atts]
        assert any(n and ("unassigned" in n or "changes_this_week" in n) for n in att_names), \
            f"Unexpected attachment names: {att_names}"


# ── E2E-08: Empty export ─────────────────────────────────────────────────────

def test_e2e_08_empty_export():
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = os.path.join(tmp, "empty.csv")
        out = os.path.join(tmp, "out")
        hist = os.path.join(tmp, "history.json")
        with open(csv_path, "w", encoding="utf-8") as fh:
            fh.write(",".join(HEADERS) + "\n")
        result = _run(csv_path, tmp, [
            "--out", out, "--config", str(SETTINGS), "--history", hist
        ])
        assert result.returncode != 0, \
            f"Expected non-zero exit for empty CSV; got {result.returncode}\nstdout={result.stdout}"
        assert (result.stdout + result.stderr).strip(), "Expected some error output for empty CSV"


# ── E2E-09: Second weekly run with history ───────────────────────────────────

def test_e2e_09_second_weekly_run_with_history():
    rows1 = [{"Candidate Name": "Ann Smith", "Email": "ann@test.com", "Job Title": "Eng",
              "Hiring Manager": "Dana Wu", "Status": "New Candidate", "Status Date": _old_date(10)}]
    rows2 = rows1 + [{"Candidate Name": "Bob Jones", "Email": "bob@test.com", "Job Title": "Eng",
                      "Hiring Manager": "Dana Wu", "Status": "New Candidate", "Status Date": _old_date(10)}]
    managers = [
        {"normalized_name": "dana wu", "display_name": "Dana Wu", "email": "dana@test.com", "role": "hiring_manager"},
        {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy", "email": "riddhima@test.com", "role": "office_manager"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        csv1 = os.path.join(tmp, "run1.csv")
        csv2 = os.path.join(tmp, "run2.csv")
        mgr_csv = os.path.join(tmp, "managers.csv")
        out1 = os.path.join(tmp, "out1")
        out2 = os.path.join(tmp, "out2")
        hist = os.path.join(tmp, "history.json")
        _make_csv(csv1, rows1)
        _make_csv(csv2, rows2)
        _make_managers(mgr_csv, managers)

        r1 = _run(csv1, tmp, ["--out", out1, "--managers", mgr_csv, "--config", str(SETTINGS), "--history", hist])
        assert r1.returncode in (0, 1), f"Run1 failed: {r1.stderr}"

        r2 = _run(csv2, tmp, ["--out", out2, "--managers", mgr_csv, "--config", str(SETTINGS), "--history", hist])
        assert r2.returncode in (0, 1), f"Run2 failed: {r2.stderr}"

        with open(hist) as fh:
            hist_data = json.load(fh)
        assert "last_run" in hist_data

        assert len(glob.glob(os.path.join(out2, "Dana_Wu_*.xlsx"))) >= 1

        ctw_files = glob.glob(os.path.join(out2, "changes_this_week_*.xlsx"))
        assert len(ctw_files) >= 1
        ws = load_workbook(ctw_files[0])["Changes This Week"]
        assert ws.max_row >= 2, f"Changes This Week has {ws.max_row} rows"


# ── E2E-10: Assignment and reprocessing ──────────────────────────────────────

def test_e2e_10_assignment_and_reprocessing():
    rows = [{"Candidate Name": "Ann Smith", "Email": "ann@test.com", "Job Title": "Eng",
             "Hiring Manager": "", "Status": "New Candidate", "Status Date": _old_date(10)}]
    managers = [
        {"normalized_name": "dana wu", "display_name": "Dana Wu", "email": "dana@test.com", "role": "hiring_manager"},
        {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy", "email": "riddhima@test.com", "role": "office_manager"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = os.path.join(tmp, "data.csv")
        mgr_csv = os.path.join(tmp, "managers.csv")
        out1 = os.path.join(tmp, "out1")
        out2 = os.path.join(tmp, "out2")
        hist = os.path.join(tmp, "history.json")
        asgn_csv = os.path.join(tmp, "assignments.csv")
        _make_csv(csv_path, rows)
        _make_managers(mgr_csv, managers)

        r1 = _run(csv_path, tmp, ["--out", out1, "--managers", mgr_csv, "--config", str(SETTINGS), "--history", hist])
        assert r1.returncode in (0, 1), f"Run1 failed: {r1.stderr}"
        assert os.path.exists(os.path.join(out1, "unassigned.csv")), \
            f"unassigned.csv not found; out1: {os.listdir(out1)}"

        with open(asgn_csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["email_norm", "job_norm", "manager_norm"])
            w.writeheader()
            w.writerow({"email_norm": "ann@test.com", "job_norm": "eng", "manager_norm": "dana wu"})

        r2 = _run(csv_path, tmp, [
            "--out", out2, "--managers", mgr_csv, "--config", str(SETTINGS),
            "--history", hist, "--assignments", asgn_csv
        ])
        assert r2.returncode in (0, 1), f"Run2 failed: {r2.stderr}"
        dana_files = glob.glob(os.path.join(out2, "Dana_Wu_*.xlsx"))
        assert len(dana_files) >= 1, f"No Dana_Wu_*.xlsx in run2; files: {os.listdir(out2)}"
        assert not glob.glob(os.path.join(out2, "unassigned_*.xlsx"))

        ws = load_workbook(dana_files[0])["Candidate Follow-Ups"]
        names = [ws.cell(row=r, column=1).value for r in range(2, ws.max_row + 1)]
        assert "Ann Smith" in names, f"Ann Smith not in Candidate Follow-Ups; names: {names}"


# ── E2E-11: Repeated execution same cycle ────────────────────────────────────

def test_e2e_11_repeated_execution_same_cycle():
    rows = [{"Candidate Name": "Ann Smith", "Email": "ann@test.com", "Job Title": "Eng",
             "Hiring Manager": "Dana Wu", "Status": "New Candidate", "Status Date": _old_date(10)}]
    managers = [
        {"normalized_name": "dana wu", "display_name": "Dana Wu", "email": "dana@test.com", "role": "hiring_manager"},
        {"normalized_name": "riddhima reddy", "display_name": "Riddhima Reddy", "email": "riddhima@test.com", "role": "office_manager"},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = os.path.join(tmp, "data.csv")
        mgr_csv = os.path.join(tmp, "managers.csv")
        out = os.path.join(tmp, "out")
        hist = os.path.join(tmp, "history.json")
        _make_csv(csv_path, rows)
        _make_managers(mgr_csv, managers)

        r1 = _run(csv_path, tmp, ["--out", out, "--managers", mgr_csv, "--config", str(SETTINGS), "--history", hist])
        assert r1.returncode in (0, 1), f"Run1 failed: {r1.stderr}"

        r2 = _run(csv_path, tmp, ["--out", out, "--managers", mgr_csv, "--config", str(SETTINGS), "--history", hist])
        assert r2.returncode in (0, 1), f"Run2 failed: {r2.stderr}"

        assert len(glob.glob(os.path.join(out, "Dana_Wu_*.xlsx"))) >= 1
        assert glob.glob(os.path.join(out, "summary_*.xlsx"))
        with open(hist) as fh:
            json.load(fh)  # must be valid JSON


# ── E2E-12: Simulated SMTP failure ───────────────────────────────────────────

def test_e2e_12_simulated_smtp_failure():
    with tempfile.TemporaryDirectory() as tmp:
        mgr_csv = os.path.join(tmp, "managers.csv")
        out = os.path.join(tmp, "out")
        hist = os.path.join(tmp, "history.json")
        _make_managers(mgr_csv, FOUR_MANAGERS)
        smtp_env = {
            "SMTP_HOST": "127.0.0.1", "SMTP_PORT": "1",
            "SMTP_USER": "x", "SMTP_PASS": "x", "SMTP_FROM": "x@x.com",
        }
        result = _run(SAMPLE_CSV, tmp, [
            "--out", out, "--managers", mgr_csv, "--config", str(SETTINGS), "--history", hist
        ], env=smtp_env)
        assert result.returncode in (0, 1), \
            f"returncode={result.returncode}\nstdout={result.stdout}\nstderr={result.stderr}"
        assert "Warning" in result.stdout, f"Expected 'Warning' in stdout; got: {result.stdout}"
        assert glob.glob(os.path.join(out, "summary_*.xlsx"))
        output_files = os.listdir(out)
        assert any(f.endswith(".xlsx") and not f.startswith("summary_") for f in output_files), \
            f"No per-manager workbook in {out}: {output_files}"
        assert os.path.exists(hist), "history.json not written"


# ── E2E-13: Dry run, no SMTP credentials ─────────────────────────────────────

def test_e2e_13_dry_run_no_smtp_credentials():
    with tempfile.TemporaryDirectory() as tmp:
        mgr_csv = os.path.join(tmp, "managers.csv")
        out = os.path.join(tmp, "out")
        hist = os.path.join(tmp, "history.json")
        _make_managers(mgr_csv, FOUR_MANAGERS)
        result = _run(SAMPLE_CSV, tmp, [
            "--out", out, "--managers", mgr_csv, "--config", str(SETTINGS), "--history", hist
        ])
        assert result.returncode in (0, 1), \
            f"returncode={result.returncode}\nstdout={result.stdout}\nstderr={result.stderr}"
        assert "Warning" in result.stdout, f"Expected 'Warning' in stdout; got: {result.stdout}"
        assert glob.glob(os.path.join(out, "summary_*.xlsx"))
        output_files = os.listdir(out)
        assert any(f.endswith(".xlsx") and not f.startswith("summary_") for f in output_files), \
            f"No per-manager xlsx files in {out}: {output_files}"
        eml_files = glob.glob(os.path.join(tmp, "**", "*.eml"), recursive=True)
        assert len(eml_files) == 0, f"Unexpected .eml files: {eml_files}"
