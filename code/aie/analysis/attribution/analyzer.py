# code/aie/analysis/attribution/analyzer.py
import datetime
import pytz
from collections import defaultdict
from typing import List, Dict

from aie.analysis.filters import FileFilter, CommitFilter
from aie.analysis.productivity.processor import DiffProcessor
from aie.analysis.productivity.category import CommitCategoryManager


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
            diff_results = self.diff_processor.process_commit(commit, self.repo, category)
            
            commit_line_changes = [lc for result in diff_results for lc in result.line_changes]

            if self.max_lines_threshold and len(commit_line_changes) > self.max_lines_threshold:
                continue

            for change in commit_line_changes:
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