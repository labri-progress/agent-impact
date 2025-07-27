# code/aie/analysis/productivity/analyzer.py
import datetime
import pytz
import pandas as pd
from collections import defaultdict
from typing import List, Set, Tuple, Dict

from aie.io import csv as csv_utils
from aie.analysis.filters import FileFilter, CommitFilter
from .dataclasses import ChurnMetrics, ProductivityMetrics
from .processor import DiffProcessor


class CommitCategoryManager:
    """Manages commit categories from a CSV file."""

    def __init__(self, csv_path: str = None):
        self.categories = {}
        self.default_category = "default"
        if csv_path:
            self.load_categories(csv_path)

    def load_categories(self, csv_path: str):
        try:
            data = csv_utils.read_csv(csv_path)
            if not data:
                return

            headers = data[0].keys()
            commit_col = next((h for h in headers if 'commit' in h.lower(
            ) or 'hash' in h.lower()), list(headers)[0])
            category_col = next((h for h in headers if 'category' in h.lower(
            ) or 'type' in h.lower()), list(headers)[1])

            for row in data:
                commit_hash = row.get(commit_col, "").strip()
                category = row.get(category_col, "").strip()
                if commit_hash and category:
                    self.categories[commit_hash] = category
            print(
                f"Loaded {len(self.categories)} commit categories from {csv_path}")
        except Exception as e:
            print(f"Warning: Error loading categories file {csv_path}: {e}")

    def get_category(self, commit_hash: str) -> str:
        return self.categories.get(commit_hash, self.default_category)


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


class GitProductivityAnalyzer:
    """Main analyzer class that coordinates all productivity analysis components."""

    def __init__(self, repo, categories_csv: str, churn_thresholds_days: List[int], max_lines_threshold: int = None):
        self.repo = repo
        self.category_manager = CommitCategoryManager(categories_csv)
        self.file_filter = FileFilter()
        self.commit_filter = CommitFilter()
        self.diff_processor = DiffProcessor(self.file_filter)
        self.churn_analyzer = ChurnAnalyzer(churn_thresholds_days)
        self.max_lines_threshold = max_lines_threshold

    def analyze_repository(self, start_date: datetime.datetime, end_date: datetime.datetime, main_branch_only: bool) -> List[ProductivityMetrics]:
        all_commits = self.repo.get_commit_info(
            all_branches=not main_branch_only, include_merges=False, start_date=start_date, end_date=end_date)

        all_changes = []
        for commit in all_commits:
            if not self.commit_filter.should_include_commit(commit):
                continue

            category = self.category_manager.get_category(commit['hash'])
            changes = self.diff_processor.process_commit(
                commit, self.repo, category)

            if self.max_lines_threshold and len(changes) > self.max_lines_threshold:
                continue

            all_changes.extend(changes)

        self.churn_analyzer.add_changes(all_changes)

        metrics = []
        authors_and_categories = set((c.author, c.category)
                                     for c in all_changes)

        for author, category in authors_and_categories:
            churn_metrics_by_period = self.churn_analyzer.calculate_churn_metrics(
                start_date, end_date, author, category)

            author_category_changes = [
                c for c in all_changes if c.author == author and c.category == category]
            files_touched = len(
                set(c.file_path for c in author_category_changes))
            commits_in_period = len(
                set(c.commit_hash for c in author_category_changes))

            metrics.append(ProductivityMetrics(
                period_start=start_date,
                period_end=end_date,
                author=author,
                category=category,
                churn_metrics=churn_metrics_by_period,
                commits_analyzed=commits_in_period,
                files_touched=files_touched
            ))
        return metrics
