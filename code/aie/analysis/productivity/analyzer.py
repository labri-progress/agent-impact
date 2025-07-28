# code/aie/analysis/productivity/analyzer.py
import datetime
from typing import List

from aie.analysis.filters import FileFilter, CommitFilter
from .dataclasses import ProductivityMetrics
from .processor import DiffProcessor
from .category import CommitCategoryManager
from .churn import ChurnAnalyzer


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

        metrics = []
        authors_and_categories = set((c.author, c.category)
                                     for c in all_changes)

        for author, category in authors_and_categories:
            author_category_changes = [
                c for c in all_changes if c.author == author and c.category == category]
            
            churn_metrics_by_period = self.churn_analyzer.calculate_churn_metrics(
                changes=author_category_changes,
                start_date=start_date,
                end_date=end_date
            )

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
