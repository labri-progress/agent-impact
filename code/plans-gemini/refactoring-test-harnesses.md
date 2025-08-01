# Refactoring the Test Harness Infrastructure

## 1. Introduction

The current testing infrastructure for productivity analysis relies on declarative, file-based scenarios, which is a solid foundation. However, as the system has grown to include different kinds of analyses (churn vs. attribution), the test harnesses, scenario formats, and data models have diverged. This has led to significant code duplication and makes the system difficult to maintain and extend.

The goal of this refactoring is to create a unified, extensible test harness framework that:
- Eliminates code duplication.
- Simplifies the addition of new test types.
- Improves the overall maintainability and readability of the test suite.

This plan is motivated by the immediate need to add a new suite of tests for the `aie.analysis.productivity.processor.DiffProcessor`, which would be cumbersome under the current architecture.

## 2. Analysis of the Current Architecture: Shortcomings

### Problem 1: Divergent Scenario Formats & Parsers

The `churn_scenarios` and `attribution_scenarios` use slightly different text formats, particularly in the `[COMMIT]` metadata and the `[EXPECTED]` blocks.

**Churn Scenario Example (`01_simple_churn.txt`):**
```
[COMMIT 1: feat: add line | days_offset: 1]
--- file: case_simple_churn.txt ---
short_lived_line
---
[EXPECTED]
--- file: case_simple_churn.txt ---
7: (1, 0)
14: (1, 0)
```

**Attribution Scenario Example (`01_human_deletes_ai.txt`):**
```
[COMMIT 1: feat: add ai code | author: "AI-Agent <ai@example.com>" | category: "ai" | days_offset: 2]
--- file: case_human_deletes_ai.txt ---
ai_feature_code
---
[EXPECTED]
--- window: 14 ---
author: "AI-Agent <ai@example.com>", category: "ai", lines_churned: 1, lines_stable: 0
```

This divergence requires two separate, complex parsing methods in `tests/util/scenario_parser.py`: `_parse_file` and `_parse_attribution_file`. These methods share a lot of conceptual logic but are implemented independently, doubling the maintenance effort.

### Problem 2: Duplicated Test Harness Logic

The test harnesses (`tests/util/churn_harness.py` and `tests/util/attribution_harness.py`) contain significant duplication. Both `run_churn_test_scenario` and `run_attribution_test_scenario` perform the exact same high-level steps:
1.  Instantiate a `GitRepoBuilder`.
2.  Loop through the scenario's commit history to build a Git repository.
3.  Run a specific analysis tool on the repository.
4.  Process the results.
5.  Compare the actual results against the scenario's expectations, collecting and reporting failures.

The only significant difference is the specific analysis tool being called. The setup, repository construction, and result assertion logic is largely identical.

### Problem 3: Duplicated Data Models

The data types are duplicated and slightly out of sync.
- `tests/util/churn_types.py` defines `Commit` and `ChurnScenario`.
- `tests/util/attribution_types.py` defines its own `Commit` and `AttributionScenario`.

The `Commit` classes are nearly identical, but the attribution version includes a `category` field. This minor difference forces the creation of two separate sets of data structures, which complicates any logic that might need to operate on them generically.

### Problem 4: Poor Extensibility

Adding a new test type for `DiffProcessor` would require:
1.  Designing a new scenario format for its expected output.
2.  Writing a new parser method in `ScenarioParser`.
3.  Creating new data types in a new `diff_processor_types.py` file.
4.  Writing a new `diff_processor_harness.py` file, copying most of the logic from the other two harnesses.

This is a tedious and error-prone process that discourages the creation of new tests.

## 3. Proposed Refactoring Plan

The proposed solution is to create a single, unified framework for scenario-based testing.

### Phase 1: Unify the Foundation

#### A. Unified Data Model

Create a new module, `tests/util/scenario_types.py`, to house a generic set of data structures that can represent any test scenario.

- **`FileState(file_name: str, content: str)`**: Represents the state of a file in a commit. Replaces the current `FileChange` class.
- **`CommitSpec(message: str, author: str, days_offset: int, changes: List[FileState], metadata: Dict[str, Any] = None)`**: A generic commit specification. The `metadata` dictionary can hold arbitrary data like `category` for attribution tests or other future needs.
- **`Expectation(type: str, data: Dict[str, Any])`**: A generic container for an expected outcome.
    - `type`: A string like `'churn'`, `'attribution'`, or `'diff_lines'`.
    - `data`: A dictionary holding the specific expected values (e.g., `{'file': 'a.txt', 'window': 7, 'churned': 1}`).
- **`TestScenario(name: str, description: str, history: List[CommitSpec], expectations: List[Expectation])`**: The single, unified scenario object.

#### B. Unified Scenario Format

Adopt a single, consistent, and more easily parsable format for all scenario `.txt` files.

**Proposed Unified Format Example:**
```ini
# --- HEADER ---
name: Human Deletes AI Code
description: A human deletes a file created by an AI agent.

# --- COMMIT 1 ---
message: feat: add ai code
author: "AI-Agent <ai@example.com>"
days_offset: 2
metadata:
  category: "ai"
--- file: case_human_deletes_ai.txt ---
ai_feature_code

# --- COMMIT 2 ---
message: refactor: delete ai file
author: "Alice <human@example.com>"
days_offset: 7
metadata:
  category: "human"
--- file: case_human_deletes_ai.txt ---
(empty)

# --- EXPECTATIONS ---
- type: attribution
  window: 14
  author: "AI-Agent <ai@example.com>"
  category: "ai"
  lines_churned: 1
  lines_stable: 0
  lines_deleted: 0

- type: attribution
  window: 14
  author: "Alice <human@example.com>"
  category: "human"
  lines_churned: 0
  lines_deleted: 1
  lines_stable: 0
```

#### C. Unified Scenario Parser

Rewrite `ScenarioParser` to have a single `parse(file_path: str) -> TestScenario` method that correctly parses the new unified format into the unified data models.

### Phase 2: A Generic Test Runner

#### A. The `ScenarioHarness` Base Class

Create a new `tests/util/harness.py` module with a base class for running scenarios.

```python
class ScenarioHarness:
    def __init__(self, scenario: TestScenario, repo_path: str):
        self.scenario = scenario
        self.repo_path = repo_path
        self.builder = GitRepoBuilder(repo_path)
        self.failures = []

    def setup_repo(self):
        # This logic is shared: build the repo from scenario.history
        for commit_spec in self.scenario.history:
            # ... create commit ...

    def run_analysis(self) -> Any:
        # Abstract method to be implemented by subclasses
        raise NotImplementedError

    def assert_expectations(self, actual_results: Any):
        # Abstract method to be implemented by subclasses
        raise NotImplementedError

    def run_test(self):
        self.setup_repo()
        actual_results = self.run_analysis()
        self.assert_expectations(actual_results)
        if self.failures:
            pytest.fail("\n".join(self.failures))
```

#### B. Concrete Harness Implementations

Subclass `ScenarioHarness` for each test type. The subclasses will be lightweight, only needing to implement the analysis and assertion logic.

- **`ChurnHarness(ScenarioHarness)`**: Implements `run_analysis` to call `ChurnAnalyzer` and `assert_expectations` to check for `type: churn` expectations.
- **`AttributionHarness(ScenarioHarness)`**: Implements `run_analysis` to call `GitProductivityAnalyzer` and `assert_expectations` to check for `type: attribution` expectations.
- **`DiffProcessorHarness(ScenarioHarness)`**: The new harness. It will implement `run_analysis` to call `DiffProcessor.process_commit` and `assert_expectations` to compare the resulting `LineChange` objects against `type: diff_lines` expectations.

### Phase 3: Implementation and Migration

1.  **Create New Modules**: Implement the new `tests/util/scenario_types.py` and `tests/util/harness.py`.
2.  **Refactor `ScenarioParser`**: Update the parser to the new unified logic.
3.  **Migrate Scenarios**: Convert all `.txt` files in `churn_scenarios` and `attribution_scenarios` to the new, unified format.
4.  **Refactor Test Files**: Update `test_churn_calculation.py` and `test_churn_attribution.py` to use the new unified parser and the appropriate harness.
5.  **Add New `DiffProcessor` Test**: Create `tests/diff_scenarios/` with new scenario files. Create `tests/test_diff_processor.py`, which will be very simple, demonstrating the power of the new framework.

## 4. Benefits of the New Architecture

- **DRY (Don't Repeat Yourself)**: Code for repository setup, scenario parsing, and result reporting will exist in only one place.
- **Maintainability**: Changes to the core test logic can be made in the base harness and will propagate to all test types.
- **Extensibility**: Adding a new test type becomes a simple matter of creating a new harness subclass and defining its expectation format. No widespread code duplication is needed.
- **Readability and Consistency**: A single, clear scenario format makes tests easier to write, read, and understand for everyone.
