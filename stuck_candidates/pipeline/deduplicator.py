from typing import List, Tuple

from .models import Conflict

# Used only for backward-move detection; order = earliest → latest in funnel
_STAGE_ORDER = [
    "new candidate",
    "send assessment",
    "assessment completed",
    "interview requested",
    "interview scheduled",
    "offer sent",
]


def _stage_rank(status: str) -> int:
    try:
        return _STAGE_ORDER.index(status)
    except ValueError:
        return len(_STAGE_ORDER)  # unknown status ranks after all known stages


def deduplicate(rows: List[dict]) -> Tuple[List[dict], List[Conflict]]:
    """Group by (email_norm, job_norm); latest-date-wins; flag backward moves; multi-job rows pass through."""
    groups: dict = {}
    for i, row in enumerate(rows):
        key = (row["email_norm"], row["job_norm"])
        groups.setdefault(key, []).append((i, row))

    out: List[dict] = []
    conflicts: List[Conflict] = []

    for key, group in groups.items():
        if len(group) == 1:
            out.append(group[0][1])
            continue

        # sort by status_date descending; missing dates sort last
        sorted_g = sorted(group, key=lambda x: x[1].get("status_date") or "", reverse=True)
        kept_i, kept_row = sorted_g[0]
        kept_row = dict(kept_row)

        # backward move: kept stage rank < any dropped stage rank (candidate regressed in funnel)
        max_dropped_rank = max(_stage_rank(r.get("status_norm", "")) for _, r in sorted_g[1:])
        if _stage_rank(kept_row.get("status_norm", "")) < max_dropped_rank:
            kept_row["backward_move"] = True

        for dropped_i, dropped_row in sorted_g[1:]:
            reason = "duplicate; latest-date-wins"
            if kept_row.get("backward_move"):
                reason += " (backward move)"
            conflicts.append(Conflict(
                key=f"{key[0]}|{key[1]}",
                kept_index=kept_i,
                dropped_index=dropped_i,
                reason=reason,
            ))

        out.append(kept_row)

    return out, conflicts
