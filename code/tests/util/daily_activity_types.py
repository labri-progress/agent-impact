# tests/util/daily_activity_types.py
from dataclasses import dataclass, field
from typing import List, Dict, Any

@dataclass
class FileChange:
    file_name: str
    content: str

@dataclass
class Commit:
    message: str
    author: str
    date: str
    changes: List[FileChange] = field(default_factory=list)

@dataclass
class DailyActivityScenario:
    name: str
    description: str
    history: List[Commit] = field(default_factory=list)
    parameters: Dict[str, Any] = field(default_factory=dict)
    expected_output: str = ""
