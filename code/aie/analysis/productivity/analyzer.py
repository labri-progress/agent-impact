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
                category = row.get(category_col, "").strip().lower()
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


class FileAttributionAnalyzer:
    """Analyzes code attribution at the file level based on original authorship."""

    def __init__(self, repo, categories_csv: str, max_lines_threshold: int = None):
        self.repo = repo
        self.category_manager = CommitCategoryManager(categories_csv)
        self.file_filter = FileFilter()
        self.commit_filter = CommitFilter()
        self.diff_processor = DiffProcessor(self.file_filter)
        self.max_lines_threshold = max_lines_threshold
        
        self.line_origins: Dict[str, str] = {}
        self.file_metrics = defaultdict(self._init_file_metrics)

    def _init_file_metrics(self):
        return {
            'file_path': "",
            'current_total_lines': 0,
            'creation_timestamp': None,
            'last_modification_timestamp': None,
            'total_commits': set(),
            'unique_authors': set(),
            'lines_added': 0,
            'lines_deleted': 0,
            'lines_human_originated': 0,
            'lines_ai_originated': 0,
            'lines_bot_originated': 0,
            'lines_default_originated': 0,
            'ai_lines_deleted_by_human': 0,
            'ai_lines_deleted_by_bot': 0,
            'ai_lines_deleted_by_default': 0,
            'human_lines_deleted_by_ai': 0,
            'human_lines_deleted_by_bot': 0,
            'human_lines_deleted_by_default': 0,
            'bot_lines_deleted_by_human': 0,
            'bot_lines_deleted_by_ai': 0,
            'bot_lines_deleted_by_default': 0,
            'default_lines_deleted_by_human': 0,
            'default_lines_deleted_by_ai': 0,
            'default_lines_deleted_by_bot': 0,
        }

    def analyze_repository_files(self, start_date: datetime.datetime, end_date: datetime.datetime, main_branch_only: bool) -> List[Dict]:
        # Get all commits up to the end date to build a complete history of line origins
        all_commits = self.repo.get_commit_info(
            all_branches=not main_branch_only, include_merges=False, end_date=end_date)

        for commit in sorted(all_commits, key=lambda c: c['date']):
            # Determine if the commit should be included for metric aggregation
            should_aggregate_metrics = (
                self.commit_filter.should_include_commit(commit) and
                commit['date'] >= start_date
            )

            category = self.category_manager.get_category(commit['hash'])
            changes = self.diff_processor.process_commit(commit, self.repo, category)

            if self.max_lines_threshold and len(changes) > self.max_lines_threshold:
                continue

            for change in changes:
                self._process_line_change(change, should_aggregate_metrics)

        return self._finalize_metrics()

    def _process_line_change(self, change, should_aggregate_metrics: bool):
        file_path = change.file_path
        metrics = self.file_metrics[file_path]
        
        # Standardize category names to lowercase for consistent keying
        commit_category = change.category.lower()

        # --- Always update the current state of the file ---
        metrics['file_path'] = file_path
        if not metrics['creation_timestamp']:
            metrics['creation_timestamp'] = change.timestamp
        metrics['last_modification_timestamp'] = change.timestamp

        if change.change_type == 'added':
            metrics['current_total_lines'] += 1
            
            if change.content_hash not in self.line_origins:
                self.line_origins[change.content_hash] = commit_category.lower()
            
            origin_category = self.line_origins[change.content_hash]
            # Ensure origin_category is lowercase before using as key
            origin_category = origin_category.lower()
            metrics[f'lines_{origin_category}_originated'] += 1
            if change.file_path == 'system-prompt-architect.md':
                print(f"DEBUG: ADDED - File: {change.file_path}, Commit: {change.commit_hash[:7]}, Line Hash: {change.content_hash[:7]}, Origin: {origin_category}, Current Total: {metrics['current_total_lines']}, Originated Count: {metrics[f'lines_{origin_category}_originated']}")


        elif change.change_type == 'deleted':
            metrics['current_total_lines'] -= 1
            
            origin_category = self.line_origins.get(change.content_hash)
            if origin_category:
                origin_category = origin_category.lower()
                if change.file_path == 'system-prompt-architect.md':
                    print(f"DEBUG: DELETED - File: {change.file_path}, Commit: {change.commit_hash[:7]}, Line Hash: {change.content_hash[:7]}, Origin: {origin_category}, Current Total: {metrics['current_total_lines']}, Originated Count (before): {metrics[f'lines_{origin_category}_originated']}")
                metrics[f'lines_{origin_category}_originated'] -= 1
                if change.file_path == 'system-prompt-architect.md':
                    print(f"DEBUG: DELETED - File: {change.file_path}, Commit: {change.commit_hash[:7]}, Line Hash: {change.content_hash[:7]}, Origin: {origin_category}, Current Total: {metrics['current_total_lines']}, Originated Count (after): {metrics[f'lines_{origin_category}_originated']}")
                
                if should_aggregate_metrics and origin_category != commit_category:
                    metrics[f'{origin_category}_lines_deleted_by_{commit_category}'] += 1

        # --- Update historical aggregate metrics only if the commit is in scope ---
        if should_aggregate_metrics:
            metrics['total_commits'].add(change.commit_hash)
            metrics['unique_authors'].add(change.author)

            if change.change_type == 'added':
                metrics['lines_added'] += 1
            elif change.change_type == 'deleted':
                metrics['lines_deleted'] += 1

    def _finalize_metrics(self) -> List[Dict]:
        final_results = []
        for file_path, metrics in self.file_metrics.items():
            # Convert sets to counts
            metrics['total_commits'] = len(metrics['total_commits'])
            metrics['unique_authors'] = len(metrics['unique_authors'])

            # Calculate percentages
            total_lines = metrics['current_total_lines']
            if total_lines > 0:
                metrics['pct_human_originated'] = (metrics['lines_human_originated'] / total_lines) * 100
                metrics['pct_ai_originated'] = (metrics['lines_ai_originated'] / total_lines) * 100
                metrics['pct_bot_originated'] = (metrics['lines_bot_originated'] / total_lines) * 100
            else:
                metrics['pct_human_originated'] = 0
                metrics['pct_ai_originated'] = 0
                metrics['pct_bot_originated'] = 0
            
            # Format timestamps
            if metrics['creation_timestamp']:
                metrics['creation_timestamp'] = metrics['creation_timestamp'].isoformat()
            if metrics['last_modification_timestamp']:
                metrics['last_modification_timestamp'] = metrics['last_modification_timestamp'].isoformat()

            final_results.append(metrics)
        return final_results