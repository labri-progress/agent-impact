# In tests/util/churn_harness.py

from datetime import timedelta
from typing import List, Dict, Tuple, NamedTuple
import pytest
import os
from collections import defaultdict

from tests.util.git_builder import GitRepoBuilder
from aie.analysis.productivity.analyzer import GitProductivityAnalyzer
from aie.git.repository import GitRepository
from aie.analysis.productivity.churn import ChurnAnalyzer
from tests.legacy.churn_types import (
    ChurnScenario,
    START_DATE,
    END_DATE,
)

def run_churn_test_scenario(scenario: ChurnScenario, repo_path: str):
    __tracebackhide__ = True
    """
    Builds a repo from a scenario, runs churn analysis for each file with
    expected metrics, and asserts the results.
    """
    builder = GitRepoBuilder(repo_path)

    # 1. Build the Git history from the scenario's commits
    for commit_info in scenario.history:
        commit_date = START_DATE + timedelta(days=commit_info.days_offset)
        builder.make_commit(
            changes=commit_info.changes,
            message=commit_info.message,
            author=commit_info.author,
            date=commit_date
        )

    # 2. Run the Churn Analyzer
    repo = GitRepository(repo_path)
    # Extract all necessary churn windows from the scenario
    all_windows = set()
    for file_metrics in scenario.expected_metrics.values():
        all_windows.update(file_metrics.keys())
    
    analyzer = GitProductivityAnalyzer(
        repo, categories_csv=None, churn_thresholds_days=list(all_windows)
    )
    all_commits = repo.get_commit_info(
        all_branches=True, include_merges=False, start_date=START_DATE, end_date=END_DATE
    )
    changes_by_file = defaultdict(list)
    for commit in all_commits:
        changes = analyzer.diff_processor.process_commit(commit, repo, 'default')
        for change in changes:
            changes_by_file[change.file_path].append(change)

    churn_analyzer = ChurnAnalyzer(survival_thresholds_days=list(all_windows))
    
    # 3. Assert the results for each file specified in the expectations
    failures = []
    for file_path, expected_file_metrics in scenario.expected_metrics.items():
        file_specific_changes = changes_by_file.get(file_path, [])
        
        churn_metrics = churn_analyzer.calculate_churn_metrics(
            changes=file_specific_changes,
            start_date=START_DATE,
            end_date=END_DATE
        )

        for window, (expected_churn, expected_stable) in expected_file_metrics.items():
            actual_churn = churn_metrics[window].lines_churned
            actual_stable = churn_metrics[window].lines_stable

            if actual_churn != expected_churn:
                failures.append(
                    f"  - File '{file_path}' [{window}d Churn] Expected: {expected_churn}, Got: {actual_churn}"
                )
            if actual_stable != expected_stable:
                failures.append(
                    f"  - File '{file_path}' [{window}d Stable] Expected: {expected_stable}, Got: {actual_stable}"
                )

    if failures:
        failure_report = [
            f"Scenario '{scenario.name}' failed:",
            f"  Description: {scenario.description}",
            "Mismatches found:"
        ] + failures
        pytest.fail("\n".join(failure_report))