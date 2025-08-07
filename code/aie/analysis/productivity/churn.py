import datetime
from typing import List, Dict

from .dataclasses import ChurnMetrics, LineChange


class ChurnAnalyzer:
    """
    Analyzes code churn over time for multiple survival periods.
    This analyzer implements the "Closest Predecessor" matching algorithm to
    accurately track the lifecycle of individual lines of code.
    """

    def __init__(self, survival_thresholds_days: List[int]):
        self.survival_thresholds = {
            days: datetime.timedelta(days=days) for days in survival_thresholds_days
        }

    def calculate_churn_metrics(self, changes: List[LineChange], start_date: datetime.datetime, end_date: datetime.datetime) -> Dict[int, ChurnMetrics]:
        """
        Calculates churn metrics for a given list of line changes.
        This method is stateless and processes only the changes provided to it.
        """
        additions = [c for c in changes if c.change_type == 'added']
        deletions = [c for c in changes if c.change_type == 'deleted']

        my_name = None if len(additions) == 0 else additions[0].author
        my_email = None if len(additions) == 0 else additions[0].author_email

        # --- Match additions to deletions to determine survival time ---
        # This improved algorithm correctly handles the "closest predecessor" principle.
        survival_times = {}  # Key: addition_id, Value: survival_timedelta
        
        # Create a mutable copy of deletions to track used ones
        unmatched_deletions = list(deletions)

        # Process additions chronologically
        for addition in sorted(additions, key=lambda a: a.timestamp):
            addition_id = (addition.commit_hash, addition.content_hash, addition.line_number)
            
            best_match_deletion = None
            min_distance = datetime.timedelta.max

            # Find the deletion of the same content that is "closest" in time
            for deletion in unmatched_deletions:
                if deletion.content_hash == addition.content_hash and deletion.timestamp > addition.timestamp:
                    time_distance = deletion.timestamp - addition.timestamp
                    # This logic prefers the nearest-in-time deletion, which is key
                    if time_distance < min_distance:
                        min_distance = time_distance
                        best_match_deletion = deletion
            
            if best_match_deletion:
                survival_times[addition_id] = min_distance
                # A deletion can only be matched once
                unmatched_deletions.remove(best_match_deletion)

        # --- Calculate metrics for each time window ---
        all_metrics: Dict[int, ChurnMetrics] = {}
        for period_days, threshold_delta in self.survival_thresholds.items():
            lines_churned = 0
            lines_stable = 0

            for addition in additions:
                addition_id = (addition.commit_hash, addition.content_hash, addition.line_number)
                if addition_id in survival_times:
                    # This line was deleted. It's churn if it survived <= threshold.
                    if survival_times[addition_id] <= threshold_delta:
                        lines_churned += 1
                    else:
                        # It survived > threshold, so it's stable for this window.
                        lines_stable += 1
                else:
                    # This line was never deleted. It's stable if its age > threshold.
                    age = end_date - addition.timestamp
                    if age > threshold_delta:
                        lines_stable += 1

            lines_added_in_period = len([
                c for c in additions if start_date <= c.timestamp <= end_date
            ])
            lines_deleted_in_period = len([
                c for c in deletions if start_date <= c.timestamp <= end_date
            ])
            
            churn_ratio = lines_churned / lines_added_in_period if lines_added_in_period > 0 else 0.0
            lines_deleted_in_period = len(
                [
                    c
                    for c in deletions
                    if start_date <= c.timestamp <= end_date
                    and c.author_email == my_email and c.author == my_name
                ]
            )

            all_metrics[period_days] = ChurnMetrics(
                lines_added=lines_added_in_period,
                lines_deleted=lines_deleted_in_period,
                lines_churned=lines_churned,
                lines_stable=lines_stable,
                churn_ratio=churn_ratio,
            )

        return all_metrics
