import json
import os
from datetime import datetime
from typing import List, Optional, Tuple

from .models import Warning


def compare(rows: List[dict], history_path: str) -> Tuple[List[dict], List[Warning], Optional[str]]:
    if os.path.exists(history_path):
        with open(history_path) as fh:
            history = json.load(fh)
        prev_keys: set = set(history.get("stuck_keys", []))
        last_run_date: Optional[str] = history.get("last_run")
        first_run = False
    else:
        prev_keys = set()
        last_run_date = None
        first_run = True

    all_current_keys = {f"{r.get('email_norm', '')}|{r.get('job_norm', '')}" for r in rows}

    out: List[dict] = []
    new_stuck_keys: set = set()

    for row in rows:
        r = dict(row)
        outcome = r.get("outcome", "")
        key = f"{r.get('email_norm', '')}|{r.get('job_norm', '')}"

        if outcome in ("stuck", "stuck_unassigned"):
            new_stuck_keys.add(key)
            r["wow_label"] = "" if first_run else ("Still waiting" if key in prev_keys else "Newly stuck")
        elif not first_run and key in prev_keys:
            r["wow_label"] = "Resolved"
        else:
            r["wow_label"] = None

        out.append(r)

    issues: List[Warning] = []
    for key in prev_keys - all_current_keys:
        issues.append(Warning(-1, "wow", key,
                              "candidate dropped from export (was stuck last run)"))

    os.makedirs(os.path.dirname(history_path) or ".", exist_ok=True)
    with open(history_path, "w") as fh:
        json.dump({
            "stuck_keys": sorted(new_stuck_keys),
            "last_run": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }, fh, indent=2)

    return out, issues, last_run_date
