import sys
from datetime import date, datetime
from typing import List, Tuple

import yaml

from .models import Outcome, Warning

_NEXT_ACTIONS = {
    "new candidate":        "Review application and reach out",
    "send assessment":      "Send assessment link to candidate",
    "assessment completed": "Review results and schedule interview",
    "interview requested":  "Confirm interview time with candidate",
    "interview scheduled":  "Conduct interview",
    "offer sent":           "Follow up on offer decision",
}


def classify(rows: List[dict], config_path: str) -> Tuple[List[dict], List[Warning]]:
    try:
        with open(config_path) as fh:
            cfg = yaml.safe_load(fh)
    except FileNotFoundError:
        print(f"ERROR: config file not found: {config_path}", file=sys.stderr); sys.exit(1)
    except yaml.YAMLError as exc:
        print(f"ERROR: settings.yaml is not valid YAML: {exc}", file=sys.stderr); sys.exit(1)

    run_date_cfg = cfg.get("run_date", "auto")
    if run_date_cfg == "auto":
        run_date = date.today()
    else:
        try:
            run_date = datetime.strptime(str(run_date_cfg), "%Y-%m-%d").date()
        except ValueError:
            print(f"ERROR: settings.yaml run_date must be YYYY-MM-DD or 'auto', got: {run_date_cfg!r}", file=sys.stderr); sys.exit(1)

    day_limits = {k.lower(): v for k, v in cfg.get("day_limits", {}).items()}
    terminal = {s.lower() for s in cfg.get("terminal_statuses", [])}

    if not day_limits:
        print("ERROR: settings.yaml has no day_limits — every candidate would be flagged as needs_review.", file=sys.stderr); sys.exit(1)
    bad = [k for k, v in day_limits.items() if not isinstance(v, int) or v <= 0]
    if bad:
        print(f"ERROR: settings.yaml day_limits must be positive integers. Bad entries: {bad}", file=sys.stderr); sys.exit(1)

    out: List[dict] = []
    for row in rows:
        r = dict(row)
        status = r.get("status_norm", "")

        if status in terminal:
            r.update(outcome=Outcome.FINISHED.value, days_stuck=None,
                     reason="terminal status", next_action="None — candidate finished")
            out.append(r)
            continue

        if not r.get("status_date"):
            r.update(outcome=Outcome.AGE_UNKNOWN.value, days_stuck=None,
                     reason="status date missing or unparseable",
                     next_action="Verify status date in ATS")
            out.append(r)
            continue

        status_date = datetime.strptime(r["status_date"], "%Y-%m-%d").date()
        days = (run_date - status_date).days

        if days < 0:
            r.update(outcome=Outcome.NEEDS_REVIEW.value, days_stuck=None,
                     reason="status date is in the future",
                     next_action="Correct the status date in ATS")
            out.append(r)
            continue

        r["days_stuck"] = days

        limit = day_limits.get(status)
        if limit is None:
            r.update(outcome=Outcome.NEEDS_REVIEW.value,
                     reason=f"unknown status: {r.get('Status', '')!r}",
                     next_action="Review status value and map to known stage")
            out.append(r)
            continue

        if days > limit:
            r["outcome"] = (Outcome.STUCK_UNASSIGNED if not r.get("manager_norm", "").strip()
                            else Outcome.STUCK).value
            r["reason"] = f"in '{r.get('Status', '')}' for {days} days (limit {limit})"
            r["next_action"] = _NEXT_ACTIONS.get(status, "Follow up with candidate")
        else:
            r.update(outcome=Outcome.NOT_STUCK.value,
                     reason=f"only {days} days in current status (limit {limit})",
                     next_action=None)

        out.append(r)

    return out, []
