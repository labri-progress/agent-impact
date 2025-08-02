# tests/util/harness.py
import pytest
from typing import Any
from datetime import timedelta, datetime, date
import pytz

from tests.util.scenario_types import TestScenario, START_DATE, CommitSpec, BranchSpec
from tests.util.git_builder import GitRepoBuilder


class ScenarioHarness:
    """
    A generic base class for running scenario-based tests.
    It handles the boilerplate of setting up a Git repository from a
    scenario specification and running the test logic.
    """

    def __init__(self, scenario: TestScenario, repo_path: str):
        self.scenario = scenario
        self.repo_path = repo_path
        self.builder = GitRepoBuilder(repo_path)
        self.failures = []

    def get_analysis_start_date(self) -> datetime:
        """
        Extracts the start_date from the first relevant expectation in the scenario.
        This allows commit dates to be relative to the analysis window.
        """
        for exp in self.scenario.expectations:
            params = exp.data.get('parameters', {})
            if 'start_date' in params:
                start_date_obj = params['start_date']
                if isinstance(start_date_obj, date):
                    return datetime.combine(start_date_obj, datetime.min.time()).replace(tzinfo=pytz.UTC)
        # Fallback to the global START_DATE if no specific date is found
        return START_DATE

    def setup_repo(self):
        """Builds the Git repository history from the scenario."""
        scenario_start_date = self.get_analysis_start_date()
        for item in self.scenario.history:
            if isinstance(item, CommitSpec):
                commit_date = scenario_start_date + timedelta(days=item.days_offset)
                self.builder.make_commit(
                    changes=item.changes,
                    message=item.message,
                    author=item.author,
                    date=commit_date
                )
            elif isinstance(item, BranchSpec):
                if item.type == 'create':
                    self.builder.create_branch(item.name)
                elif item.type == 'checkout':
                    self.builder.checkout_branch(item.name)

    def run_analysis(self) -> Any:
        """
        Placeholder for the specific analysis to be run.
        This method must be implemented by each concrete harness subclass.
        """
        raise NotImplementedError("Each harness must implement run_analysis()")

    def assert_expectations(self, actual_results: Any):
        """
        Placeholder for the logic that compares the analysis results
        against the scenario's expectations.
        This method must be implemented by each concrete harness subclass.
        """
        raise NotImplementedError(
            "Each harness must implement assert_expectations()")

    def run_test(self):
        """
        The main execution method. It orchestrates the test, runs the
        assertions, and fails the test with a detailed report if any
        failures were recorded.
        """
        __tracebackhide__ = True
        self.setup_repo()
        actual_results = self.run_analysis()
        self.assert_expectations(actual_results)

        if self.failures:
            failure_report = [
                f"Scenario '{self.scenario.name}' failed:",
                f"  Description: {self.scenario.description}",
                "Mismatches found:"
            ] + self.failures
            pytest.fail("\n".join(failure_report), pytrace=False)
