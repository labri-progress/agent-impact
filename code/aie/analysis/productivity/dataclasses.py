# code/aie/analysis/productivity/dataclasses.py
import datetime
from dataclasses import dataclass, asdict


@dataclass
class LineChange:
    """Represents a single line change in a commit"""
    commit_hash: str
    timestamp: datetime.datetime
    file_path: str
    line_number: int
    content_hash: str
    change_type: str  # 'added' or 'deleted'
    author: str
    category: str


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


@dataclass
class ProductivityMetrics:
    """Productivity metrics for a time period"""
    period_start: datetime.datetime
    period_end: datetime.datetime
    author: str
    category: str
    lines_added: int
    lines_deleted: int
    churn_metrics: ChurnMetrics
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
        # Unpack the churn metrics into the main dictionary to create a flat structure
        data.update(self.churn_metrics.to_dict())
        return data
