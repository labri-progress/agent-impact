# tests/harnesses/attribution.py
import os
import csv
from collections import defaultdict

from aie.analysis.productivity.analyzer import GitProductivityAnalyzer
from aie.git.repository import GitRepository
from tests.util.harness import ScenarioHarness
from tests.util.scenario_types import END_DATE, START_DATE


class AttributionHarness(ScenarioHarness):
    def run_analysis(self):
        repo = GitRepository(self.repo_path)
        
        log = repo.get_commit_info(all_branches=True, include_merges=False)
        
        commit_map = {}
        for commit_spec in self.scenario.history:
            if 'category' in commit_spec.metadata:
                commit_map[commit_spec.message] = commit_spec.metadata['category']

        csv_path = os.path.join(self.repo_path, "commit_classifications.csv")
        with open(csv_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["commit_hash", "category"])
            for commit_data in log:
                if commit_data["message"].strip() in commit_map:
                    writer.writerow([commit_data["hash"], commit_map[commit_data["message"].strip()]])

        all_windows = set()
        for expectation in self.scenario.expectations:
            if expectation.type == 'attribution':
                all_windows.add(expectation.data['window'])

        analyzer = GitProductivityAnalyzer(
            repo,
            categories_csv=csv_path,
            churn_thresholds_days=list(all_windows)
        )
        
        metrics = analyzer.analyze_repository(
            start_date=START_DATE,
            end_date=END_DATE,
            main_branch_only=True
        )
        
        # The analyzer now returns a list of ProductivityMetrics objects.
        # We'll key them by author and category for easy lookup in the assertions.
        return {(m.author, m.category): m for m in metrics}

    def assert_expectations(self, actual_results):
        expected_metrics_by_window = defaultdict(list)
        for expectation in self.scenario.expectations:
            if expectation.type == 'attribution':
                data = expectation.data
                window = data['window']
                expected_metrics_by_window[window].append(data)

        for window, expectations in expected_metrics_by_window.items():
            found_metrics_keys = {
                key for key, val in actual_results.items()
                if window in val.churn_metrics
            }

            for expected in expectations:
                key = (expected['author'], expected['category'])
                found_metrics_keys.discard(key)

                if key not in actual_results:
                    self.failures.append(
                        f"  - [{window}d] Expected metrics for author='{expected['author']}', category='{expected['category']}' but none were found."
                    )
                    continue
                
                actual = actual_results[key]
                actual_churn_metrics = actual.churn_metrics.get(window)
                
                if not actual_churn_metrics:
                    self.failures.append(
                        f"  - [{window}d] Churn metrics for window not found for {key}."
                    )
                    continue

                expected_churn = expected.get('lines_churned', 0)
                expected_stable = expected.get('lines_stable', 0)
                expected_deleted = expected.get('lines_deleted', 0)

                if actual_churn_metrics.lines_churned != expected_churn:
                    self.failures.append(
                        f"  - [{window}d] Mismatch for {key} -> lines_churned | Expected: {expected_churn}, Got: {actual_churn_metrics.lines_churned}"
                    )
                if actual_churn_metrics.lines_stable != expected_stable:
                    self.failures.append(
                        f"  - [{window}d] Mismatch for {key} -> lines_stable | Expected: {expected_stable}, Got: {actual_churn_metrics.lines_stable}"
                    )
                # This assumes the ProductivityMetrics object will have lines_deleted.
                # If the churn analyzer refactoring is correct, this will need to be added.
                # For now, we'll assume it's part of the churn_metrics object.
                actual_deleted = getattr(actual_churn_metrics, 'lines_deleted', 0)
                if actual_deleted != expected_deleted:
                    self.failures.append(
                        f"  - [{window}d] Mismatch for {key} -> lines_deleted | Expected: {expected_deleted}, Got: {actual_deleted}"
                    )

            for extra_key in found_metrics_keys:
                extra_metrics = actual_results[extra_key]
                extra_churn = extra_metrics.churn_metrics[window]
                lines_deleted = getattr(extra_churn, 'lines_deleted', 0)
                if extra_churn.lines_churned > 0 or extra_churn.lines_stable > 0 or lines_deleted > 0:
                    self.failures.append(
                        f"  - [{window}d] Found unexpected metrics for author='{extra_key[0]}', category='{extra_key[1]}': "
                        f"churn={extra_churn.lines_churned}, stable={extra_churn.lines_stable}, deleted={lines_deleted}"
                    )
