# tests/util/scenario_types.py
from datetime import datetime
from typing import List, Dict, Any, NamedTuple
import pytz

# --- Constants for test consistency ---
ALICE = "Alice <alice@example.com>"
BOB = "Bob <bob@example.com>"
START_DATE = datetime(2025, 1, 1, tzinfo=pytz.utc)
END_DATE = datetime(2025, 2, 28, tzinfo=pytz.utc)


# --- Unified Data Model ---

class FileState(NamedTuple):
    """Represents the state of a single file in a commit."""
    file_name: str
    content: str


class CommitSpec(NamedTuple):
    """A generic specification for a single commit in a test scenario."""
    message: str
    author: str
    days_offset: int
    changes: List[FileState]
    metadata: Dict[str, Any]


class Expectation(NamedTuple):
    """A generic container for an expected outcome of a test scenario."""
    type: str
    data: Dict[str, Any]


class TestScenario(NamedTuple):
    """The top-level container for a test case, unifying all scenario types."""
    name: str
    description: str
    history: List[CommitSpec]
    expectations: List[Expectation]
