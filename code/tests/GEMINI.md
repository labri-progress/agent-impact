# Testing Strategy Documentation

> _This document was last updated on August 9, 2025._

This document provides a detailed overview of the scenario-based testing strategy used in the `agent-impact` repository.

## Overview

The project uses a robust, scenario-based testing strategy to ensure the accuracy of its core analysis tools. This approach is designed to create isolated, deterministic, and easy-to-understand test cases. Instead of relying on complex mocking, each test case programmatically builds a small, temporary Git repository with a precisely defined history. The analysis tools are then run on this repository, and their output is compared against a set of explicit expectations.

This strategy is implemented through a set of core components in the `tests/` directory.

---

## Core Components

### 1. Scenario Files (`tests/scenarios/**/*.txt`)

The foundation of the testing strategy is the scenario file. Each `.txt` file in a subdirectory of `tests/scenarios/` represents a complete, self-contained test case.

*   **Purpose**: To define a specific Git history and the expected outcome of an analysis run on that history.
*   **Format**: The files use a human-readable, YAML-based format, divided into clear sections (`HEADER`, `COMMIT`, `BRANCH`, `EXPECTATIONS`). This allows for easy creation and debugging of complex test cases without writing boilerplate code.

### 2. Test Harnesses (`tests/harnesses/*.py`)

A test harness is a Python class responsible for executing a specific type of analysis for a given scenario. There is a harness for each major analysis tool.

*   **Purpose**: To bridge the gap between a parsed scenario and the analysis code.
*   **Key Responsibilities**:
    1.  **`setup_repo()`**: Uses the `GitRepoBuilder` to construct the Git repository defined in the scenario's `history`.
    2.  **`run_analysis()`**: Executes the specific analysis tool it is designed to test (e.g., `DiffProcessor`, `ChurnAnalyzer`).
    3.  **`assert_expectations()`**: Compares the actual results from the analysis against the `expectations` block from the scenario and records any failures.
*   **Examples**: `ProcessorHarness`, `ChurnHarness`, `AttributionHarness`, `DailyActivityHarness`.

### 3. `GitRepoBuilder` (`tests/util/git_builder.py`)

This is a powerful utility class that programmatically creates and manipulates Git repositories.

*   **Purpose**: To abstract away the `git` command-line calls needed to build the repository history defined in a scenario.
*   **Key Methods**:
    *   `__init__()`: Initializes a new, clean Git repository in a specified directory.
    *   `make_commit()`: Creates a commit with a specific author, date, message, and a set of file changes (creations, modifications, or deletions).
    *   `create_branch()` / `checkout_branch()`: Manages branching operations.

### 4. `ScenarioParser` (`tests/util/scenario_parser.py`)

This class is responsible for reading and parsing the `.txt` scenario files into structured `TestScenario` objects that the harnesses can understand and use.

---

## Test Execution Workflow

The entire process is orchestrated by `pytest`.

1.  **Test Discovery**: A test file (e.g., `tests/test_processor.py`) uses `pytest.mark.parametrize` to discover all scenario files in its corresponding directory (e.g., `tests/scenarios/processor/`).
2.  **Harness Instantiation**: For each scenario found, a new test case is generated, and the appropriate harness (e.g., `ProcessorHarness`) is instantiated with the parsed scenario object.
3.  **Repository Setup**: The harness's `run_test()` method is called. It first invokes `setup_repo()`, which uses the `GitRepoBuilder` to create the temporary Git repository exactly as described in the scenario's `history` section.
4.  **Analysis Execution**: The harness then calls `run_analysis()`, which executes the target analysis code (e.g., `DiffProcessor.process_commit()`) against the newly created repository.
5.  **Assertion**: Finally, the harness calls `assert_expectations()`, which compares the actual output of the analysis with the data in the scenario's `expectations` block. It provides a detailed, human-readable report of any mismatches.

---

## Scenario File Format

The scenario files use a unified, YAML-based format for clarity and flexibility.

### `# --- HEADER ---`

Defines the metadata for the test case.

```yaml
name: A clear, descriptive name for the test
description: A longer explanation of what this scenario is testing.
```

### `# --- COMMIT ---`

Defines a single commit. The file can contain multiple commit blocks.

```yaml
message: "A standard commit message"
author: "Author Name <author@example.com>"
days_offset: 5  # Days relative to the analysis start date
metadata:
  category: ai # Optional metadata for the harness
changes:
  - file_name: path/to/file.py
    content: |
      This is the full, multi-line
      content of the file.
  - file_name: path/to/another/file.txt
    content: '(deleted)' # Special keyword to delete a file
  - file_name: path/to/empty.txt
    content: '' # An empty file
```

### `# --- BRANCH ---` and `# --- CHECKOUT ---`

Defines branching operations that are executed in sequence with the commits.

```yaml
# --- BRANCH feature-branch ---
# --- CHECKOUT main ---
```

### `# --- EXPECTATIONS ---`

A YAML list defining the expected outcomes. The structure of the data within each item is specific to the harness that will be used.

```yaml
- type: processor # The harness to use
  parameters:
    detect_renames: true # Optional parameters for the analysis
  expected_output:
    - file_path: new_name.txt
      added_lines: 0
      removed_lines: 0
      is_renamed_file: true
- type: churn
  file: my_file.txt
  window: 14
  churned: 1
  stable: 0
```
