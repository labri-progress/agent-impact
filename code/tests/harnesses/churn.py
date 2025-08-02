# tests/harnesses/churn.py
from collections import defaultdict

from aie.analysis.productivity.analyzer import GitProductivityAnalyzer
from aie.analysis.productivity.churn import ChurnAnalyzer
from aie.git.repository import GitRepository
from tests.util.harness import ScenarioHarness
from tests.util.scenario_types import END_DATE, START_DATE


class ChurnHarness(ScenarioHarness):
    def run_analysis(self):
        repo = GitRepository(self.repo_path)
        
        all_windows = set()
        for expectation in self.scenario.expectations:
            if expectation.type == 'churn':
                all_windows.add(expectation.data['window'])

        analyzer = GitProductivityAnalyzer(
            repo, categories_csv=None, churn_thresholds_days=list(all_windows)
        )
        all_commits = repo.get_commit_info(
            all_branches=True, include_merges=False, start_date=START_DATE, end_date=END_DATE
        )
        changes_by_file = defaultdict(list)
        for commit in all_commits:
            diff_results = analyzer.diff_processor.process_commit(
                commit, repo, 'default')
            for result in diff_results:
                changes_by_file[result.file_path].extend(result.line_changes)

        churn_analyzer = ChurnAnalyzer(
            survival_thresholds_days=list(all_windows))
        
        results = {}
        for file_path, changes in changes_by_file.items():
            results[file_path] = churn_analyzer.calculate_churn_metrics(
                changes=changes,
                start_date=START_DATE,
                end_date=END_DATE
            )
        return results

    def assert_expectations(self, actual_results):
        for expectation in self.scenario.expectations:
            if expectation.type != 'churn':
                continue

            data = expectation.data
            file_path = data['file']
            window = data['window']
            expected_churn = data['churned']
            expected_stable = data['stable']

            if file_path not in actual_results:
                if expected_churn == 0 and expected_stable == 0:
                    continue
                self.failures.append(
                    f"  - File '{file_path}' not found in churn results."
                )
                continue

            churn_metrics = actual_results[file_path]
            
            if window not in churn_metrics:
                self.failures.append(
                    f"  - File '{file_path}' window '{window}' not found in churn results."
                )
                continue

            actual_churn = churn_metrics[window].lines_churned
            actual_stable = churn_metrics[window].lines_stable

            if actual_churn != expected_churn:
                self.failures.append(
                    f"  - File '{file_path}' [{window}d Churn] Expected: {expected_churn}, Got: {actual_churn}"
                )
            if actual_stable != expected_stable:
                self.failures.append(
                    f"  - File '{file_path}' [{window}d Stable] Expected: {expected_stable}, Got: {actual_stable}"
                )