import re
from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple

from .models import Warning

_DATE_FMTS = [
    "%Y-%m-%d",    # ISO
    "%Y/%m/%d",    # ISO slashes: 2026/11/12
    "%m/%d/%Y",    # US
    "%m/%d/%y",    # US short year
    "%m-%d-%Y",    # US dashes: 11-12-2026
    "%d/%m/%Y",    # EU
    "%d.%m.%Y",    # EU dots: 12.11.2026
    "%B %d, %Y",   # written: January 01, 2024
    "%b %d, %Y",   # written short: Jan 01, 2024
    "%d %B %Y",    # written EU: 01 January 2024
    "%d %b %Y",    # written short no comma: 12 Oct 2026
    "%d-%b-%Y",    # Excel text export: 11-Oct-2026
    "%d-%B-%Y",    # long month with dashes: 11-October-2026
]

_EXCEL_EPOCH = datetime(1899, 12, 30)


def _parse_date(raw) -> Optional[str]:
    """Returns ISO date string or None. Never raises."""
    raw = (raw or "").strip()
    if not raw:
        return None
    raw = re.sub(r"[T ]\d{1,2}:\d{2}.*$", "", raw).strip()  # strip HH:MM and anything after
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
    s = re.sub(r"[^\w\s]", "", s.strip().lower())
    return re.sub(r"\s+", " ", s).strip()


def normalize(rows: List[dict]) -> Tuple[List[dict], List[Warning]]:
    warnings: List[Warning] = []
    out: List[dict] = []
    for i, row in enumerate(rows):
        r = dict(row)

        raw_date = r.get("Status Date") or ""
        parsed = _parse_date(raw_date)
        if parsed is None:
            msg = "status date is blank" if not raw_date.strip() else "unrecognised date format"
            warnings.append(Warning(i, "Status Date", raw_date, msg,
                                    name=r.get("Candidate Name", ""),
                                    email=r.get("Email", "")))
        elif datetime.strptime(parsed, "%Y-%m-%d").date() > date.today():
            warnings.append(Warning(i, "Status Date", raw_date, "status date is in the future",
                                    name=r.get("Candidate Name", ""),
                                    email=r.get("Email", "")))
            # keep parsed — classifier uses run_date and handles days < 0 → NEEDS_REVIEW
        elif re.match(r"\d{1,2}/\d{1,2}/\d{4}$", raw_date.strip()):
            parts = raw_date.strip().split("/")
            if int(parts[0]) <= 12 and int(parts[1]) <= 12:
                warnings.append(Warning(i, "Status Date", raw_date,
                                        "ambiguous date — read as MM/DD/YYYY",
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
