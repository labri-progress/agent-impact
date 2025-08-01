# tests/util/harness.py
import pytest
from typing import Any
from datetime import timedelta

from tests.util.scenario_types import TestScenario, START_DATE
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

    def setup_repo(self):
        """Builds the Git repository history from the scenario."""
        for commit_spec in self.scenario.history:
            commit_date = START_DATE + timedelta(days=commit_spec.days_offset)
            self.builder.make_commit(
                changes=commit_spec.changes,
                message=commit_spec.message,
                author=commit_spec.author,
                date=commit_date
            )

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
