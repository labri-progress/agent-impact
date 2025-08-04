# aie/analysis/productivity/daily_analyzer.py
import datetime
from typing import List, Dict
from collections import defaultdict
import pytz

from aie.git.repository import GitRepository
from aie.analysis.filters import FileFilter, CommitFilter
from aie.analysis.productivity.processor import DiffProcessor
from aie.io import csv as csv_utils


class DailyActivityAnalyzer:
    """
    Analyzes a Git repository to calculate daily lines added and removed by author.
    """

    def __init__(self, repo: GitRepository, categories_csv: str):
        """
        Initializes the analyzer.

        Args:
            repo: The GitRepository object for the repository to analyze.
            categories_csv: Path to the CSV file containing commit classifications.
        """
        self.repo = repo
        self.file_filter = FileFilter()
        self.commit_filter = CommitFilter()
        self.diff_processor = DiffProcessor(self.file_filter)
        self.author_categories = self._load_author_categories(categories_csv)

    def _load_author_categories(self, categories_csv: str) -> Dict[str, str]:
        """Loads commit classifications from the given CSV file."""
        categories = {}
        try:
            classifications = csv_utils.read_csv(categories_csv, expect_headers=True)
            for row in classifications:
                # Assuming the CSV has 'commit' and 'type' columns
                commit_hash = row.get('commit')
                category_type = row.get('type')
                if commit_hash and category_type:
                    categories[commit_hash] = category_type
        except FileNotFoundError:
            print(f"Warning: Categories file not found at {categories_csv}, all authors will be 'human'.")
        except Exception as e:
            print(f"Error loading categories from {categories_csv}: {e}")
        return categories

    def analyze_repository(
        self,
        start_date: datetime.datetime,
        end_date: datetime.datetime,
        main_branch_only: bool = False
    ) -> List[Dict]:
        """
        Analyzes the repository commits within a date range and calculates daily
        lines added and removed per author, filtering for source code files.
        """
        commits = self.repo.get_commit_info(
            start_date=start_date,
            end_date=end_date,
            all_branches=not main_branch_only,
            include_merges=False,
            filter_orphan_commits=True
        )

        daily_stats = defaultdict(lambda: {'added': 0, 'removed': 0})

        for commit in commits:
            if not self.commit_filter.should_include_commit(commit):
                continue

            author_type = self.author_categories.get(commit['hash'], 'human')
            
            diff_results = self.diff_processor.process_commit(commit, self.repo, author_type)
            
            for result in diff_results:
                for change in result.line_changes:
                    date_str = change.timestamp.strftime('%Y-%m-%d')
                    author_email = change.author_email
                    
                    if change.change_type == 'added':
                        daily_stats[(date_str, author_email, author_type)]['added'] += 1
                    elif change.change_type == 'deleted':
                        daily_stats[(date_str, author_email, author_type)]['removed'] += 1

        output_data = []
        for (date_str, author_email, author_type), stats in daily_stats.items():
            if stats['added'] > 0 or stats['removed'] > 0:
                output_data.append({
                    'date': date_str,
                    'author_email': author_email,
                    'author_type': author_type,
                    'lines_added': stats['added'],
                    'lines_removed': stats['removed'],
                })

        return sorted(output_data, key=lambda x: (x['date'], x['author_email']))
