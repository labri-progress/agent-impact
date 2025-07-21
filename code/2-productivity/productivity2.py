#!/usr/bin/env python3
"""
Git Productivity Analyzer - Optimized Version

A comprehensive tool for analyzing developer productivity based on git repository data.
Tracks lines added/deleted, code churn, and productivity metrics over time.
"""

import git
import re
import os
import datetime
import hashlib
import argparse
import json
import multiprocessing
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import defaultdict
from dataclasses import dataclass, asdict
from typing import Dict, List, Set, Optional, Tuple, Iterator
import pandas as pd
import numpy as np
import pytz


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
    
    def to_dict(self):
        return {
            'commit_hash': self.commit_hash,
            'timestamp': self.timestamp.isoformat(),
            'file_path': self.file_path,
            'line_number': self.line_number,
            'content_hash': self.content_hash,
            'change_type': self.change_type,
            'author': self.author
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
            'lines_added': self.lines_added,
            'lines_deleted': self.lines_deleted,
            'churn_metrics': self.churn_metrics.to_dict(),
            'commits_analyzed': self.commits_analyzed,
            'files_touched': self.files_touched
        }


class FileFilter:
    """Handles filtering of auto-generated and unwanted files"""
    
    def __init__(self):
        self.excluded_extensions = frozenset({
            # Generated code
            '.min.js', '.min.css', '.bundle.js', '.chunk.js', '.vendor.js',
            '.d.ts', '.pb.go', '.pb.js', '.pb.cc', '.pb.h',
            '.pb2.py', '.pb2_grpc.py', '.thrift.py', '.thrift.go', '.thrift.js',
            # Build artifacts
            '.o', '.obj', '.exe', '.dll', '.so', '.dylib', '.a', '.lib',
            '.class', '.jar', '.war', '.ear', '.pyc', '.pyo', '.pyd',
            '.wasm', '.bc', '.ll', '.s', '.asm', '.beam', '.cmi', '.cmo', '.cmx',
            '.hi', '.dyn_hi', '.dyn_o',
            # Assets
            '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.svg', '.ico', '.webp',
            '.mp4', '.avi', '.mov', '.wmv', '.flv', '.mp3', '.wav', '.ogg',
            '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
            '.zip', '.tar', '.gz', '.rar', '.7z', '.bz2', '.xz',
            '.ttf', '.otf', '.woff', '.woff2', '.eot',
            # Lock files
            '.lock', '.sum', '.resolved'
        })
        
        self.excluded_directories = frozenset({
            'node_modules', 'vendor', 'third_party', 'external',
            'build', 'dist', 'out', 'target', 'bin', 'obj', '.build',
            'generated', 'gen', 'auto', 'codegen',
            '__pycache__', '.pytest_cache', '.coverage', '.tox',
            '.git', '.svn', '.hg', '.bzr',
            '.idea', '.vscode', '.vs', '.settings',
            'bower_components', 'jspm_packages',
            'Pods', 'DerivedData', 'site-packages',
            'cmake-build-debug', 'cmake-build-release', '.cmake',
            'META-INF', 'WEB-INF', 'classes',
            '.bundle', '.gem', 'pkg'
        })
        
        # Compile patterns once for better performance
        self.excluded_patterns = [
            re.compile(pattern, re.IGNORECASE) for pattern in [
                r'.*\.generated\..*',
                r'.*\.gen\..*',
                r'.*\.auto\..*',
                r'.*_pb2\.py$',
                r'.*_pb2_grpc\.py$',
                r'.*\.pb\.go$',
                r'package-lock\.json$',
                r'yarn\.lock$',
                r'Gemfile\.lock$',
                r'composer\.lock$',
                r'go\.sum$',
                r'Cargo\.lock$',
                r'.*\.designer\.cs$',
                r'.*\.resx$',
                r'AssemblyInfo\.cs$',
                r'R\.java$',
                r'BuildConfig\.java$',
                r'.*\.xcassets/.*',
                r'.*\.storyboard$',
                r'.*\.xib$',
                r'Makefile\.in$',
                r'configure$',
                r'config\.h\.in$'
            ]
        ]
    
    def should_include_file(self, file_path: str) -> bool:
        """Determine if a file should be included in analysis"""
        if not file_path:
            return False
            
        # Check extension
        _, ext = os.path.splitext(file_path)
        if ext.lower() in self.excluded_extensions:
            return False
        
        # Check directory components
        path_parts = file_path.split('/')
        if any(part in self.excluded_directories for part in path_parts):
            return False
        
        # Check patterns
        for pattern in self.excluded_patterns:
            if pattern.match(file_path):
                return False
        
        return True


class CommitFilter:
    """Handles filtering of unwanted commits"""
    
    def __init__(self):
        # Compile patterns once for better performance
        self.bot_patterns = [
            re.compile(pattern, re.IGNORECASE) for pattern in [
                r'.*bot.*@.*',
                r'.*ci.*@.*',
                r'noreply@github\.com',
                r'.*automated.*@.*',
                r'.*dependabot.*@.*',
                r'.*renovate.*@.*'
            ]
        ]
        
        self.message_patterns = [
            re.compile(pattern, re.IGNORECASE) for pattern in [
                r'^Revert\s+',
                r'^Merge\s+',
                r'^Update dependencies',
                r'^Bump version',
                r'^Auto-format',
                r'^Automatic\s+',
                r'^Release v\d+\.\d+\.\d+',
                r'^Version bump',
                r'^Merge pull request',
                r'^Merge branch',
                r'^\[skip ci\]',
                r'^\[ci skip\]',
                r'^Update\s+.*\.lock$',
                r'^Regenerate\s+',
                r'^Auto-update\s+'
            ]
        ]
    
    def should_include_commit(self, commit) -> bool:
        """Determine if a commit should be included in analysis"""
        # Skip merge commits
        if len(commit.parents) > 1:
            return False
        
        # Check author email patterns
        author_email = commit.author.email.lower()
        for pattern in self.bot_patterns:
            if pattern.match(author_email):
                return False
        
        # Check commit message patterns
        message = commit.message.strip()
        for pattern in self.message_patterns:
            if pattern.match(message):
                return False
        
        return True


class DiffProcessor:
    """Processes git diffs to extract line changes"""
    
    def __init__(self, file_filter: FileFilter):
        self.file_filter = file_filter
        # Compile hunk header pattern once
        self.hunk_pattern = re.compile(r'@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@')
    
    def process_commit(self, commit_data: tuple) -> List[LineChange]:
        """Process a single commit and return line changes"""
        commit_hash, author_email, timestamp, is_first_commit, diff_data = commit_data
        changes = []
        
        try:
            if is_first_commit:
                # First commit - all lines are additions
                for file_path, content in diff_data:
                    if self.file_filter.should_include_file(file_path):
                        changes.extend(self._parse_initial_commit_file(
                            file_path, content, commit_hash, author_email, timestamp
                        ))
            else:
                # Regular commit - process diff
                for file_path, diff_text in diff_data:
                    if file_path and self.file_filter.should_include_file(file_path):
                        changes.extend(self._parse_diff_lines(
                            file_path, diff_text, commit_hash, author_email, timestamp
                        ))
        
        except Exception as e:
            print(f"Warning: Error processing commit {commit_hash}: {e}")
            return []
        
        return changes
    
    def _parse_initial_commit_file(self, file_path: str, content: str, 
                                  commit_hash: str, author_email: str, timestamp: datetime.datetime) -> List[LineChange]:
        """Parse files in the initial commit"""
        changes = []
        
        try:
            for line_num, line in enumerate(content.split('\n'), 1):
                content_stripped = line.strip()
                if content_stripped:  # Skip empty lines
                    changes.append(LineChange(
                        commit_hash=commit_hash,
                        timestamp=timestamp,
                        file_path=file_path,
                        line_number=line_num,
                        content_hash=hashlib.md5(content_stripped.encode()).hexdigest(),
                        change_type='added',
                        author=author_email
                    ))
        except Exception as e:
            print(f"Warning: Error parsing initial commit file {file_path}: {e}")
        
        return changes
    
    def _parse_diff_lines(self, file_path: str, diff_text: str, 
                         commit_hash: str, author_email: str, timestamp: datetime.datetime) -> List[LineChange]:
        """Parse individual diff lines"""
        changes = []
        
        try:
            current_line_a = 0
            current_line_b = 0
            
            for line in diff_text.split('\n'):
                if line.startswith('@@'):
                    # Parse hunk header to get line numbers
                    match = self.hunk_pattern.match(line)
                    if match:
                        current_line_a = int(match.group(1))
                        current_line_b = int(match.group(2))
                elif line.startswith('+') and not line.startswith('+++'):
                    # Added line
                    content = line[1:].strip()
                    if content:  # Skip empty lines
                        changes.append(LineChange(
                            commit_hash=commit_hash,
                            timestamp=timestamp,
                            file_path=file_path,
                            line_number=current_line_b,
                            content_hash=hashlib.md5(content.encode()).hexdigest(),
                            change_type='added',
                            author=author_email
                        ))
                    current_line_b += 1
                elif line.startswith('-') and not line.startswith('---'):
                    # Deleted line
                    content = line[1:].strip()
                    if content:  # Skip empty lines
                        changes.append(LineChange(
                            commit_hash=commit_hash,
                            timestamp=timestamp,
                            file_path=file_path,
                            line_number=current_line_a,
                            content_hash=hashlib.md5(content.encode()).hexdigest(),
                            change_type='deleted',
                            author=author_email
                        ))
                    current_line_a += 1
                elif line.startswith(' '):
                    # Context line
                    current_line_a += 1
                    current_line_b += 1
        
        except Exception as e:
            print(f"Warning: Error parsing diff for {file_path}: {e}")
        
        return changes


class ChurnAnalyzer:
    """Analyzes code churn over time"""
    
    def __init__(self, survival_threshold_days: int = 7):
        self.survival_threshold = datetime.timedelta(days=survival_threshold_days)
        self.line_history = defaultdict(list)  # content_hash -> List[LineChange]
        self.changes_by_author = defaultdict(list)  # author -> List[LineChange]
    
    def add_changes(self, changes: List[LineChange]):
        """Add line changes to churn analysis"""
        for change in changes:
            self.line_history[change.content_hash].append(change)
            self.changes_by_author[change.author].append(change)
    
    def calculate_churn_metrics(self, start_date: datetime.datetime, end_date: datetime.datetime, author: str = None) -> ChurnMetrics:
        """Calculate churn metrics for a time period"""
        lines_added = 0
        lines_deleted = 0
        lines_churned = 0
        lines_stable = 0
        
        # Get changes for the period and author
        if author:
            candidate_changes = self.changes_by_author.get(author, [])
        else:
            candidate_changes = []
            for author_changes in self.changes_by_author.values():
                candidate_changes.extend(author_changes)
        
        # Filter by date range
        relevant_changes = [change for change in candidate_changes 
                          if start_date <= change.timestamp <= end_date]
        
        # Count additions and deletions
        for change in relevant_changes:
            if change.change_type == 'added':
                lines_added += 1
            elif change.change_type == 'deleted':
                lines_deleted += 1
        
        # Calculate churn for added lines
        added_content_hashes = {change.content_hash for change in relevant_changes 
                              if change.change_type == 'added'}
        
        # Check which added lines were later deleted (churned)
        for content_hash in added_content_hashes:
            all_changes_for_content = self.line_history[content_hash]
            
            # Find the first addition in our period
            period_additions = [c for c in all_changes_for_content 
                              if c.change_type == 'added' and start_date <= c.timestamp <= end_date]
            
            if not period_additions:
                continue
                
            first_addition = min(period_additions, key=lambda x: x.timestamp)
            
            # Look for deletions of the same content after the addition
            later_deletions = [c for c in all_changes_for_content 
                             if c.change_type == 'deleted' and c.timestamp > first_addition.timestamp]
            
            if later_deletions:
                earliest_deletion = min(later_deletions, key=lambda x: x.timestamp)
                time_survived = earliest_deletion.timestamp - first_addition.timestamp
                
                if time_survived <= self.survival_threshold:
                    lines_churned += 1
                else:
                    lines_stable += 1
            else:
                # Line still exists, check if it's been long enough to be considered stable
                now = datetime.datetime.now(tz=first_addition.timestamp.tzinfo) if first_addition.timestamp.tzinfo else datetime.datetime.now()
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


def extract_commit_data(repo_path: str, commit_hash: str) -> tuple:
    """Extract commit data for processing (used by worker processes)"""
    try:
        repo = git.Repo(repo_path)
        commit = repo.commit(commit_hash)
        
        # Extract basic commit info
        author_email = commit.author.email
        timestamp = commit.committed_datetime
        is_first_commit = len(commit.parents) == 0
        
        diff_data = []
        
        if is_first_commit:
            # First commit - get all file contents
            for item in commit.diff(None):
                if item.b_path and item.b_blob:
                    try:
                        content = item.b_blob.data_stream.read().decode('utf-8', errors='ignore')
                        diff_data.append((item.b_path, content))
                    except:
                        continue
        else:
            # Regular commit - get diff
            parent = commit.parents[0]
            diff = parent.diff(commit, create_patch=True, ignore_blank_lines=True, ignore_space_change=True)
            
            for item in diff:
                if item.diff:
                    try:
                        diff_text = item.diff.decode('utf-8', errors='ignore')
                        file_path = item.b_path or item.a_path
                        diff_data.append((file_path, diff_text))
                    except:
                        continue
        
        return (commit_hash, author_email, timestamp, is_first_commit, diff_data)
    
    except Exception as e:
        print(f"Error extracting commit {commit_hash}: {e}")
        return None


class GitProductivityAnalyzer:
    """Main analyzer class that coordinates all components"""
    
    def __init__(self, repo_path: str, churn_threshold_days: int = 7, 
                 max_lines_threshold: int = None, max_workers: int = None):
        self.repo_path = repo_path
        self.repo = git.Repo(repo_path)
        self.file_filter = FileFilter()
        self.commit_filter = CommitFilter()
        self.diff_processor = DiffProcessor(self.file_filter)
        self.churn_analyzer = ChurnAnalyzer(churn_threshold_days)
        self.max_lines_threshold = max_lines_threshold
        self.max_workers = max_workers or min(multiprocessing.cpu_count(), 8)
    
    def _make_timezone_aware(self, dt: datetime.datetime, reference_tz=None) -> datetime.datetime:
        """Make a datetime timezone-aware, using reference timezone if provided"""
        if dt.tzinfo is not None:
            return dt
        
        if reference_tz:
            return dt.replace(tzinfo=reference_tz)
        else:
            return dt.replace(tzinfo=pytz.UTC)
    
    def _ensure_compatible_datetimes(self, start_date: datetime.datetime, end_date: datetime.datetime) -> Tuple[datetime.datetime, datetime.datetime]:
        """Ensure start and end dates are compatible with commit timestamps"""
        try:
            sample_commit = next(iter(self.repo.iter_commits(max_count=1)))
            reference_tz = sample_commit.committed_datetime.tzinfo
        except StopIteration:
            reference_tz = pytz.UTC
        
        start_date = self._make_timezone_aware(start_date, reference_tz)
        end_date = self._make_timezone_aware(end_date, reference_tz)
        
        return start_date, end_date
    
    def _get_filtered_commits(self, start_date: datetime.datetime, end_date: datetime.datetime) -> List[str]:
        """Get list of commit hashes that pass filtering"""
        commit_hashes = []
        
        for commit in self.repo.iter_commits(since=start_date, until=end_date):
            if self.commit_filter.should_include_commit(commit):
                commit_hashes.append(commit.hexsha)
        
        return commit_hashes
        
    def analyze_repository(self, start_date: datetime.datetime = None, end_date: datetime.datetime = None, 
                         author: str = None, period_days: int = 7) -> List[ProductivityMetrics]:
        """Analyze repository and return productivity metrics"""
        
        if end_date is None:
            end_date = datetime.datetime.now()
        if start_date is None:
            start_date = end_date - datetime.timedelta(days=365)
        
        start_date, end_date = self._ensure_compatible_datetimes(start_date, end_date)
        
        print(f"Analyzing repository from {start_date.date()} to {end_date.date()}")
        print(f"Repository: {self.repo_path}")
        print(f"Using {self.max_workers} worker processes")
        if self.max_lines_threshold:
            print(f"Max lines threshold: {self.max_lines_threshold}")
        
        # Get filtered commits
        commit_hashes = self._get_filtered_commits(start_date, end_date)
        total_commits = len(commit_hashes)
        
        if total_commits == 0:
            print("No commits found in the specified date range")
            return []
        
        print(f"Processing {total_commits} commits...")
        
        # Process commits in parallel
        all_changes = []
        commits_processed = 0
        commits_excluded = 0
        
        # Process commits in batches to avoid memory issues
        batch_size = 100
        for i in range(0, len(commit_hashes), batch_size):
            batch = commit_hashes[i:i + batch_size]
            
            with ProcessPoolExecutor(max_workers=self.max_workers) as executor:
                # Submit jobs
                future_to_commit = {
                    executor.submit(extract_commit_data, self.repo_path, commit_hash): commit_hash
                    for commit_hash in batch
                }
                
                # Process results
                for future in as_completed(future_to_commit):
                    commit_hash = future_to_commit[future]
                    try:
                        commit_data = future.result()
                        if commit_data:
                            changes = self.diff_processor.process_commit(commit_data)
                            
                            # Check if commit exceeds threshold
                            if self.max_lines_threshold and len(changes) > self.max_lines_threshold:
                                self._print_large_commit_details(commit_hash, changes, commit_data)
                                commits_excluded += 1
                                continue
                            
                            all_changes.extend(changes)
                            commits_processed += 1
                    except Exception as e:
                        print(f"Error processing commit {commit_hash}: {e}")
            
            if commits_processed % 100 == 0:
                print(f"Processed {commits_processed} commits...")
        
        print(f"Processed {commits_processed} commits, found {len(all_changes)} line changes")
        if commits_excluded > 0:
            print(f"Excluded {commits_excluded} commits for exceeding {self.max_lines_threshold} line threshold")
        
        # Add changes to churn analyzer
        self.churn_analyzer.add_changes(all_changes)
        
        # Generate metrics by time period
        metrics = []
        current_date = start_date
        
        while current_date < end_date:
            period_end = min(current_date + datetime.timedelta(days=period_days), end_date)
            
            # Get unique authors in this period
            period_changes = [c for c in all_changes if current_date <= c.timestamp <= period_end]
            
            if author:
                authors = [author] if any(c.author == author for c in period_changes) else []
            else:
                authors = list(set(c.author for c in period_changes))
            
            for author_name in authors:
                author_changes = [c for c in period_changes if c.author == author_name]
                
                if not author_changes:
                    continue
                
                churn_metrics = self.churn_analyzer.calculate_churn_metrics(
                    current_date, period_end, author_name
                )
                
                files_touched = len(set(c.file_path for c in author_changes))
                commits_in_period = len(set(c.commit_hash for c in author_changes))
                
                metrics.append(ProductivityMetrics(
                    period_start=current_date,
                    period_end=period_end,
                    author=author_name,
                    lines_added=churn_metrics.lines_added,
                    lines_deleted=churn_metrics.lines_deleted,
                    churn_metrics=churn_metrics,
                    commits_analyzed=commits_in_period,
                    files_touched=files_touched
                ))
            
            current_date = period_end
        
        return metrics
    
    def _print_large_commit_details(self, commit_hash: str, changes: List[LineChange], commit_data: tuple):
        """Print details about commits that exceed the threshold"""
        _, author_email, timestamp, _, _ = commit_data
        files_by_change_count = defaultdict(lambda: {'added': 0, 'deleted': 0})
        
        for change in changes:
            files_by_change_count[change.file_path][change.change_type] += 1
        
        sorted_files = sorted(files_by_change_count.items(), 
                            key=lambda x: x[1]['added'] + x[1]['deleted'], 
                            reverse=True)
        
        print(f"\n⚠️  LARGE COMMIT EXCLUDED: {commit_hash[:8]}")
        print(f"   Author: {author_email}")
        print(f"   Date: {timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"   Total line changes: {len(changes)}")
        print(f"   Files affected ({len(sorted_files)} total):")
        
        for i, (file_path, counts) in enumerate(sorted_files[:10]):
            total_changes = counts['added'] + counts['deleted']
            print(f"     {i+1:2d}. {file_path} (+{counts['added']}, -{counts['deleted']}) = {total_changes} total")
        
        if len(sorted_files) > 10:
            remaining = len(sorted_files) - 10
            print(f"     ... and {remaining} more files")
        print()
    
    def export_to_csv(self, metrics: List[ProductivityMetrics], filename: str):
        """Export metrics to CSV file"""
        data = []
        for m in metrics:
            data.append({
                'period_start': m.period_start.isoformat(),
                'period_end': m.period_end.isoformat(),
                'author': m.author,
                'lines_added': m.lines_added,
                'lines_deleted': m.lines_deleted,
                'lines_churned': m.churn_metrics.lines_churned,
                'lines_stable': m.churn_metrics.lines_stable,
                'churn_ratio': m.churn_metrics.churn_ratio,
                'commits_analyzed': m.commits_analyzed,
                'files_touched': m.files_touched
            })
        
        df = pd.DataFrame(data)
        df.to_csv(filename, index=False)
        print(f"Exported {len(data)} records to {filename}")
    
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
            'lines_added': m.lines_added,
            'lines_deleted': m.lines_deleted,
            'churn_ratio': m.churn_metrics.churn_ratio,
            'commits': m.commits_analyzed,
            'files_touched': m.files_touched
        } for m in metrics])
        
        print("\n=== PRODUCTIVITY SUMMARY ===")
        print(f"Analysis period: {metrics[0].period_start.date()} to {metrics[-1].period_end.date()}")
        print(f"Total records: {len(metrics)}")
        
        print("\n--- By Author ---")
        author_stats = df.groupby('author').agg({
            'lines_added': 'sum',
            'lines_deleted': 'sum',
            'churn_ratio': 'mean',
            'commits': 'sum',
            'files_touched': 'sum'
        }).round(3)
        
        author_stats['total_lines'] = author_stats['lines_added'] + author_stats['lines_deleted']
        author_stats = author_stats.sort_values('total_lines', ascending=False)
        
        print(author_stats.to_string())
        
        print("\n--- Overall Statistics ---")
        print(f"Total lines added: {df['lines_added'].sum():,}")
        print(f"Total lines deleted: {df['lines_deleted'].sum():,}")
        print(f"Average churn ratio: {df['churn_ratio'].mean():.3f}")
        print(f"Total commits analyzed: {df['commits'].sum():,}")
        print(f"Total files touched: {df['files_touched'].sum():,}")


def main():
    parser = argparse.ArgumentParser(description='Analyze Git repository productivity')
    parser.add_argument('repo_path', help='Path to the Git repository')
    parser.add_argument('--start-date', type=str, help='Start date (YYYY-MM-DD)')
    parser.add_argument('--end-date', type=str, help='End date (YYYY-MM-DD)')
    parser.add_argument('--author', type=str, help='Filter by specific author email')
    parser.add_argument('--churn-days', type=int, default=7, help='Days threshold for churn analysis')
    parser.add_argument('--period-days', type=int, default=7, help='Days per analysis period')
    parser.add_argument('--max-lines', type=int, help='Maximum lines changed per commit (commits exceeding this will be excluded)')
    parser.add_argument('--output-csv', type=str, help='Export results to CSV file')
    parser.add_argument('--output-json', type=str, help='Export results to JSON file')
    parser.add_argument('--workers', type=int, help='Number of parallel workers')

    
    args = parser.parse_args()
    
    # Parse dates
    start_date = None
    end_date = None
    
    if args.start_date:
        start_date = datetime.datetime.strptime(args.start_date, '%Y-%m-%d')
    if args.end_date:
        end_date = datetime.datetime.strptime(args.end_date, '%Y-%m-%d')
    
    # Create analyzer
    analyzer = GitProductivityAnalyzer(args.repo_path, args.churn_days, args.max_lines, args.workers)
    
    # Analyze repository
    metrics = analyzer.analyze_repository(
        start_date=start_date,
        end_date=end_date,
        author=args.author,
        period_days=args.period_days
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
