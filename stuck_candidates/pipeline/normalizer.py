import re
from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from .models import Warning

_DATE_FMTS = [
    "%Y-%m-%d",    # ISO
    "%m/%d/%Y",    # US
    "%m/%d/%y",    # US short year
    "%d/%m/%Y",    # EU
    "%B %d, %Y",   # written: January 01, 2024
    "%b %d, %Y",   # written short: Jan 01, 2024
    "%d %B %Y",    # written EU: 01 January 2024
]

_EXCEL_EPOCH = datetime(1899, 12, 30)


def _parse_date(raw: str) -> Optional[str]:
    """Returns ISO date string or None. Never raises."""
    raw = raw.strip()
    if not raw:
        return None
    # Excel serial number (4–6 digits, no separators)
    if re.fullmatch(r"\d{4,6}", raw):
        try:
            return (_EXCEL_EPOCH + timedelta(days=int(raw))).strftime("%Y-%m-%d")
        except (ValueError, OverflowError):
            pass
    for fmt in _DATE_FMTS:
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _norm_key(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def normalize(rows: List[dict]) -> Tuple[List[dict], List[Warning]]:
    warnings: List[Warning] = []
    out: List[dict] = []
    for i, row in enumerate(rows):
        r = dict(row)

        raw_date = r.get("Status Date", "")
        parsed = _parse_date(raw_date)
        if parsed is None:
            msg = "status date is blank" if not raw_date.strip() else "unrecognised date format"
            warnings.append(Warning(i, "Status Date", raw_date, msg,
                                    name=r.get("Candidate Name", ""),
                                    email=r.get("Email", "")))
        r["status_date"] = parsed

        r["status_norm"] = r.get("Status", "").strip().lower()
        r["name_norm"] = _norm_key(r.get("Candidate Name", ""))
        r["email_norm"] = r.get("Email", "").strip().lower()
        r["job_norm"] = _norm_key(r.get("Job Title", ""))
        r["manager_norm"] = _norm_key(r.get("Hiring Manager", ""))

        out.append(r)
    return out, warnings
