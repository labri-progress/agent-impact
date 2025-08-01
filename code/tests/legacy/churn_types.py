# tests/util/churn_types.py
from dataclasses import dataclass
from datetime import datetime
from typing import List, Dict, Tuple, NamedTuple
import pytz


# Define standard authors and dates for consistency
ALICE = "Alice <alice@example.com>"
BOB = "Bob <bob@example.com>"
START_DATE = datetime(2025, 1, 1, tzinfo=pytz.utc)
END_DATE = datetime(2025, 2, 28, tzinfo=pytz.utc)


class FileChange(NamedTuple):
    """Represents the state of a single file in a commit."""
    file_name: str
    content: str


@dataclass
class Commit:
    """Represents a single commit with its metadata and all its file changes."""
    message: str
    days_offset: int
    changes: List[FileChange]
    author: str = ALICE


@dataclass
class ChurnScenario:
    """The top-level container for a test case."""
    name: str
    description: str
    history: List[Commit]
    # Maps file_path -> {window: (churn, stable)}
    expected_metrics: Dict[str, Dict[int, Tuple[int, int]]]
