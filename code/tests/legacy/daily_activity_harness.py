# tests/util/daily_activity_harness.py
import os
import csv
import pytest
from datetime import datetime
import pytz
from typing import List, Dict, Any

from aie.git.repository import GitRepository
from aie.analysis.productivity.daily_analyzer import DailyActivityAnalyzer
from tests.util.git_builder import GitRepoBuilder
from tests.legacy.daily_activity_types import DailyActivityScenario
from aie.io import csv as csv_utils

def run_daily_activity_test_scenario(scenario: DailyActivityScenario, repo_path: str):
    """
    Executes a daily activity analysis test based on a given scenario.
    """
    __tracebackhide__ = True
    # --- 1. Build the repository from the scenario ---
    builder = GitRepoBuilder(repo_path)
    commit_hashes = []
    for commit_spec in scenario.history:
        commit_hash = builder.make_commit(
            changes=commit_spec.changes,
            author=commit_spec.author,
            date=datetime.fromisoformat(commit_spec.date),
            message=commit_spec.message
        )
        if commit_hash:
            commit_hashes.append(commit_hash)

    # --- 2. Create a dummy classification file ---
    classification_path = os.path.join(repo_path, "classifications.csv")
    dummy_classifications = [{'commit': h, 'type': 'human', 'details': 'test'} for h in commit_hashes]
    csv_utils.write_csv(classification_path, dummy_classifications, headers=['commit', 'type', 'details'])

    # --- 3. Run the analysis ---
    repo = GitRepository(repo_path)
    analyzer = DailyActivityAnalyzer(repo, categories_csv=classification_path)
    
    params = scenario.parameters
    start_date = datetime.fromisoformat(params['start_date']).replace(tzinfo=pytz.UTC)
    end_date = datetime.fromisoformat(params['end_date']).replace(tzinfo=pytz.UTC)
    main_branch_only = params.get('main_branch_only', 'true').lower() == 'true'

    actual_results = analyzer.analyze_repository(start_date, end_date, main_branch_only)

    # --- 4. Parse the expected output from the scenario ---
    expected_results = []
    if scenario.expected_output:
        reader = csv.DictReader(scenario.expected_output.strip().splitlines())
        for row in reader:
            # Convert numeric strings to integers for proper comparison
            row['lines_added'] = int(row['lines_added'])
            row['lines_removed'] = int(row['lines_removed'])
            expected_results.append(row)

    # --- 5. Compare and assert ---
    actual_sorted = sorted(actual_results, key=lambda x: (x['date'], x['author_email']))
    expected_sorted = sorted(expected_results, key=lambda x: (x['date'], x['author_email']))

    if actual_sorted != expected_sorted:
        failure_message = (
            f"Scenario '{scenario.name}' failed:\n"
            f"  Description: {scenario.description.strip()}\n"
            f"\n"
            f"Expected Output:\n{expected_sorted}\n"
            f"\n"
            f"Actual Output:\n{actual_sorted}\n"
        )
        pytest.fail(failure_message)
