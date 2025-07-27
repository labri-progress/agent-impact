#!/usr/bin/env python3
"""
Git Productivity Analyzer

A comprehensive tool for analyzing developer productivity based on git repository data.
Tracks lines added/deleted, code churn, and productivity metrics over time.
"""

# import git  <- REFACTORED: Removed GitPython dependency
import re
import os
import datetime
import hashlib
import argparse
import json
import csv
from collections import defaultdict
from dataclasses import dataclass, asdict
from typing import Dict, List, Set, Optional, Tuple, Iterator
import pandas as pd
import numpy as np
import pytz
# REFACTORED: Use project's standard modules
from aie.analysis.filters import FileFilter, CommitFilter
from aie.git.repository import GitRepository
from aie.utils.parallel import run_parallel
from aie.io import csv as csv_utils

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
    category: str  # NEW: commit category

    # REFACTORED: Changed 'commit' from a GitPython object to a 'commit_data' dictionary
    def __init__(self, commit_data: dict, path: str, line_num: int, content: str, category: str, type: str):
        self.commit_hash = commit_data['hash']
        self.timestamp = commit_data['date']
        self.file_path = path
        self.line_number = line_num
        self.content_hash = hashlib.md5(content.strip().encode()).hexdigest()
        self.change_type = type
        self.author = commit_data['email']
        self.category = category

    def to_dict(self):
        return {
            'commit_hash': self.commit_hash,
            'timestamp': self.timestamp.isoformat(),
            'file_path': self.file_path,
            'line_number': self.line_number,
            'content_hash': self.content_hash,
            'change_type': self.change_type,
            'author': self.author,
            'category': self.category  # NEW
        }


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
    category: str  # NEW: commit category
    lines_added: int
    lines_deleted: int
    churn_metrics: ChurnMetrics
    commits_analyzed: int
    files_touched: int

    def to_dict(self):
        return {
            'period_start': self.period_start.isoformat(),
            'period_end': self.period_end.isoformat(),
            'author': self.author,
            'category': self.category,  # NEW
            'lines_added': self.lines_added,
            'lines_deleted': self.lines_deleted,
            'churn_metrics': self.churn_metrics.to_dict(),
            'commits_analyzed': self.commits_analyzed,
            'files_touched': self.files_touched
        }


class CommitCategoryManager:
    """Manages commit categories from CSV file"""

    def __init__(self, csv_path: str = None):
        self.categories = {}  # commit_hash -> category
        self.default_category = "default"

        if csv_path:
            self.load_categories(csv_path)

    def load_categories(self, csv_path: str):
        """Load commit categories from CSV file"""
        try:
            # REFACTORED: Use aie.io.csv for reading
            data = csv_utils.read_csv(csv_path)
            if not data:
                raise ValueError("CSV file appears to be empty or malformed")

            headers = data[0].keys()
            commit_col = next((h for h in headers if 'commit' in h.lower() or 'hash' in h.lower()), None)
            category_col = next((h for h in headers if 'category' in h.lower() or 'type' in h.lower()), None)

            if not commit_col or not category_col:
                if len(headers) >= 2:
                    commit_col = list(headers)[0]
                    category_col = list(headers)[1]
                else:
                    raise ValueError("CSV must have at least 2 columns for commit hash and category")

            print(f"Using columns: commit='{commit_col}', category='{category_col}'")

            for row in data:
                commit_hash = row.get(commit_col, "").strip()
                category = row.get(category_col, "").strip()
                if commit_hash and category:
                    self.categories[commit_hash] = category

            print(f"Loaded {len(self.categories)} commit categories")

        except FileNotFoundError:
            print(f"Warning: Categories file {csv_path} not found, using default category only")
        except Exception as e:
            print(f"Warning: Error loading categories file {csv_path}: {e}")

    def get_category(self, commit_hash: str) -> str:
        """Get category for a commit hash"""
        return self.categories.get(commit_hash, self.default_category)

    def get_all_categories(self) -> Set[str]:
        """Get all categories including default"""
        categories = set(self.categories.values())
        categories.add(self.default_category)
        return categories


# REFACTORED: This class was entirely rewritten to remove GitPython.
# It now uses `aie.git.repository.GitRepository` to run `git diff-tree`
# and parses the raw text output, which is much more performant.
class DiffProcessor:
    """Processes git diffs to extract line changes"""

    def __init__(self, file_filter: FileFilter, category_manager: CommitCategoryManager):
        self.file_filter = file_filter
        self.category_manager = category_manager

    def process_commit(self, commit_data: dict, repo: GitRepository) -> List[LineChange]:
        """Process a single commit and return line changes"""
        changes = []
        category = self.category_manager.get_category(commit_data['hash'])
        
        try:
            # REFACTORED: Construct a raw `git diff-tree` command.
            # -b ignores changes in whitespace amount, matching original script's behavior.
            diff_command = ['diff-tree', '--patch', '--no-renames', '-b']
            if not commit_data['parents']:
                # This is a root commit (the first commit in the repo).
                diff_command.extend(['--root', commit_data['hash']])
            else:
                # This is a regular commit, diff against its first parent.
                diff_command.extend([commit_data['parents'][0], commit_data['hash']])

            # REFACTORED: Run the command using the GitRepository wrapper.
            diff_output = repo.run_command(diff_command)
            changes.extend(self._parse_diff_text(diff_output, commit_data, category))

        except Exception as e:
            print(f"Warning: Error processing commit {commit_data['hash']}: {e}")
            return []

        return changes

    def _parse_diff_text(self, diff_text: str, commit_data: dict, category: str) -> List[LineChange]:
        """
        Parse the raw text output of a git diff command.
        A single diff can contain changes for multiple files.
        """
        changes = []
        
        # A new file diff in the output starts with 'diff --git a/...'.
        # We split the full output by this delimiter to process one file at a time.
        file_diffs = re.split(r'\ndiff --git ', diff_text)

        for file_diff in file_diffs:
            if not file_diff.strip():
                continue

            try:
                lines = file_diff.split('\n')
                # Extract file path from a line like '--- a/path/to/file' or '+++ b/path/to/file'
                file_path = None
                for line in lines:
                    if line.startswith('+++ b/'):
                        file_path = line[6:]
                        break
                    elif line.startswith('--- a/'):
                        file_path = line[6:]
                
                if not file_path or not self.file_filter.should_include_file(file_path):
                    continue

                changes.extend(self._parse_diff_lines(
                    lines, commit_data, category, file_path))

            except Exception as e:
                print(f"Warning: Error parsing a file diff for commit {commit_data['hash']}: {e}")

        return changes

    # REFACTORED: This method now parses raw diff lines instead of a GitPython object.
    # The core logic of parsing hunk headers and +/- lines remains the same.
    def _parse_diff_lines(self, diff_lines: List[str], commit_data: dict, category: str, file_path: str) -> List[LineChange]:
        """Parse individual diff lines from a file's diff text"""
        changes = []
        current_line_a = 0
        current_line_b = 0

        for line in diff_lines:
            if line.startswith('@@'):
                # Parse hunk header (e.g., "@@ -1,5 +1,6 @@") to get line numbers.
                hunk_match = re.match(
                    r'@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@', line)
                if hunk_match:
                    current_line_a = int(hunk_match.group(1))
                    current_line_b = int(hunk_match.group(2))
            elif line.startswith('+') and not line.startswith('+++'):
                # This is an added line.
                content = line[1:].strip()
                if content:  # Skip empty lines
                    changes.append(LineChange(
                        commit_data, file_path, current_line_b, content, category, 'added'))
                current_line_b += 1
            elif line.startswith('-') and not line.startswith('---'):
                # This is a deleted line.
                content = line[1:].strip()
                if content:  # Skip empty lines
                    changes.append(LineChange(
                        commit_data, file_path, current_line_a, content, category, 'deleted'))
                current_line_a += 1
            elif line.startswith(' '):
                # This is a context line (unchanged).
                current_line_a += 1
                current_line_b += 1
        
        return changes


class ChurnAnalyzer:
    """Analyzes code churn over time"""

    def __init__(self, survival_threshold_days: int = 7):
        self.survival_threshold = datetime.timedelta(
            days=survival_threshold_days)
        # content_hash -> List[LineChange]
        self.line_history = defaultdict(list)
        self.changes_by_author = defaultdict(
            list)  # author -> List[LineChange]
        self.changes_by_category = defaultdict(
            list)  # category -> List[LineChange]
        self.changes_by_author_category = defaultdict(
            lambda: defaultdict(list))  # author -> category -> List[LineChange]

    def add_changes(self, changes: List[LineChange]):
        """Add line changes to churn analysis"""
        for change in changes:
            self.line_history[change.content_hash].append(change)
            self.changes_by_author[change.author].append(change)
            self.changes_by_category[change.category].append(change)
            self.changes_by_author_category[change.author][change.category].append(
                change)

    def calculate_churn_metrics(self, start_date: datetime.datetime, end_date: datetime.datetime, author: str = None, category: str = None) -> ChurnMetrics:
        """Calculate churn metrics for a time period"""
        lines_added = 0
        lines_deleted = 0
        lines_churned = 0
        lines_stable = 0

        # Get changes for the period and author
        relevant_changes = []

        if author and category:
            candidate_changes = self.changes_by_author_category.get(
                author, {}).get(category, [])
        elif author:
            candidate_changes = self.changes_by_author.get(author, [])
        elif category:
            candidate_changes = self.changes_by_category.get(category, [])
        else:
            candidate_changes = []
            for author_changes in self.changes_by_author.values():
                candidate_changes.extend(author_changes)

        # Filter by date range
        for change in candidate_changes:
            if start_date <= change.timestamp <= end_date:
                relevant_changes.append(change)

        # Count additions and deletions
        for change in relevant_changes:
            if change.change_type == 'added':
                lines_added += 1
            elif change.change_type == 'deleted':
                lines_deleted += 1

        # Calculate churn for added lines
        added_content_hashes = set()
        for change in relevant_changes:
            if change.change_type == 'added':
                added_content_hashes.add(change.content_hash)

        # Check which added lines were later deleted (churned)
        for content_hash in added_content_hashes:
            all_changes_for_content = self.line_history[content_hash]

            # Find the first addition in our period
            period_additions = [c for c in all_changes_for_content
                                if c.change_type == 'added' and start_date <= c.timestamp <= end_date]

            # Filter by author and category if specified
            if author:
                period_additions = [
                    c for c in period_additions if c.author == author]
            if category:
                period_additions = [
                    c for c in period_additions if c.category == category]

            if not period_additions:
                continue

            first_addition = min(period_additions, key=lambda x: x.timestamp)

            # Look for deletions of the same content after the addition
            later_deletions = [c for c in all_changes_for_content
                               if c.change_type == 'deleted' and c.timestamp > first_addition.timestamp]

            if later_deletions:
                earliest_deletion = min(
                    later_deletions, key=lambda x: x.timestamp)
                time_survived = earliest_deletion.timestamp - \
                    first_addition.timestamp

                if time_survived <= self.survival_threshold:
                    lines_churned += 1
                else:
                    lines_stable += 1
            else:
                # Line still exists, check if it's been long enough to be considered stable
                # Use timezone-aware datetime for comparison
                now = datetime.datetime.now(
                    tz=first_addition.timestamp.tzinfo) if first_addition.timestamp.tzinfo else datetime.datetime.now()
                time_since_addition = now - first_addition.timestamp
                if time_since_addition > self.survival_threshold:
                    lines_stable += 1

        # Calculate churn ratio
        total_lines = lines_added + lines_deleted
        churn_ratio = lines_churned / total_lines if total_lines > 0 else 0.0

        return ChurnMetrics(
            lines_added=lines_added,
            lines_deleted=lines_deleted,
            lines_churned=lines_churned,
            lines_stable=lines_stable,
            churn_ratio=churn_ratio
        )


class GitProductivityAnalyzer:
    """Main analyzer class that coordinates all components"""

    def __init__(self, repo_path: str, churn_threshold_days: int = 7, max_lines_threshold: int = None, categories_csv: str = None):
        self.repo_path = repo_path
        # REFACTORED: Initialize our own GitRepository wrapper instead of GitPython's Repo.
        self.repo = GitRepository(repo_path)
        self.file_filter = FileFilter()
        self.commit_filter = CommitFilter()
        self.category_manager = CommitCategoryManager(categories_csv)
        self.diff_processor = DiffProcessor(
            self.file_filter, self.category_manager)
        self.churn_analyzer = ChurnAnalyzer(churn_threshold_days)
        self.max_lines_threshold = max_lines_threshold

    def _make_timezone_aware(self, dt: datetime.datetime, reference_tz=None) -> datetime.datetime:
        """Make a datetime timezone-aware, using reference timezone if provided"""
        if dt.tzinfo is not None:
            return dt

        if reference_tz:
            return dt.replace(tzinfo=reference_tz)
        else:
            # Use UTC as default
            return dt.replace(tzinfo=pytz.UTC)

    # REFACTORED: This method now gets a sample commit from our own get_commit_info method.
    def _ensure_compatible_datetimes(self, start_date: datetime.datetime, end_date: datetime.datetime) -> Tuple[datetime.datetime, datetime.datetime]:
        """Ensure start and end dates are compatible with commit timestamps"""
        try:
            # Get one commit to determine the timezone used in the repo.
            sample_commits = self.repo.get_commit_info(include_merges=True)
            if not sample_commits:
                 # If no commits, just make the provided dates timezone-aware with UTC.
                 return self._make_timezone_aware(start_date), self._make_timezone_aware(end_date)
            
            reference_tz = sample_commits[0]['date'].tzinfo
        except Exception:
            reference_tz = pytz.UTC # Fallback to UTC

        # Make both dates timezone-aware using the same timezone
        start_date = self._make_timezone_aware(start_date, reference_tz)
        end_date = self._make_timezone_aware(end_date, reference_tz)

        return start_date, end_date

    def _process_commit_worker(self, commit_data: dict) -> List[LineChange]:
        """Worker function for parallel processing of a single commit."""
        if self.commit_filter.should_include_commit(commit_data):
            changes = self.diff_processor.process_commit(commit_data, self.repo)
            # Check if commit exceeds threshold
            if self.max_lines_threshold and len(changes) > self.max_lines_threshold:
                self._print_large_commit_details(commit_data, changes)
                return [] # Return empty list for excluded commits
            return changes
        return []

    def analyze_repository(self, start_date: datetime.datetime = None, end_date: datetime.datetime = None,
                           author: str = None, period_days: int = 7, max_workers: int = 4, main_branch_only: bool = False) -> List[ProductivityMetrics]:
        """Analyze repository and return productivity metrics"""

        if end_date is None:
            end_date = datetime.datetime.now()
        if start_date is None:
            start_date = end_date - \
                datetime.timedelta(days=365)  # Default to 1 year

        start_date, end_date = self._ensure_compatible_datetimes(start_date, end_date)

        print(f"Analyzing repository from {start_date.date()} to {end_date.date()}")
        print(f"Repository: {self.repo_path}")
        if self.max_lines_threshold:
            print(f"Max lines threshold: {self.max_lines_threshold} (commits exceeding this will be excluded)")
        
        if main_branch_only:
            print("Analyzing main branch only.")

        all_commits = self.repo.get_commit_info(start_date=start_date, end_date=end_date, all_branches=not main_branch_only)
        
        # REFACTORED: Parallelize commit processing
        print(f"Processing {len(all_commits)} commits in parallel...")
        results = run_parallel(
            self._process_commit_worker,
            all_commits,
            max_workers=max_workers,
            description="Processing Commits"
        )

        # Flatten the list of lists into a single list of changes
        all_changes = [change for change_list in results if change_list for change in change_list]
        
        commits_processed = len([res for res in results if res])
        commits_excluded = len(all_commits) - commits_processed

        print(f"Processed {commits_processed} commits, found {len(all_changes)} line changes")
        if commits_excluded > 0:
            print(f"Excluded {commits_excluded} commits (filtered or exceeded size threshold)")

        self.churn_analyzer.add_changes(all_changes)

        metrics = []
        current_date = start_date
        while current_date < end_date:
            period_end = min(current_date + datetime.timedelta(days=period_days), end_date)
            period_changes = [c for c in all_changes if current_date <= c.timestamp <= period_end]

            authors_in_period = [author] if author else list(set(c.author for c in period_changes))
            categories_in_period = set(c.category for c in period_changes)

            for author_name in authors_in_period:
                for category in categories_in_period:
                    author_category_changes = [c for c in period_changes if c.author == author_name and c.category == category]
                    if not author_category_changes:
                        continue

                    churn_metrics = self.churn_analyzer.calculate_churn_metrics(current_date, period_end, author_name, category)
                    files_touched = len(set(c.file_path for c in author_category_changes))
                    commits_in_period = len(set(c.commit_hash for c in author_category_changes))

                    metrics.append(ProductivityMetrics(
                        period_start=current_date,
                        period_end=period_end,
                        author=author_name,
                        category=category,
                        lines_added=churn_metrics.lines_added,
                        lines_deleted=churn_metrics.lines_deleted,
                        churn_metrics=churn_metrics,
                        commits_analyzed=commits_in_period,
                        files_touched=files_touched
                    ))
            current_date = period_end
        return metrics

    # REFACTORED: This method now accepts a commit_data dictionary.
    def _print_large_commit_details(self, commit_data: dict, changes: List[LineChange]):
        """Print details about commits that exceed the threshold"""
        files_by_change_count = defaultdict(lambda: {'added': 0, 'deleted': 0})

        for change in changes:
            files_by_change_count[change.file_path][change.change_type] += 1

        # Sort files by total changes
        sorted_files = sorted(files_by_change_count.items(),
                              key=lambda x: x[1]['added'] + x[1]['deleted'],
                              reverse=True)

        print(f"\n⚠️  LARGE COMMIT EXCLUDED: {commit_data['hash'][:8]}")
        print(f"   Author: {commit_data['email']}")
        print(
            f"   Date: {commit_data['date'].strftime('%Y-%m-%d %H:%M:%S')}")
        print(
            f"   Message: {commit_data['message'].strip()[:100]}{'...' if len(commit_data['message'].strip()) > 100 else ''}")
        print(f"   Total line changes: {len(changes)}")
        print(f"   Files affected ({len(sorted_files)} total):")

        # Show top 10 files with most changes
        for i, (file_path, counts) in enumerate(sorted_files[:10]):
            total_changes = counts['added'] + counts['deleted']
            print(
                f"     {i+1:2d}. {file_path} (+{counts['added']}, -{counts['deleted']}) = {total_changes} total")

        if len(sorted_files) > 10:
            remaining = len(sorted_files) - 10
            print(f"     ... and {remaining} more files")
        print()

    def export_to_csv(self, metrics: List[ProductivityMetrics], filename: str):
        """Export metrics to CSV file"""
        if not metrics:
            print("No metrics to export.")
            return
        
        # REFACTORED: Use aie.io.csv for writing
        headers = [
            'period_start', 'period_end', 'author', 'category',
            'lines_added', 'lines_deleted', 'lines_churned',
            'lines_stable', 'churn_ratio', 'commits_analyzed', 'files_touched'
        ]
        data_to_write = []
        for m in metrics:
            data_to_write.append({
                'period_start': m.period_start.isoformat(),
                'period_end': m.period_end.isoformat(),
                'author': m.author,
                'category': m.category,
                'lines_added': m.lines_added,
                'lines_deleted': m.lines_deleted,
                'lines_churned': m.churn_metrics.lines_churned,
                'lines_stable': m.churn_metrics.lines_stable,
                'churn_ratio': m.churn_metrics.churn_ratio,
                'commits_analyzed': m.commits_analyzed,
                'files_touched': m.files_touched
            })
        
        csv_utils.write_csv(filename, data_to_write, headers=headers)
        print(f"Exported {len(data_to_write)} records to {filename}")


    def export_to_json(self, metrics: List[ProductivityMetrics], filename: str):
        """Export metrics to JSON file"""
        data = [m.to_dict() for m in metrics]
        with open(filename, 'w') as f:
            json.dump(data, f, indent=2)
        print(f"Exported {len(data)} records to {filename}")

    def print_summary(self, metrics: List[ProductivityMetrics]):
        """Print a summary of the metrics"""
        if not metrics:
            print("No metrics to display")
            return

        df = pd.DataFrame([{
            'author': m.author,
            'category': m.category,  # NEW
            'lines_added': m.lines_added,
            'lines_deleted': m.lines_deleted,
            'churn_ratio': m.churn_metrics.churn_ratio,
            'commits': m.commits_analyzed,
            'files_touched': m.files_touched
        } for m in metrics])

        print("\n=== PRODUCTIVITY SUMMARY ===")
        if metrics:
            print(
                f"Analysis period: {metrics[0].period_start.date()} to {metrics[-1].period_end.date()}")
        print(f"Total records: {len(metrics)}")

        # Get all categories
        all_categories = sorted(df['category'].unique())
        print(f"Categories found: {', '.join(all_categories)}")

        print("\n--- By Author and Category ---")
        author_category_stats = df.groupby(['author', 'category']).agg({
            'lines_added': 'sum',
            'lines_deleted': 'sum',
            'churn_ratio': 'mean',
            'commits': 'sum',
            'files_touched': 'sum'
        }).round(3)

        # Sort by total lines changed
        author_category_stats['total_lines'] = author_category_stats['lines_added'] + \
            author_category_stats['lines_deleted']
        author_category_stats = author_category_stats.sort_values(
            'total_lines', ascending=False)

        print(author_category_stats.to_string())

        print("\n--- By Category ---")
        category_stats = df.groupby('category').agg({
            'lines_added': 'sum',
            'lines_deleted': 'sum',
            'churn_ratio': 'mean',
            'commits': 'sum',
            'files_touched': 'sum'
        }).round(3)

        category_stats['total_lines'] = category_stats['lines_added'] + \
            category_stats['lines_deleted']
        category_stats = category_stats.sort_values(
            'total_lines', ascending=False)

        print(category_stats.to_string())

        print("\n--- By Author (All Categories) ---")
        author_stats = df.groupby('author').agg({
            'lines_added': 'sum',
            'lines_deleted': 'sum',
            'churn_ratio': 'mean',
            'commits': 'sum',
            'files_touched': 'sum'
        }).round(3)

        author_stats['total_lines'] = author_stats['lines_added'] + \
            author_stats['lines_deleted']
        author_stats = author_stats.sort_values('total_lines', ascending=False)

        print(author_stats.to_string())

        print("\n--- Overall Statistics ---")
        print(f"Total lines added: {df['lines_added'].sum():,}")
        print(f"Total lines deleted: {df['lines_deleted'].sum():,}")
        print(f"Average churn ratio: {df['churn_ratio'].mean():.3f}")
        print(f"Total commits analyzed: {df['commits'].sum():,}")
        print(f"Total files touched: {df['files_touched'].sum():,}")


def main():
    parser = argparse.ArgumentParser(
        description='Analyze Git repository productivity')
    parser.add_argument('repo_path', help='Path to the Git repository')
    parser.add_argument('--start-date', type=str,
                        help='Start date (YYYY-MM-DD)')
    parser.add_argument('--end-date', type=str, help='End date (YYYY-MM-DD)')
    parser.add_argument('--author', type=str,
                        help='Filter by specific author email')
    parser.add_argument('--churn-days', type=int, default=7,
                        help='Days threshold for churn analysis')
    parser.add_argument('--period-days', type=int, default=7,
                        help='Days per analysis period')
    parser.add_argument('--max-lines', type=int,
                        help='Maximum lines changed per commit (commits exceeding this will be excluded)')
    parser.add_argument('--max-workers', type=int, default=4,
                        help='Maximum number of parallel workers for commit processing')
    parser.add_argument('--main-branch-only', action='store_true',
                        help='Only analyze the main branch (master/main)')
    parser.add_argument('--categories-csv', type=str,
                        help='CSV file with commit categories (commit_hash,category)')  # NEW
    parser.add_argument('--output-csv', type=str,
                        help='Export results to CSV file')
    parser.add_argument('--output-json', type=str,
                        help='Export results to JSON file')

    args = parser.parse_args()

    # Parse dates
    start_date = None
    end_date = None

    if args.start_date:
        start_date = datetime.datetime.strptime(args.start_date, '%Y-%m-%d')
    if args.end_date:
        end_date = datetime.datetime.strptime(args.end_date, '%Y-%m-%d')

    # Create analyzer
    analyzer = GitProductivityAnalyzer(
        args.repo_path, args.churn_days, args.max_lines, args.categories_csv)

    # Analyze repository
    metrics = analyzer.analyze_repository(
        start_date=start_date,
        end_date=end_date,
        author=args.author,
        period_days=args.period_days,
        max_workers=args.max_workers,
        main_branch_only=args.main_branch_only
    )

    # Print summary
    analyzer.print_summary(metrics)

    # Export if requested
    if args.output_csv:
        analyzer.export_to_csv(metrics, args.output_csv)

    if args.output_json:
        analyzer.export_to_json(metrics, args.output_json)


if __name__ == '__main__':
    main()
