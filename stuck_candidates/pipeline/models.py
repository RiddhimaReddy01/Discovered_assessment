from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class Outcome(str, Enum):
    STUCK = "stuck"
    STUCK_UNASSIGNED = "stuck_unassigned"
    NOT_STUCK = "not_stuck"
    FINISHED = "finished"
    NEEDS_REVIEW = "needs_review"
    AGE_UNKNOWN = "age_unknown"


@dataclass
class Warning:
    row_index: int
    field: str
    raw_value: str
    message: str
    name: str = ""
    email: str = ""
    job_title: str = ""


@dataclass
class Conflict:
    key: str
    kept_index: int
    dropped_index: int
    reason: str


@dataclass
class DataProfile:
    rows_read: int = 0
    status_counts: dict = field(default_factory=dict)
    manager_counts: dict = field(default_factory=dict)
    date_min: Optional[str] = None
    date_max: Optional[str] = None


STAGE_ORDER = [
    "new candidate",
    "send assessment",
    "assessment completed",
    "interview requested",
    "interview scheduled",
    "offer sent",
]
