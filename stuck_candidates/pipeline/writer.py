import csv
import logging
import os
import sys
from datetime import date
from typing import List

_log = logging.getLogger(__name__)

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .models import Conflict, DataProfile, Outcome, STAGE_ORDER, Warning
from .router import route_rows as _route_rows, route_issues as _route_issues

_STAGE_ORDER = list(reversed(STAGE_ORDER))

_COLS = [
    "Candidate Name", "Email", "Job Title", "Status", "Status Date",
    "Days Waiting", "Why Flagged", "Next Action",
]
_WIDTHS = [25, 30, 25, 22, 14, 12, 42, 36]

_HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_BOLD = Font(bold=True)

_ISSUE_COLS = ["Candidate", "Email", "Job Title", "Issue Type", "Problem", "What to do"]
_ISSUE_WIDTHS = [25, 30, 25, 22, 48, 48]

_INJECTION_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe(v):
    """Prefix strings that look like spreadsheet formulas with a single quote to prevent injection."""
    if isinstance(v, str) and v.startswith(_INJECTION_PREFIXES):
        return "'" + v
    return v


def _stage_rank(status: str) -> int:
    try:
        return _STAGE_ORDER.index(status)
    except ValueError:
        return len(_STAGE_ORDER)


def _load_assignments(path: str) -> dict:
    if not path or not os.path.exists(path):
        return {}
    result: dict = {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            key = (r["email_norm"], r["job_norm"])
            new_mgr = r["manager_norm"]
            if key in result and result[key] != new_mgr:
                _log.warning(
                    "assignments.csv conflict: key %s already has manager %r, overwritten with %r",
                    key, result[key], new_mgr,
                )
            result[key] = new_mgr
    return result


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
        ws.cell(i, 1, _safe(row.get("Candidate Name", "")))
        ws.cell(i, 2, _safe(row.get("Email", "")))
        ws.cell(i, 3, _safe(row.get("Job Title", "")))
        ws.cell(i, 4, _safe(row.get("Status", "")))
        ws.cell(i, 5, _safe(row.get("status_date", "") or ""))
        ws.cell(i, 6, row.get("days_stuck"))
        ws.cell(i, 7, _safe(row.get("reason", "")))
        ws.cell(i, 8, _safe(row.get("next_action", "")))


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


def _write_issue_rows(ws, issues: list, key_lookup: dict):
    _write_header(ws, _ISSUE_COLS, _ISSUE_WIDTHS)
    issue_rows = [i for i in issues if not (isinstance(i, Warning) and i.field in ("headers", "wow"))]
    for i, issue in enumerate(issue_rows, 2):
        if isinstance(issue, Warning):
            if issue.row_index >= 0:
                ws.cell(i, 1, _safe(issue.name or "—"))
                ws.cell(i, 2, _safe(issue.email or "—"))
                ws.cell(i, 3, _safe(issue.job_title or "—"))
            else:
                ws.cell(i, 1, "—")
                ws.cell(i, 2, "—")
                ws.cell(i, 3, "—")
            ws.cell(i, 4, _issue_type(issue))
            ws.cell(i, 5, _safe(_plain_message(issue)))
            ws.cell(i, 6, _what_to_do(issue))
        elif isinstance(issue, Conflict):
            parts = issue.key.split("|", 1)
            r = key_lookup.get((parts[0], parts[1] if len(parts) > 1 else ""), {})
            ws.cell(i, 1, _safe(r.get("Candidate Name", "—")))
            ws.cell(i, 2, _safe(r.get("Email", parts[0])))
            ws.cell(i, 3, _safe(r.get("Job Title", parts[1] if len(parts) > 1 else "—")))
            ws.cell(i, 4, "Duplicate entry")
            ws.cell(i, 5, "This candidate appeared more than once — the most recent entry was kept")
            ws.cell(i, 6, "Verify the correct status in ATS")


# ── Phase 2 workbook helpers ─────────────────────────────────────────────────

def _write_manager_workbook(manager_norm, m_rows, m_issues, manager_info, out_dir, run_date, used_paths: set, key_lookup: dict = None):
    if not m_rows and not m_issues:
        return None
    wb = Workbook()
    wb.remove(wb.active)

    ws1 = wb.create_sheet("Candidate Follow-Ups")
    followup_rows = [r for r in m_rows if r.get("outcome") != Outcome.AGE_UNKNOWN.value]
    _write_candidate_rows(ws1, _closest_to_hire_first(followup_rows))

    ws2 = wb.create_sheet("Data Quality Issues")
    _write_issue_rows(ws2, m_issues, key_lookup or {})

    safe_display = manager_info["display_name"].title().replace(" ", "_")
    path = os.path.join(out_dir, f"{safe_display}_{run_date}.xlsx")
    n = 2
    # only deduplicate within this run — re-runs overwrite the previous file
    while path in used_paths:
        path = os.path.join(out_dir, f"{safe_display}_{run_date}_{n}.xlsx")
        n += 1
    used_paths.add(path)
    wb.save(path)
    return path


def _write_assignments_needed(unassigned_rows, unassigned_issues, out_dir, run_date, key_lookup: dict = None):
    if not unassigned_rows and not unassigned_issues:
        return None
    wb = Workbook()
    wb.remove(wb.active)

    ws1 = wb.create_sheet("Assignment Required")
    _write_candidate_rows(ws1, _closest_to_hire_first(unassigned_rows))

    ws2 = wb.create_sheet("Data Issues to Delegate")
    _write_issue_rows(ws2, unassigned_issues, key_lookup or {})

    path = os.path.join(out_dir, f"unassigned_{run_date}.xlsx")
    wb.save(path)
    return path


def _write_changes_this_week_file(rows, issues, last_run_date, out_dir, run_date) -> str:
    wb = Workbook()
    wb.remove(wb.active)
    ws = wb.create_sheet("Changes This Week")

    cols = ["Candidate Name", "Email", "Job Title", "Status", "Hiring Manager", "Change vs Last Run", "Days Waiting"]
    widths = [25, 30, 25, 22, 22, 22, 12]
    if last_run_date:
        ws.cell(1, 1, f"Compared against run on {last_run_date}").font = _BOLD
        _write_header(ws, cols, widths, start_row=2)
        data_start = 3
    else:
        _write_header(ws, cols, widths)
        data_start = 2

    change_rows = sorted(
        [r for r in rows if r.get("wow_label") in ("new", "moved on")],
        key=lambda r: (0 if r.get("wow_label") == "new" else 1),
    )
    for i, row in enumerate(change_rows, data_start):
        ws.cell(i, 1, _safe(row.get("Candidate Name", "")))
        ws.cell(i, 2, _safe(row.get("Email", "")))
        ws.cell(i, 3, _safe(row.get("Job Title", "")))
        ws.cell(i, 4, _safe(row.get("Status", "")))
        ws.cell(i, 5, _safe(row.get("Hiring Manager", "")))
        ws.cell(i, 6, row.get("wow_label", ""))
        ws.cell(i, 7, row.get("days_stuck"))

    resolved = [w for w in issues if isinstance(w, Warning) and w.field == "wow"]
    for i, w in enumerate(resolved, data_start + len(change_rows)):
        ws.cell(i, 1, _safe(w.name or "—"))
        ws.cell(i, 2, _safe(w.email or "—"))
        ws.cell(i, 3, "—")
        ws.cell(i, 4, "—")
        ws.cell(i, 5, "—")
        ws.cell(i, 6, "resolved / left export")
        ws.cell(i, 7, None)

    path = os.path.join(out_dir, f"changes_this_week_{run_date}.xlsx")
    wb.save(path)
    return path


# ── main entry point ─────────────────────────────────────────────────────────

def write_outputs(
    rows: List[dict],
    issues: list,
    data_profile: DataProfile,
    managers_path: str,
    out_dir: str,
    last_run_date: str = None,
    assignments_path: str = None,
) -> dict:
    try:
        os.makedirs(out_dir, exist_ok=True)
    except PermissionError as exc:
        print(f"ERROR: cannot create output directory '{out_dir}': {exc}", file=sys.stderr)
        sys.exit(1)
    managers = _load_managers(managers_path)
    assignments = _load_assignments(assignments_path)
    today = date.today()
    run_date = today.strftime("%m-%d-%Y")

    for row in rows:
        key = (row.get("email_norm", ""), row.get("job_norm", ""))
        if key in assignments and not row.get("manager_norm", "").strip():
            row["manager_norm"] = assignments[key]
            if row.get("outcome") == Outcome.STUCK_UNASSIGNED.value:
                row["outcome"] = Outcome.STUCK.value

    key_lookup = {(r.get("email_norm", ""), r.get("job_norm", "")): r for r in rows}
    row_by_manager, unassigned_rows, _changes = _route_rows(rows)
    issue_by_manager, unassigned_issues = _route_issues(issues, key_lookup, rows)

    # Re-route rows whose manager_norm has no valid delivery address in the directory.
    # Keeps the original manager name on the row for reference.
    _reroute = [n for n in list(row_by_manager) if n not in managers or managers[n].get("role", "hiring_manager") != "hiring_manager"]
    for _n in _reroute:
        unassigned_rows.extend(row_by_manager.pop(_n))
        if _n in issue_by_manager:
            unassigned_issues.extend(issue_by_manager.pop(_n))

    # Candidates referenced only by unassigned data issues (e.g. ambiguous-date NOT_STUCK rows)
    # must also appear in unassigned.csv so the office manager can assign them. After assignment
    # their warnings route to the hiring manager's Data Quality Issues tab.
    _seen = {(r.get("email_norm", ""), r.get("job_norm", "")) for r in unassigned_rows}
    _issue_only_rows = []
    for _iss in unassigned_issues:
        _email = (getattr(_iss, "email", None) or "").strip().lower()
        if not _email:
            continue
        _idx = getattr(_iss, "row_index", -1)
        _row = rows[_idx] if 0 <= _idx < len(rows) else None
        if _row and _row.get("email_norm", "") != _email:
            _row = next((r for r in rows if r.get("email_norm") == _email), None)
        if _row is None:
            continue
        _key = (_row.get("email_norm", ""), _row.get("job_norm", ""))
        if _key not in _seen:
            _seen.add(_key)
            _issue_only_rows.append(_row)
    _all_unassigned = unassigned_rows + _issue_only_rows

    _write_unassigned_csv(_all_unassigned, out_dir)

    # ── summary.xlsx ─────────────────────────────────────────────────────────
    wb = Workbook()
    wb.remove(wb.active)

    _write_overview_tab(wb, rows, data_profile, today.isoformat(), issues, last_run_date)

    used_titles: set = set()
    for manager_norm, m_rows in row_by_manager.items():
        m_info = managers.get(manager_norm, {"display_name": manager_norm, "email": "", "role": "hiring_manager"})
        if m_info.get("role", "hiring_manager") != "hiring_manager":
            continue
        base = m_info["display_name"][:28]
        title, n = base, 2
        while title in used_titles:
            title = f"{base[:25]}_{n}"; n += 1
        used_titles.add(title)
        ws = wb.create_sheet(title=title)
        _write_candidate_rows(ws, _closest_to_hire_first(m_rows))

    ws = wb.create_sheet("No Hiring Manager")
    _write_candidate_rows(ws, _closest_to_hire_first(unassigned_rows))

    _write_changes_tab(wb, rows, issues, last_run_date)
    _write_import_summary_tab(wb, issues, data_profile, today.isoformat(), rows)

    wb.save(os.path.join(out_dir, f"summary_{run_date}.xlsx"))

    # ── per-manager workbooks ─────────────────────────────────────────────────
    all_manager_norms = set(row_by_manager.keys()) | set(issue_by_manager.keys())
    manager_paths: dict = {}
    used_paths: set = set()
    for norm in all_manager_norms:
        m_info = managers.get(norm, {"display_name": norm, "email": "", "role": "hiring_manager"})
        if m_info.get("role", "hiring_manager") != "hiring_manager":
            continue
        path = _write_manager_workbook(
            norm,
            row_by_manager.get(norm, []),
            issue_by_manager.get(norm, []),
            m_info,
            out_dir,
            run_date,
            used_paths,
            key_lookup,
        )
        manager_paths[norm] = path

    asgn_path = _write_assignments_needed(_all_unassigned, unassigned_issues, out_dir, run_date, key_lookup)
    ctw_path = _write_changes_this_week_file(rows, issues, last_run_date, out_dir, run_date)

    manager_counts = {
        norm: {
            "stuck": len(row_by_manager.get(norm, [])),
            "data_issues": len(issue_by_manager.get(norm, [])),
        }
        for norm in all_manager_norms
    }
    office_counts = {
        "unassigned": len(_all_unassigned),
        "changes": sum(1 for r in rows if r.get("wow_label") in ("new", "moved on")),
    }

    return {
        **{norm: path for norm, path in manager_paths.items()},
        "_assignments_needed": asgn_path,
        "_changes_this_week": ctw_path,
        "_summary": os.path.join(out_dir, f"summary_{run_date}.xlsx"),
        "_manager_counts": manager_counts,
        "_office_counts": office_counts,
    }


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
            ws.cell(i, 1, _safe(mgr))
            ws.cell(i, 2, count)


def _write_changes_tab(wb: Workbook, rows: List[dict], issues: list, last_run_date: str = None) -> None:
    ws = wb.create_sheet("Changes This Week")
    cols = ["Candidate Name", "Email", "Job Title", "Status", "Hiring Manager", "Change vs Last Run", "Days Waiting"]
    widths = [25, 30, 25, 22, 22, 22, 12]
    if last_run_date:
        ws.cell(1, 1, f"Compared against run on {last_run_date}").font = _BOLD
        _write_header(ws, cols, widths, start_row=2)
        data_start = 3
    else:
        _write_header(ws, cols, widths)
        data_start = 2
    change_rows = sorted(
        [r for r in rows if r.get("wow_label") in ("new", "moved on")],
        key=lambda r: (0 if r.get("wow_label") == "new" else 1),
    )
    for i, row in enumerate(change_rows, data_start):
        ws.cell(i, 1, _safe(row.get("Candidate Name", "")))
        ws.cell(i, 2, _safe(row.get("Email", "")))
        ws.cell(i, 3, _safe(row.get("Job Title", "")))
        ws.cell(i, 4, _safe(row.get("Status", "")))
        ws.cell(i, 5, _safe(row.get("Hiring Manager", "")))
        ws.cell(i, 6, row.get("wow_label", ""))
        ws.cell(i, 7, row.get("days_stuck"))
    resolved = [w for w in issues if isinstance(w, Warning) and w.field == "wow"]
    for i, w in enumerate(resolved, data_start + len(change_rows)):
        ws.cell(i, 1, _safe(w.name or "—"))
        ws.cell(i, 2, _safe(w.email or "—"))
        ws.cell(i, 3, "—")
        ws.cell(i, 4, "—")
        ws.cell(i, 5, "—")
        ws.cell(i, 6, "resolved / left export")
        ws.cell(i, 7, None)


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

    _write_header(ws, _ISSUE_COLS, _ISSUE_WIDTHS, start_row=6)

    for i, issue in enumerate(issue_rows, 7):
        if isinstance(issue, Warning):
            if issue.row_index >= 0:
                ws.cell(i, 1, _safe(issue.name or "—"))
                ws.cell(i, 2, _safe(issue.email or "—"))
                ws.cell(i, 3, "—")
            elif issue.field == "wow":
                parts = issue.raw_value.split("|", 1)
                r = key_lookup.get((parts[0], parts[1] if len(parts) > 1 else ""), {})
                ws.cell(i, 1, _safe(r.get("Candidate Name", "—")))
                ws.cell(i, 2, _safe(r.get("Email", "—")))
                ws.cell(i, 3, _safe(r.get("Job Title", "—")))
            else:
                ws.cell(i, 1, "—")
                ws.cell(i, 2, "—")
                ws.cell(i, 3, "—")
            ws.cell(i, 4, _issue_type(issue))
            ws.cell(i, 5, _safe(_plain_message(issue)))
            ws.cell(i, 6, _what_to_do(issue))

        elif isinstance(issue, Conflict):
            parts = issue.key.split("|", 1)
            r = key_lookup.get((parts[0], parts[1] if len(parts) > 1 else ""), {})
            ws.cell(i, 1, _safe(r.get("Candidate Name", "—")))
            ws.cell(i, 2, _safe(r.get("Email", parts[0])))
            ws.cell(i, 3, _safe(r.get("Job Title", parts[1] if len(parts) > 1 else "—")))
            ws.cell(i, 4, "Duplicate entry")
            ws.cell(i, 5, "This candidate appeared more than once — the most recent entry was kept")
            ws.cell(i, 6, "Verify the correct status in ATS")


def _issue_type(w: Warning) -> str:
    if w.field == "Status Date":
        if "ambiguous" in w.message:
            return "Ambiguous date"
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
        if "ambiguous" in w.message:
            return "Verify which date format is correct (MM/DD or DD/MM) and update in ATS"
        return "Open ATS, find this candidate, and correct the date"
    if w.field == "wow":
        return "Check if this candidate was archived in ATS"
    return "Review this entry in ATS"
