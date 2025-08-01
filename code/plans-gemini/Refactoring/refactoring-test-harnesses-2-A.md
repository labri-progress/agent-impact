# Phase 2, Step A: Create a Generic Test Runner

The goal of this phase is to eliminate the duplicated logic in the test harnesses (`churn_harness.py`, `attribution_harness.py`) by creating a single, generic test runner framework. This framework will be built around a base class that handles the common tasks of setting up a repository and executing a test, while letting subclasses define the specific analysis and assertion logic.

## Plan

1.  **Create `tests/util/harness.py`**: A new file will be created to house the generic test harness framework.

2.  **Define the `ScenarioHarness` Base Class**: This class will serve as the foundation for all scenario-based tests.

    ```python
    import pytest
    from typing import Any

    from tests.util.scenario_types import TestScenario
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
            # This logic is the same for all tests and will be implemented here.
            # It iterates through self.scenario.history and uses self.builder
            # to create each commit.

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
            raise NotImplementedError("Each harness must implement assert_expectations()")

        def run_test(self):
            """
            The main execution method. It orchestrates the test, runs the
            assertions, and fails the test with a detailed report if any

            failures were recorded.
            """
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

    ```

3.  **Implement `setup_repo`**: The logic for creating the Git repository from the `TestScenario` history will be implemented directly in the `ScenarioHarness` base class, as it's common to all subclasses.

4.  **Deprecation (Deferred)**: The old harness files (`churn_harness.py`, `attribution_harness.py`, `daily_activity_harness.py`) will be removed in Phase 3 after the tests have been migrated to use this new framework.

```