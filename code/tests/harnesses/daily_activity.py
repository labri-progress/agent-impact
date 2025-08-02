# tests/harnesses/daily_activity.py
import os
import csv
import pytest
from datetime import datetime, date
import pytz
from typing import Any, Dict, List, NamedTuple
from aie.git.repository import GitRepository
from aie.analysis.productivity.daily_analyzer import DailyActivityAnalyzer
from tests.util.harness import ScenarioHarness
from tests.util.scenario_types import TestScenario, START_DATE, END_DATE, CommitSpec
from aie.io import csv as csv_utils


class DailyActivityExpectedRow(NamedTuple):
    date: date
    author_email: str
    author_type: str
    lines_added: int
    lines_removed: int


class DailyActivityHarness(ScenarioHarness):
    def _generate_classification_file(self, repo: GitRepository) -> str:
        """
        Generates a classification CSV file from the scenario's metadata.
        """
        classification_path = os.path.join(self.repo_path, "classifications.csv")
        
        # Create a map from commit message to author type from the scenario spec
        message_to_type_map = {}
        for item in self.scenario.history:
            if isinstance(item, CommitSpec):
                message_to_type_map[item.message] = item.metadata.get('author_type', 'human')

        # Get the actual commit log from the generated repository
        log = repo.get_commit_info(all_branches=True, include_merges=False)
        
        classifications = []
        for commit in log:
            commit_message = commit['message'].strip()
            author_type = message_to_type_map.get(commit_message, 'human')
            classifications.append({
                'commit': commit['hash'],
                'type': author_type,
                'details': 'test-generated'
            })

        csv_utils.write_csv(classification_path, classifications, headers=['commit', 'type', 'details'])
        return classification_path

    def run_analysis(self) -> List[Dict[str, Any]]:
        repo = GitRepository(self.repo_path)
        classification_path = self._generate_classification_file(repo)

        # Since a scenario can have multiple expectations (e.g., for branching),
        # we run the analysis for each one.
        all_results = []
        for expectation in self.scenario.expectations:
            if expectation.type != 'daily_activity':
                continue

            params = expectation.data.get('parameters', {})
            start_date_str = params.get('start_date')
            end_date_str = params.get('end_date')

            start_date = datetime.combine(start_date_str, datetime.min.time()).replace(
                tzinfo=pytz.UTC) if start_date_str else START_DATE
            end_date = datetime.combine(end_date_str, datetime.min.time()).replace(
                tzinfo=pytz.UTC) if end_date_str else END_DATE
            
            main_branch_only = params.get('main_branch_only', True)

            analyzer = DailyActivityAnalyzer(repo, categories_csv=classification_path)
            
            # Store results along with the expectation they belong to
            analysis_output = analyzer.analyze_repository(start_date, end_date, main_branch_only)
            all_results.append({
                "expectation": expectation,
                "analysis_output": analysis_output
            })
            
        return all_results

    def assert_expectations(self, all_results: List[Dict[str, Any]]):
        if not all_results:
            self.failures.append("No daily activity analysis was run.")
            return

        for result in all_results:
            expectation = result['expectation']
            actual_results = result['analysis_output']
            
            expected_raw_results = expectation.data.get('expected_output', [])
            expected_results = []
            for row in expected_raw_results:
                expected_results.append(DailyActivityExpectedRow(
                    date=row['date'],
                    author_email=row['author_email'],
                    author_type=row['author_type'],
                    lines_added=int(row['lines_added']),
                    lines_removed=int(row['lines_removed'])
                ))

            actual_sorted = sorted(actual_results, key=lambda x: (x['date'], x['author_email']))
            expected_sorted = sorted(expected_results, key=lambda x: (x.date, x.author_email))

            actual_converted = []
            for row in actual_sorted:
                activity_date = datetime.strptime(row['date'], '%Y-%m-%d').date()
                actual_converted.append(DailyActivityExpectedRow(
                    date=activity_date,
                    author_email=row['author_email'],
                    author_type=row['author_type'],
                    lines_added=int(row['lines_added']),
                    lines_removed=int(row['lines_removed'])
                ))

            if actual_converted != expected_sorted:
                params = expectation.data.get('parameters', {})
                self.failures.append(
                    f"Mismatch for expectation with params {params}:\n"
                    f"  Expected: {expected_sorted}\n"
                    f"  Actual:   {actual_converted}"
                )

