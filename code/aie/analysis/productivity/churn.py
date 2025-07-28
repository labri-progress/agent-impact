import datetime
import pytz
from collections import defaultdict
from typing import List, Dict

from .dataclasses import ChurnMetrics


class ChurnAnalyzer:
    """Analyzes code churn over time for multiple survival periods."""

    def __init__(self, survival_thresholds_days: List[int]):
        self.survival_thresholds = {days: datetime.timedelta(
            days=days) for days in survival_thresholds_days}
        self.line_history = defaultdict(list)
        self.changes_by_author_category = defaultdict(
            lambda: defaultdict(list))

    def add_changes(self, changes: List):
        for change in changes:
            self.line_history[change.content_hash].append(change)
            self.changes_by_author_category[change.author][change.category].append(
                change)

    def calculate_churn_metrics(self, start_date: datetime.datetime, end_date: datetime.datetime, author: str, category: str) -> Dict[int, ChurnMetrics]:
        """Calculates churn metrics for all configured survival periods."""
        all_metrics: Dict[int, ChurnMetrics] = {}

        candidate_changes = self.changes_by_author_category.get(
            author, {}).get(category, [])
        relevant_changes = [
            c for c in candidate_changes if start_date <= c.timestamp <= end_date]

        lines_added = sum(
            1 for c in relevant_changes if c.change_type == 'added')
        lines_deleted = sum(
            1 for c in relevant_changes if c.change_type == 'deleted')
        added_content_hashes = {
            c.content_hash for c in relevant_changes if c.change_type == 'added'}

        for period_days, threshold_delta in self.survival_thresholds.items():
            lines_churned = 0
            lines_stable = 0

            for content_hash in added_content_hashes:
                all_changes_for_content = self.line_history[content_hash]
                period_additions = [c for c in all_changes_for_content if c.change_type == 'added' and start_date <=
                                    c.timestamp <= end_date and c.author == author and c.category == category]
                if not period_additions:
                    continue

                first_addition = min(
                    period_additions, key=lambda x: x.timestamp)
                later_deletions = [c for c in all_changes_for_content if c.change_type ==
                                   'deleted' and c.timestamp > first_addition.timestamp]

                if later_deletions:
                    earliest_deletion = min(
                        later_deletions, key=lambda x: x.timestamp)
                    time_survived = earliest_deletion.timestamp - first_addition.timestamp
                    if time_survived <= threshold_delta:
                        lines_churned += 1
                    else:
                        lines_stable += 1
                else:
                    now = datetime.datetime.now(
                        tz=first_addition.timestamp.tzinfo or pytz.UTC)
                    if now - first_addition.timestamp > threshold_delta:
                        lines_stable += 1

            total_lines = lines_added + lines_deleted
            churn_ratio = lines_churned / total_lines if total_lines > 0 else 0.0

            all_metrics[period_days] = ChurnMetrics(
                lines_added, lines_deleted, lines_churned, lines_stable, churn_ratio)

        return all_metrics
