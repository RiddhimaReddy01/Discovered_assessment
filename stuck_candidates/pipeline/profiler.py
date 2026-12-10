from typing import List

from .models import DataProfile


def profile(rows: List[dict]) -> DataProfile:
    """Builds DataProfile from raw validated rows (before normalization — messy values intentionally visible)."""
    p = DataProfile(rows_read=len(rows))
    dates = []
    for row in rows:
        status = row.get("Status", "").strip()
        p.status_counts[status] = p.status_counts.get(status, 0) + 1

        manager = row.get("Hiring Manager", "").strip()
        p.manager_counts[manager] = p.manager_counts.get(manager, 0) + 1

        d = row.get("Status Date", "").strip()
        if d:
            dates.append(d)

    if dates:
        p.date_min = min(dates)
        p.date_max = max(dates)

    return p
