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
from tests.util.scenario_types import TestScenario, START_DATE, END_DATE
from aie.io import csv as csv_utils


class DailyActivityExpectedRow(NamedTuple):
    date: date
    author_email: str
    author_type: str
    lines_added: int
    lines_removed: int


class DailyActivityHarness(ScenarioHarness):
    def run_analysis(self) -> List[Dict[str, Any]]:
        repo = GitRepository(self.repo_path)

        # Create a dummy classification file (assuming all commits are 'human' for daily activity)
        # This is a simplification; a more robust solution might parse commit metadata for types
        log = repo.get_commit_info(all_branches=True, include_merges=False)
        commit_hashes = [commit['hash'] for commit in log]
        classification_path = os.path.join(
            self.repo_path, "classifications.csv")
        dummy_classifications = [
            {'commit': h, 'type': 'human', 'details': 'test'} for h in commit_hashes]
        csv_utils.write_csv(classification_path, dummy_classifications, headers=[
                            'commit', 'type', 'details'])

        # Extract analysis parameters from the scenario's expectations
        # Assuming the first expectation of type 'daily_activity' contains the parameters
        daily_activity_expectation = next(
            (exp for exp in self.scenario.expectations if exp.type == 'daily_activity'),
            None
        )
        if not daily_activity_expectation:
            raise ValueError(
                "Daily activity scenario must contain an expectation of type 'daily_activity'.")

        params = daily_activity_expectation.data.get('parameters', {})
        # print(f"DEBUG: params = {params}") # Added debug print

        start_date_str = params.get('start_date')
        end_date_str = params.get('end_date')
        # print(f"DEBUG: start_date_str = {start_date_str}, end_date_str = {end_date_str}") # Added debug print

        start_date = datetime.combine(start_date_str, datetime.min.time()).replace(
            tzinfo=pytz.UTC) if start_date_str else START_DATE
        end_date = datetime.combine(end_date_str, datetime.min.time()).replace(
            tzinfo=pytz.UTC) if end_date_str else END_DATE
        # Default to True if not specified
        main_branch_only = params.get('main_branch_only', True)

        analyzer = DailyActivityAnalyzer(
            repo, categories_csv=classification_path)
        actual_results = analyzer.analyze_repository(
            start_date, end_date, main_branch_only)
        return actual_results

    def assert_expectations(self, actual_results: List[Dict[str, Any]]):
        daily_activity_expectation = next(
            (exp for exp in self.scenario.expectations if exp.type == 'daily_activity'),
            None
        )
        if not daily_activity_expectation:
            self.failures.append(
                "No 'daily_activity' expectation found in scenario.")
            return

        expected_raw_results = daily_activity_expectation.data.get(
            'expected_output', [])
        expected_results = []
        for row in expected_raw_results:
            expected_results.append(DailyActivityExpectedRow(
                date=row['date'],
                author_email=row['author_email'],
                author_type=row['author_type'],
                lines_added=int(row['lines_added']),
                lines_removed=int(row['lines_removed'])
            ))

        # Sort both actual and expected results for consistent comparison
        actual_sorted = sorted(actual_results, key=lambda x: (
            x['date'], x['author_email']))
        expected_sorted = sorted(
            expected_results, key=lambda x: (x.date, x.author_email))

        # Convert actual_sorted to DailyActivityExpectedRow for direct comparison
        actual_converted = []
        for row in actual_sorted:
            # The analyzer returns date as a string 'YYYY-MM-DD', convert it to a date object
            activity_date = datetime.strptime(
                row['date'], '%Y-%m-%d').date() if isinstance(row['date'], str) else row['date']
            actual_converted.append(DailyActivityExpectedRow(
                date=activity_date,
                author_email=row['author_email'],
                author_type=row['author_type'],
                lines_added=int(row['lines_added']),
                lines_removed=int(row['lines_removed'])
            ))

        if actual_converted != expected_sorted:
            self.failures.append(
                f"Mismatch in daily activity results.\n"
                f"Expected: {expected_sorted}\n"
                f"Actual: {actual_converted}"
            )
