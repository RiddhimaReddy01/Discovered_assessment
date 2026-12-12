import sys
from typing import Iterator, List, Tuple

from .models import Warning

REQUIRED_COLUMNS = {
    "Candidate Name",
    "Email",
    "Job Title",
    "Status",
    "Status Date",
    "Hiring Manager",
}

KNOWN_OPTIONAL = {"Assessment Score"}


def validate(headers: List[str], row_iter: Iterator[dict]) -> Tuple[List[dict], List[Warning]]:
    missing = REQUIRED_COLUMNS - set(headers)
    if missing:
        print(f"ERROR: Missing required columns: {', '.join(sorted(missing))}", file=sys.stderr)
        sys.exit(1)

    rows = list(row_iter)  # shortcut: full materialisation; streaming not wired past here; re-visit if files exceed ~100k rows
    if not rows:
        print("ERROR: No applicants found — file is empty or header-only.", file=sys.stderr)
        sys.exit(1)

    issues: List[Warning] = []
    extra = set(headers) - REQUIRED_COLUMNS - KNOWN_OPTIONAL
    if extra:
        issues.append(Warning(-1, "headers", str(sorted(extra)),
                              f"extra columns (ignored): {', '.join(sorted(extra))}"))
    return rows, issues
