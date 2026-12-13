import csv
import os
from datetime import date
from typing import List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .models import Conflict, DataProfile, Outcome, STAGE_ORDER, Warning

_STAGE_ORDER = list(reversed(STAGE_ORDER))

_COLS = [
    "Candidate Name", "Email", "Job Title", "Status",
    "Days Waiting", "Why Flagged", "Next Action",
]
_WIDTHS = [25, 30, 25, 22, 12, 42, 36]

_HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_BOLD = Font(bold=True)


def _stage_rank(status: str) -> int:
    try:
        return _STAGE_ORDER.index(status)
    except ValueError:
        return len(_STAGE_ORDER)


def _load_assignments(path: str) -> dict:
    """Returns {(email_norm, job_norm): manager_norm} from assignments.csv."""
    if not path or not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return {(r["email_norm"], r["job_norm"]): r["manager_norm"] for r in csv.DictReader(fh)}


def _load_managers(path: str) -> dict:
    managers: dict = {}
    if not os.path.exists(path):
        return managers
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        has_role = "role" in (reader.fieldnames or [])
        if not has_role:
            print("Warning: managers.csv has no 'role' column — all managers defaulted to hiring_manager. Add an office_manager row to enable office manager emails.")
        for row in reader:
            managers[row["normalized_name"].strip().lower()] = {
                "display_name": row["display_name"].strip(),
                "email": row["email"].strip(),
                "role": row.get("role", "hiring_manager").strip() or "hiring_manager",
            }
    return managers


def _write_header(ws, cols=None, widths=None, start_row=1):
    cols = cols or _COLS
    widths = widths or _WIDTHS
    for col, (h, w) in enumerate(zip(cols, widths), 1):
        cell = ws.cell(start_row, col, h)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="center")
        ws.column_dimensions[cell.column_letter].width = w


def _write_candidate_rows(ws, rows: List[dict]):
    _write_header(ws)
    for i, row in enumerate(rows, 2):
        ws.cell(i, 1, row.get("Candidate Name", ""))
        ws.cell(i, 2, row.get("Email", ""))
        ws.cell(i, 3, row.get("Job Title", ""))
        ws.cell(i, 4, row.get("Status", ""))
        ws.cell(i, 5, row.get("days_stuck"))
        ws.cell(i, 6, row.get("reason", ""))
        ws.cell(i, 7, row.get("next_action", ""))


def _closest_to_hire_first(rows: List[dict]) -> List[dict]:
    return sorted(rows, key=lambda r: _stage_rank(r.get("status_norm", "")))


def _write_unassigned_csv(rows: List[dict], out_dir: str) -> None:
    if not rows:
        return
    fields = ["Candidate Name", "Email", "Job Title", "Status", "days_stuck", "reason", "email_norm", "job_norm"]
    with open(os.path.join(out_dir, "unassigned.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def write_outputs(
    rows: List[dict],
    issues: list,
    data_profile: DataProfile,
    managers_path: str,
    out_dir: str,
    last_run_date: str = None,
    assignments_path: str = None,
) -> None:
    os.makedirs(out_dir, exist_ok=True)
    managers = _load_managers(managers_path)
    assignments = _load_assignments(assignments_path)
    run_date = date.today().isoformat()

    # apply any office-manager assignments from previous assign run
    for row in rows:
        key = (row.get("email_norm", ""), row.get("job_norm", ""))
        if key in assignments and not row.get("manager_norm", "").strip():
            row["manager_norm"] = assignments[key]
            if row.get("outcome") == Outcome.STUCK_UNASSIGNED.value:
                row["outcome"] = Outcome.STUCK.value

    stuck = [r for r in rows if r.get("outcome") == Outcome.STUCK.value]
    unassigned = [r for r in rows if r.get("outcome") == Outcome.STUCK_UNASSIGNED.value]
    age_unknown = [r for r in rows if r.get("outcome") == Outcome.AGE_UNKNOWN.value]

    needs_review = [r for r in rows if r.get("outcome") == Outcome.NEEDS_REVIEW.value]

    # age_unknown and needs_review with a manager go to their tab; without go to No Hiring Manager
    by_manager: dict = {}
    for row in stuck + [r for r in age_unknown + needs_review if r.get("manager_norm", "").strip()]:
        m = row.get("manager_norm", "").strip() or "unknown"
        by_manager.setdefault(m, []).append(row)
    unassigned = unassigned + [r for r in age_unknown + needs_review if not r.get("manager_norm", "").strip()]
    _write_unassigned_csv(unassigned, out_dir)

    wb = Workbook()
    wb.remove(wb.active)

    _write_overview_tab(wb, rows, data_profile, run_date, issues, last_run_date)

    used_titles: set = set()
    for manager_norm, m_rows in by_manager.items():
        m_info = managers.get(manager_norm, {"display_name": manager_norm, "email": ""})
        base = m_info["display_name"][:28]
        title, n = base, 2
        while title in used_titles:          # manual dedup; avoids openpyxl auto-suffix exceeding 31 chars
            title = f"{base[:25]}_{n}"; n += 1
        used_titles.add(title)
        ws = wb.create_sheet(title=title)
        _write_candidate_rows(ws, _closest_to_hire_first(m_rows))

    ws = wb.create_sheet("No Hiring Manager")
    _write_candidate_rows(ws, _closest_to_hire_first(unassigned))

    _write_changes_tab(wb, rows, issues, last_run_date)
    _write_import_summary_tab(wb, issues, data_profile, run_date, rows)

    wb.save(os.path.join(out_dir, "summary.xlsx"))


def _write_overview_tab(wb: Workbook, rows: List[dict], profile: DataProfile, run_date: str, issues: list, last_run_date: str = None) -> None:
    ws = wb.create_sheet("Overview")
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 20

    stuck_count = sum(1 for r in rows if r.get("outcome") in ("stuck", "stuck_unassigned"))
    issue_count = sum(1 for i in issues if not (isinstance(i, Warning) and i.field in ("headers", "wow")))

    for row_num, (label, value) in enumerate([
        ("Run date", run_date),
        ("Last run date", last_run_date or "First run"),
        ("Records processed", profile.rows_read),
        ("Stuck candidates", stuck_count),
        ("Data issues", issue_count if issue_count else "None"),
    ], 1):
        ws.cell(row_num, 1, label).font = _BOLD
        ws.cell(row_num, 2, value)

    by_manager: dict = {}
    for r in rows:
        if r.get("outcome") in ("stuck", "stuck_unassigned"):
            m = r.get("Hiring Manager", "").strip() or "No Hiring Manager"
            by_manager[m] = by_manager.get(m, 0) + 1

    if by_manager:
        _write_header(ws, ["Hiring Manager", "Stuck Candidates"], [22, 20], start_row=6)
        for i, (mgr, count) in enumerate(sorted(by_manager.items()), 7):
            ws.cell(i, 1, mgr)
            ws.cell(i, 2, count)


def _write_changes_tab(wb: Workbook, rows: List[dict], issues: list, last_run_date: str = None) -> None:
    ws = wb.create_sheet("Changes This Week")
    cols = ["Candidate Name", "Email", "Job Title", "Status", "Change vs Last Run", "Days Waiting"]
    widths = [25, 30, 25, 22, 22, 12]
    if last_run_date:
        ws.cell(1, 1, f"Compared against run on {last_run_date}").font = _BOLD
        _write_header(ws, cols, widths, start_row=2)
        data_start = 3
    else:
        _write_header(ws, cols, widths)
        data_start = 2
    change_rows = [r for r in rows if r.get("wow_label") in ("new", "moved on")]
    for i, row in enumerate(change_rows, data_start):
        ws.cell(i, 1, row.get("Candidate Name", ""))
        ws.cell(i, 2, row.get("Email", ""))
        ws.cell(i, 3, row.get("Job Title", ""))
        ws.cell(i, 4, row.get("Status", ""))
        ws.cell(i, 5, row.get("wow_label", ""))
        ws.cell(i, 6, row.get("days_stuck"))
    resolved = [w for w in issues if isinstance(w, Warning) and w.field == "wow"]
    for i, w in enumerate(resolved, data_start + len(change_rows)):
        ws.cell(i, 1, w.name or "—")
        ws.cell(i, 2, w.email or "—")
        ws.cell(i, 3, "—")
        ws.cell(i, 4, "—")
        ws.cell(i, 5, "resolved / left export")
        ws.cell(i, 6, None)


def _write_import_summary_tab(wb: Workbook, issues: list, profile: DataProfile, run_date: str, rows: List[dict]) -> None:
    ws = wb.create_sheet("Data Quality Issues")
    ws.column_dimensions["A"].width = 22

    issue_count = sum(1 for i in issues if not (isinstance(i, Warning) and i.field in ("headers", "wow")))
    for row_num, (label, value) in enumerate([
        ("Run date", run_date),
        ("Records processed", profile.rows_read),
        ("Status date range", f"{profile.date_min} to {profile.date_max}"),
        ("Issues found", issue_count if issue_count else "None"),
    ], 1):
        ws.cell(row_num, 1, label).font = _BOLD
        ws.cell(row_num, 2, value)

    issue_rows = [i for i in issues if not (isinstance(i, Warning) and i.field in ("headers", "wow"))]
    if not issue_rows:
        ws.cell(6, 1, "No issues found.")
        return

    key_lookup = {(r.get("email_norm", ""), r.get("job_norm", "")): r for r in rows}

    cols = ["Candidate", "Email", "Job Title", "Issue Type", "Problem", "What to do"]
    widths = [25, 30, 25, 22, 48, 48]
    _write_header(ws, cols, widths, start_row=6)

    for i, issue in enumerate(issue_rows, 7):
        if isinstance(issue, Warning):
            if issue.row_index >= 0:
                ws.cell(i, 1, issue.name or "—")
                ws.cell(i, 2, issue.email or "—")
                ws.cell(i, 3, "—")
            elif issue.field == "wow":
                parts = issue.raw_value.split("|", 1)
                r = key_lookup.get((parts[0], parts[1] if len(parts) > 1 else ""), {})
                ws.cell(i, 1, r.get("Candidate Name", "—"))
                ws.cell(i, 2, r.get("Email", "—"))
                ws.cell(i, 3, r.get("Job Title", "—"))
            else:
                ws.cell(i, 1, "—")
                ws.cell(i, 2, "—")
                ws.cell(i, 3, "—")
            ws.cell(i, 4, _issue_type(issue))
            ws.cell(i, 5, _plain_message(issue))
            ws.cell(i, 6, _what_to_do(issue))

        elif isinstance(issue, Conflict):
            parts = issue.key.split("|", 1)
            r = key_lookup.get((parts[0], parts[1] if len(parts) > 1 else ""), {})
            ws.cell(i, 1, r.get("Candidate Name", "—"))
            ws.cell(i, 2, r.get("Email", parts[0]))
            ws.cell(i, 3, r.get("Job Title", parts[1] if len(parts) > 1 else "—"))
            ws.cell(i, 4, "Duplicate entry")
            ws.cell(i, 5, "This candidate appeared more than once — the most recent entry was kept")
            ws.cell(i, 6, "Verify the correct status in ATS")


def _issue_type(w: Warning) -> str:
    if w.field == "Status Date":
        return "Missing or invalid date"
    if w.field == "wow":
        return "Missing from export"
    return "Data issue"


def _plain_message(w: Warning) -> str:
    if w.field == "Status Date":
        if not w.raw_value.strip():
            return "Status date is blank"
        return f'{w.message}: "{w.raw_value}"'
    if w.field == "wow":
        return "Was flagged last week but not in this file"
    return w.message


def _what_to_do(w: Warning) -> str:
    if w.field == "Status Date":
        return "Open ATS, find this candidate, and correct the date"
    if w.field == "wow":
        return "Check if this candidate was archived in ATS"
    return "Review this entry in ATS"
