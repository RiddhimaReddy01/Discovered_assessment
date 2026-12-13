import json
import os
from datetime import datetime
from typing import List, Optional, Tuple

from .models import Warning


def compare(rows: List[dict], history_path: str) -> Tuple[List[dict], List[Warning], Optional[str], dict]:
    if os.path.exists(history_path):
        with open(history_path) as fh:
            try:
                history = json.load(fh)
                if not isinstance(history, dict):
                    history = {}  # valid JSON but wrong shape → treat as first run
            except json.JSONDecodeError:
                history = {}  # corrupt file → treat as first run
        prev_data: dict = {
            (item["key"] if isinstance(item, dict) else item): (item if isinstance(item, dict) else {})
            for item in history.get("stuck_keys", [])
        }
        prev_keys: set = set(prev_data.keys())
        last_run_date: Optional[str] = history.get("last_run")
        first_run = False
    else:
        prev_data = {}
        prev_keys = set()
        last_run_date = None
        first_run = True

    all_current_keys = {f"{r.get('email_norm', '')}|{r.get('job_norm', '')}" for r in rows}

    out: List[dict] = []
    new_stuck_keys: dict = {}

    for row in rows:
        r = dict(row)
        outcome = r.get("outcome", "")
        key = f"{r.get('email_norm', '')}|{r.get('job_norm', '')}"

        if outcome in ("stuck", "stuck_unassigned"):
            new_stuck_keys[key] = {
                "days_stuck": r.get("days_stuck") or 0,
                "name": r.get("Candidate Name", ""),
                "email": r.get("Email", ""),
            }
            r["wow_label"] = "first run" if first_run else ("still stuck" if key in prev_keys else "new")
        elif not first_run and key in prev_keys:
            r["wow_label"] = "moved on"
        else:
            r["wow_label"] = None

        out.append(r)

    issues: List[Warning] = []
    for key in prev_keys - all_current_keys:
        info = prev_data.get(key, {})
        issues.append(Warning(-1, "wow", key,
                              "candidate dropped from export (was stuck last run)",
                              name=info.get("name", ""),
                              email=info.get("email", "")))

    return out, issues, last_run_date, new_stuck_keys
