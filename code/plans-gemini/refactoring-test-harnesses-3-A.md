# Phase 3: Migration and Implementation

This is the final phase where all the foundational work from Phase 1 and 2 comes together. We will migrate the existing tests to the new framework, delete the old code, and finally implement the new `DiffProcessor` tests that motivated this refactoring.

## Plan

### Step A: Create Concrete Harness Implementations

Subclass the generic `ScenarioHarness` for each of the existing test types.

1.  **`ChurnHarness`**:
    -   Create `tests/harnesses/churn.py`.
    -   Implement a `ChurnHarness` class that inherits from `ScenarioHarness`.
    -   The `run_analysis` method will execute the `ChurnAnalyzer`.
    -   The `assert_expectations` method will contain the logic to validate `type: churn` expectations against the analysis results.

2.  **`AttributionHarness`**:
    -   Create `tests/harnesses/attribution.py`.
    -   Implement an `AttributionHarness` that inherits from `ScenarioHarness`.
    -   `run_analysis` will execute the `GitProductivityAnalyzer`.
    -   `assert_expectations` will validate `type: attribution` expectations.

### Step B: Migrate Scenarios and Tests

1.  **Convert Scenario Files**: Manually or with a script, convert all `.txt` files in `tests/churn_scenarios` and `tests/attribution_scenarios` to the new, unified format defined in Phase 1.

2.  **Update Test Runner Files**:
    -   Move `tests/legacy/test_churn_calculation.py` back to `tests/test_churn_calculation.py`.
    -   Move `tests/legacy/test_churn_attribution.py` back to `tests/test_churn_attribution.py`.
    -   Modify these files to:
        -   Import the new `ScenarioParser` from `tests.util.scenario_parser`.
        -   Import the corresponding new harness (e.g., `ChurnHarness`).
        -   The test function will now be very simple: load the scenario using the new parser, instantiate the harness with the scenario, and call `harness.run_test()`.

### Step C: Implement the New `DiffProcessor` Test

This is the payoff for the refactoring work.

1.  **Create `DiffProcessorHarness`**:
    -   Create `tests/harnesses/diff_processor.py`.
    -   Implement a `DiffProcessorHarness` that inherits from `ScenarioHarness`.
    -   `run_analysis` will execute the `DiffProcessor` on the generated repository.
    -   `assert_expectations` will validate `type: diff_lines` expectations by comparing the `LineChange` objects produced by the processor.

2.  **Create `diff_scenarios`**:
    -   Create a new directory: `tests/scenarios/diff/`.
    -   Create one or more `.txt` scenario files in the new unified format, with `type: diff_lines` expectations.

3.  **Create `test_diff_processor.py`**:
    -   Create a new test file: `tests/test_diff_processor.py`.
    -   This test will be very lean. It will use the new `ScenarioParser` to load the diff scenarios and the `DiffProcessorHarness` to run them.

### Step D: Cleanup

Once all tests are migrated and passing, the final step is to remove all the legacy code.

1.  **Delete Legacy Parser**: Delete `tests/util/legacy_scenario_parser.py`.
2.  **Delete Old Harnesses**: Delete `tests/util/churn_harness.py`, `tests/util/attribution_harness.py`, and `tests/util/daily_activity_harness.py`.
3.  **Delete Old Types**: Delete `tests/util/churn_types.py`, `tests/util/attribution_types.py`, and `tests/util/daily_activity_types.py`.
4.  **Delete Legacy Test Directory**: Delete the `tests/legacy` directory.
