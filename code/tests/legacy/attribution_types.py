# tests/util/attribution_types.py
from typing import List, Dict, NamedTuple

from tests.legacy.churn_types import FileChange, Commit as BaseCommit

# --- Data Classes for Scenarios ---

class Commit(NamedTuple):
    message: str
    days_offset: int
    author: str
    category: str  # Added for attribution
    changes: List[FileChange]

class AttributionExpectation(NamedTuple):
    author: str
    category: str
    lines_churned: int
    lines_stable: int
    lines_deleted: int

class AttributionScenario(NamedTuple):
    name: str
    description: str
    history: List[Commit]
    expected_metrics: Dict[int, List[AttributionExpectation]] # window -> expectations
