# code/aie/analysis/productivity/analyzer.py
import datetime
from typing import List
from collections import defaultdict

from aie.analysis.filters import FileFilter, CommitFilter
from .dataclasses import ProductivityMetrics, ChurnMetrics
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
            all_branches=not main_branch_only, 
            include_merges=False, 
            start_date=start_date, 
            end_date=end_date,
            filter_orphan_commits=False
        )

        all_changes = []
        for commit in all_commits:
            if not self.commit_filter.should_include_commit(commit):
                continue

            category = self.category_manager.get_category(commit['hash'])
            diff_results = self.diff_processor.process_commit(
                commit, self.repo, category)

            # Extract LineChange objects from the new structure
            commit_line_changes = [lc for result in diff_results for lc in result.line_changes]

            if self.max_lines_threshold and len(commit_line_changes) > self.max_lines_threshold:
                continue

            all_changes.extend(commit_line_changes)

        # Separate additions and deletions for attribution logic
        additions = [c for c in all_changes if c.change_type == 'added']
        deletions = [c for c in all_changes if c.change_type == 'deleted']
        changes = [c for c in all_changes if c.change_type == "changed"]

        # Group additions by author
        additions_by_author = defaultdict(list)
        for c in additions:
            author_key = f"{c.author} <{c.author_email}>"
            additions_by_author[author_key].append(c)

        # Group changes by author
        changes_by_author = defaultdict(list)
        for c in changes:
            author_key = f"{c.author} <{c.author_email}>"
            changes_by_author[author_key].append(c)

        # --- Correctly handle attribution ---
        # For each author, their churn is calculated based on THEIR additions
        # and ALL deletions that occurred in the repository.
        metrics = []
        for author, author_additions in additions_by_author.items():
            # The churn analyzer needs all deletions to correctly attribute churn
            changes_for_author = author_additions + deletions + changes_by_author[author]
            
            churn_metrics_by_period = self.churn_analyzer.calculate_churn_metrics(
                changes=changes_for_author,
                start_date=start_date,
                end_date=end_date
            )
            
            # Aggregate other stats for this author
            author_commits = {c.commit_hash for c in author_additions}
            author_files = {c.file_path for c in author_additions}
            # All additions from an author should have the same category
            author_category = author_additions[0].category if author_additions else "default"

            metrics.append(ProductivityMetrics(
                period_start=start_date,
                period_end=end_date,
                author=author,
                category=author_category,
                churn_metrics=churn_metrics_by_period,
                commits_analyzed=len(author_commits),
                files_touched=len(author_files)
            ))
            
        # Also create metrics for authors who only deleted code
        authors_with_additions = set(additions_by_author.keys())
        authors_of_deletions = {f"{c.author} <{c.author_email}>" for c in deletions}
        
        authors_only_deleted = authors_of_deletions - authors_with_additions
        
        for author in authors_only_deleted:
            author_deletions = [c for c in deletions if f"{c.author} <{c.author_email}>" == author]
            author_commits = {c.commit_hash for c in author_deletions}
            author_files = {c.file_path for c in author_deletions}
            author_category = author_deletions[0].category if author_deletions else "default"
            
            # This author has no additions, so their churn/stable is 0, but we record their deletions
            empty_churn_metrics = {
                p: ChurnMetrics(lines_added=0, lines_deleted=len(author_deletions), lines_churned=0, lines_stable=0, churn_ratio=0.0)
                for p in self.churn_analyzer.survival_thresholds.keys()
            }

            metrics.append(ProductivityMetrics(
                period_start=start_date,
                period_end=end_date,
                author=author,
                category=author_category,
                churn_metrics=empty_churn_metrics,
                commits_analyzed=len(author_commits),
                files_touched=len(author_files)
            ))

        return metrics
