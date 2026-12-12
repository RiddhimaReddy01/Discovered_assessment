from typing import List, Tuple

from .models import Conflict, STAGE_ORDER


def _stage_rank(status: str) -> int:
    try:
        return STAGE_ORDER.index(status)
    except ValueError:
        return len(STAGE_ORDER)  # unknown status ranks after all known stages


def deduplicate(rows: List[dict]) -> Tuple[List[dict], List[Conflict]]:
    """Group by (email_norm, job_norm); latest-date-wins; flag backward moves; multi-job rows pass through."""
    groups: dict = {}
    for i, row in enumerate(rows):
        id_part = row["email_norm"] or row["name_norm"]
        # shortcut: no identifier -> unique key; can't safely match against other rows
        key = (id_part if id_part else f"__anon_{i}__", row["job_norm"])
        groups.setdefault(key, []).append((i, row))

    out: List[dict] = []
    conflicts: List[Conflict] = []

    for key, group in groups.items():
        if len(group) == 1:
            out.append(group[0][1])
            continue

        # exact duplicate: every field identical
        all_rows = [r for _, r in group]
        if all(r == all_rows[0] for r in all_rows[1:]):
            out.append(group[0][1])
            for dropped_i, _ in group[1:]:
                conflicts.append(Conflict(key=f"{key[0]}|{key[1]}",
                                          kept_index=group[0][0],
                                          dropped_index=dropped_i,
                                          reason="exact duplicate merged"))
            continue

        # sort by status_date descending; missing dates sort last
        sorted_g = sorted(group, key=lambda x: x[1].get("status_date") or "", reverse=True)
        kept_i, kept_row = sorted_g[0]
        kept_row = dict(kept_row)

        # rescue manager/score from dropped rows if kept row is blank
        if not kept_row.get("manager_norm", "").strip():
            for _, dropped in sorted_g[1:]:
                if dropped.get("manager_norm", "").strip():
                    kept_row["manager_norm"] = dropped["manager_norm"]
                    kept_row["Hiring Manager"] = dropped.get("Hiring Manager", "")
                    break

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
