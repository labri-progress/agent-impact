# tests/util/attribution_harness.py

import pytest
import os
import csv
from datetime import timedelta

from tests.util.git_builder import GitRepoBuilder
from aie.analysis.productivity.analyzer import GitProductivityAnalyzer
from aie.git.repository import GitRepository
from tests.legacy.attribution_types import AttributionScenario
from tests.legacy.churn_types import START_DATE, END_DATE

def run_attribution_test_scenario(scenario: AttributionScenario, repo_path: str):
    """
    Builds a repo from an attribution scenario, runs the productivity analyzer,
    and asserts that the results match the scenario's expectations.
    """
    __tracebackhide__ = True

    builder = GitRepoBuilder(repo_path)
    commit_map = {}  # Maps commit message to its category

    # 1. Build the Git history from the scenario's commits
    for commit_info in scenario.history:
        commit_date = START_DATE + timedelta(days=commit_info.days_offset)
        builder.make_commit(
            changes=commit_info.changes,
            message=commit_info.message,
            author=commit_info.author,
            date=commit_date
        )
        # Use the message as a key to retrieve the category later
        commit_map[commit_info.message] = commit_info.category

    # 2. Generate the commit classifications CSV needed by the analyzer
    repo = GitRepository(repo_path)
    log = repo.get_commit_info(all_branches=True, include_merges=False)
    
    csv_path = os.path.join(repo_path, "commit_classifications.csv")
    with open(csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["commit_hash", "category"])
        for commit_data in log:
            # This mapping is simple but requires commit messages to be unique within a scenario
            if commit_data["message"] in commit_map:
                writer.writerow([commit_data["hash"], commit_map[commit_data["message"]]])

    # 3. Run the productivity analyzer
    all_windows = list(scenario.expected_metrics.keys())
    analyzer = GitProductivityAnalyzer(
        repo,
        categories_csv=csv_path,
        churn_thresholds_days=all_windows
    )
    metrics = analyzer.analyze_repository(
        start_date=START_DATE,
        end_date=END_DATE,
        main_branch_only=True
    )
    
    # Key the results by (author, category) for easy lookup
    metrics_by_author_cat = {(m.author, m.category): m for m in metrics}

    # 4. Assert that the actual metrics match the expected ones
    failures = []
    for window, expectations in scenario.expected_metrics.items():
        # Create a set of all author-category pairs found in the results for this window
        found_metrics_keys = {
            (author, cat) for author, cat in metrics_by_author_cat.keys() 
            if window in metrics_by_author_cat[(author, cat)].churn_metrics
        }
        
        # Check all expectations
        for expected in expectations:
            key = (expected.author, expected.category)
            found_metrics_keys.discard(key) # Remove from set to track extras

            if key not in metrics_by_author_cat:
                failures.append(
                    f"  - [{window}d] Expected metrics for author='{expected.author}', category='{expected.category}' but none were found."
                )
                continue

            actual_churn_metrics = metrics_by_author_cat[key].churn_metrics.get(window)
            if not actual_churn_metrics:
                failures.append(
                    f"  - [{window}d] Churn metrics for window not found for {key}."
                )
                continue

            # Compare each metric
            if actual_churn_metrics.lines_churned != expected.lines_churned:
                failures.append(
                    f"  - [{window}d] Mismatch for {key} -> lines_churned | Expected: {expected.lines_churned}, Got: {actual_churn_metrics.lines_churned}"
                )
            if actual_churn_metrics.lines_stable != expected.lines_stable:
                failures.append(
                    f"  - [{window}d] Mismatch for {key} -> lines_stable | Expected: {expected.lines_stable}, Got: {actual_churn_metrics.lines_stable}"
                )
            if metrics_by_author_cat[key].lines_deleted != expected.lines_deleted:
                 failures.append(
                    f"  - [{window}d] Mismatch for {key} -> lines_deleted | Expected: {expected.lines_deleted}, Got: {metrics_by_author_cat[key].lines_deleted}"
                )
        
        # Report any author-category pairs that were found but not expected
        for extra_key in found_metrics_keys:
            extra_metrics = metrics_by_author_cat[extra_key]
            extra_churn = extra_metrics.churn_metrics[window]
            if extra_churn.lines_churned > 0 or extra_churn.lines_stable > 0 or extra_metrics.lines_deleted > 0:
                failures.append(
                    f"  - [{window}d] Found unexpected metrics for author='{extra_key[0]}', category='{extra_key[1]}': "
                    f"churn={extra_churn.lines_churned}, stable={extra_churn.lines_stable}, deleted={extra_metrics.lines_deleted}"
                )

    if failures:
        failure_report = [
            f"Scenario '{scenario.name}' failed:",
            f"  Description: {scenario.description}",
            "Mismatches found:"
        ] + failures
        pytest.fail("\n".join(failure_report), pytrace=False)
