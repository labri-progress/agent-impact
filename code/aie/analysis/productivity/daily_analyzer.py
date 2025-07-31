# aie/analysis/productivity/daily_analyzer.py
import datetime
from typing import List, Dict, Optional
from collections import defaultdict
import pytz

from aie.git.repository import GitRepository
from aie.analysis.filters import FileFilter, CommitFilter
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
        self.author_categories = self._load_author_categories(categories_csv)

    def _load_author_categories(self, categories_csv: str) -> Dict[str, str]:
        """Loads commit classifications from the given CSV file."""
        categories = {}
        try:
            classifications = csv_utils.read_csv(categories_csv)
            for row in classifications:
                # Assuming CSV format: commit_hash,type,details
                if len(row) >= 2:
                    categories[row[0]] = row[1]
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

        Args:
            start_date: The start date for the analysis.
            end_date: The end date for the analysis.
            main_branch_only: Whether to analyze only the main branch.

        Returns:
            A list of dictionaries, where each dictionary represents a day of
            activity for an author.
        """
        commits = self.repo.get_commits(
            start_date=start_date,
            end_date=end_date,
            branch='main' if main_branch_only else None,
            order='reverse'  # Chronological order
        )

        daily_stats = defaultdict(lambda: {'added': 0, 'removed': 0})

        for commit in commits:
            commit_data = {
                'hash': commit.hash,
                'message': commit.msg,
                'parents': [p.hash for p in commit.parents],
                'email': commit.author.email.lower()
            }
            if not self.commit_filter.should_include_commit(commit_data):
                continue

            author_type = self.author_categories.get(commit.hash, 'human')
            date_str = commit.author_date.strftime('%Y-%m-%d')
            author_email = commit.author.email

            for mod in commit.modified_files:
                # Use new_path if available, otherwise fall back to old_path
                file_path = mod.new_path or mod.old_path
                if not self.file_filter.should_include_file(file_path):
                    continue

                daily_stats[(date_str, author_email, author_type)]['added'] += mod.added_lines
                daily_stats[(date_str, author_email, author_type)]['removed'] += mod.deleted_lines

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
