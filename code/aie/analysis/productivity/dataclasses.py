# code/aie/analysis/productivity/dataclasses.py
import datetime
from dataclasses import dataclass, asdict
from enum import Enum
from typing import List, Optional


class FileChangeStatus(Enum):
    """Represents the status of a file in a diff."""
    ADDED = "added"
    DELETED = "deleted"
    MODIFIED = "modified"
    RENAMED = "renamed"


@dataclass
class LineChange:
    """Represents a single line change in a commit"""
    commit_hash: str
    timestamp: datetime.datetime
    file_path: str
    line_number: int
    src_line_number: int
    content_hash: str
    change_type: str  # 'added' or 'deleted'
    author: str
    author_email: str
    category: str


@dataclass
class FileDiffResult:
    """Represents the full diff result for a single file."""
    file_path: str
    status: FileChangeStatus
    line_changes: List[LineChange]
    old_path: Optional[str] = None


@dataclass
class ChurnMetrics:
    """Churn analysis results"""
    lines_added: int
    lines_deleted: int
    lines_churned: int
    lines_stable: int
    churn_ratio: float

    def to_dict(self):
        return asdict(self)


from typing import Dict

@dataclass
class ProductivityMetrics:
    """Productivity metrics for a time period"""
    period_start: datetime.datetime
    period_end: datetime.datetime
    author: str
    category: str
    churn_metrics: Dict[int, ChurnMetrics]
    commits_analyzed: int
    files_touched: int

    def to_dict(self):
        data = {
            'period_start': self.period_start.isoformat(),
            'period_end': self.period_end.isoformat(),
            'author': self.author,
            'category': self.category,
            'commits_analyzed': self.commits_analyzed,
            'files_touched': self.files_touched
        }
        # Unpack the churn metrics for each period with unique keys
        for period, metrics in self.churn_metrics.items():
            metrics_dict = metrics.to_dict()
            for key, value in metrics_dict.items():
                data[f"{key}_{period}d"] = value # e.g., lines_churned_7d
        return data