from .models import Outcome, Warning, Conflict

_MANAGER_OUTCOMES = {Outcome.STUCK.value, Outcome.NEEDS_REVIEW.value}
_SKIP_OUTCOMES = {Outcome.NOT_STUCK.value, Outcome.FINISHED.value}
_CHANGE_LABELS = {"new", "moved on"}


def route_rows(rows: list) -> tuple[dict, list, list]:
    """
    Split candidate rows into routing buckets.

    Returns:
        by_manager  {manager_norm: [rows]}
            STUCK, AGE_UNKNOWN, or NEEDS_REVIEW rows where manager_norm is non-empty.
        unassigned  [rows]
            STUCK_UNASSIGNED rows, plus AGE_UNKNOWN / NEEDS_REVIEW rows where manager_norm is blank.
        changes     [rows]
            Rows where wow_label is "new" or "moved on".
            Independent of the other two — a row can appear in both by_manager and changes.
        NOT_STUCK and FINISHED rows are excluded from all three buckets.
    """
    by_manager: dict = {}
    unassigned: list = []
    changes: list = []

    for row in rows:
        outcome = row.get("outcome")
        if outcome in _SKIP_OUTCOMES:
            continue

        if row.get("wow_label") in _CHANGE_LABELS:
            changes.append(row)

        mgr = (row.get("manager_norm") or "").strip()

        if outcome == Outcome.STUCK_UNASSIGNED.value:
            unassigned.append(row)
        elif outcome in _MANAGER_OUTCOMES:
            if mgr:
                by_manager.setdefault(mgr, []).append(row)
            else:
                unassigned.append(row)
        elif outcome == Outcome.AGE_UNKNOWN.value:
            if not mgr:
                unassigned.append(row)
            # with manager: row appears only in Data Quality Issues via Warning, not Follow-Ups

    return by_manager, unassigned, changes


def route_issues(issues: list, key_lookup: dict, rows: list) -> tuple[dict, list]:
    """
    Split Warning/Conflict issues into routing buckets.

    key_lookup: {(email_norm, job_norm): row_dict}  — built from the rows list
    rows:       full rows list, used for row_index lookups

    Routing rules:
      Warning, row_index >= 0  → rows[issue.row_index] → get manager_norm
      Warning, row_index < 0   → unassigned  (structural / wow / headers)
      Conflict                 → issue.key.split("|", 1) → (email_norm, job_norm) → key_lookup
      Skip issues where field == "headers" or field == "wow" → unassigned

    Returns:
        by_manager  {manager_norm: [issues]}  — issue's row has non-empty manager_norm
        unassigned  [issues]                   — no matching row, blank manager_norm, or structural
    """
    by_manager: dict = {}
    unassigned: list = []

    for issue in issues:
        if isinstance(issue, Warning):
            field = getattr(issue, "field", None)
            if field in ("headers", "wow"):
                unassigned.append(issue)
                continue
            idx = issue.row_index
            row = rows[idx] if 0 <= idx < len(rows) else None
            # row_index can be stale after deduplication shifts the list; verify by email
            issue_email = (getattr(issue, "email", None) or "").strip().lower()
            if issue_email and (row is None or row.get("email_norm", "") != issue_email):
                row = next((r for r in rows if r.get("email_norm") == issue_email), None)
            if row is None:
                unassigned.append(issue)
                continue
            mgr = (row.get("manager_norm") or "").strip()
            if mgr:
                by_manager.setdefault(mgr, []).append(issue)
            else:
                unassigned.append(issue)
        elif isinstance(issue, Conflict):
            parts = issue.key.split("|", 1)
            if len(parts) == 2:
                row = key_lookup.get((parts[0], parts[1]))
            else:
                row = None
            mgr = (row.get("manager_norm") or "").strip() if row else ""
            if mgr:
                by_manager.setdefault(mgr, []).append(issue)
            else:
                unassigned.append(issue)
        else:
            unassigned.append(issue)

    return by_manager, unassigned


if __name__ == "__main__":
    from pipeline.models import Outcome, Warning
    _r = {"outcome": Outcome.STUCK.value, "manager_norm": "alice", "wow_label": "new",
          "email_norm": "a@b.com", "job_norm": "eng"}
    by_mgr, unasgn, changes = route_rows([_r])
    assert "alice" in by_mgr and len(changes) == 1 and unasgn == []
    print("router self-check passed")
