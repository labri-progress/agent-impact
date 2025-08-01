# Plan: Move-Aware Churn Calculation

This document outlines the plan to implement and test a new variant of the churn calculation logic that intelligently handles moved lines of code within the same file.

## 1. Problem Statement

The current churn metric, based on the "Closest Predecessor" algorithm, treats a line of code that is moved within a file as a `deletion` at the old location and an `addition` at the new location. When these two events occur in the same commit, the calculated "survival time" of the line is near-zero, causing it to be incorrectly classified as **churn**.

This misclassification penalizes developers for refactoring activities like reordering functions or statements, which do not represent a true loss of functionality. The goal is to create a more accurate churn metric that recognizes line moves and distinguishes them from actual churn.

## 2. Proposed Approach & Strategy

We will introduce a "move-aware" mode to the churn analysis. The core idea is to pre-process changes within each commit to identify and filter out line moves before calculating churn and stability.

### 2.1. Implementation in `ChurnAnalyzer`

The primary changes will be encapsulated within `aie.analysis.productivity.churn.ChurnAnalyzer`. We will add a new parameter to its `__init__` method, `handle_moves: bool = False`, to enable the new logic without breaking existing functionality.

The `calculate_churn_metrics` method will be updated as follows:

1.  **Move Identification (Pre-processing):**
    *   If `handle_moves` is `True`, the method will first perform a move-detection pass on the input `changes` list.
    *   It will group all `LineChange` objects by `commit_hash` and `file_path`.
    *   Within each group, it will create two lists: one for additions and one for deletions.
    *   It will then match additions to deletions based on their `content_hash`. Each matched pair constitutes a "line move."

2.  **Filtering:**
    *   The `LineChange` objects corresponding to these identified moves will be removed from the main `additions` and `deletions` lists.
    *   A new counter for moved lines will be incremented for each pair found.

3.  **Standard Churn Calculation:**
    *   The filtered `additions` and `deletions` lists (which now exclude moved lines) will be passed to the existing survival time analysis logic.
    *   This ensures that only "true" additions and deletions are considered when calculating `lines_churned` and `lines_stable`.

This approach isolates the move-detection logic and reuses the battle-tested survival analysis for the remaining changes, ensuring a clean separation of concerns. The `DiffProcessor` will not require any changes.

### 2.2. Dataclass and Pipeline Integration

*   **`ChurnMetrics` Update:** The `aie.analysis.productivity.dataclasses.ChurnMetrics` dataclass will be updated to include a new field: `lines_moved: int`.
*   **Pipeline Argument:** The main pipeline script, `productivity/run_productivity_pipeline.py`, will be updated with a new command-line flag, `--move-aware-churn`, to control this feature.

## 3. Testing Strategy

We will extend the existing test harness to validate the move-aware churn logic. The strategy focuses on creating specific scenarios that target line movement behavior.

### 3.1. Test Harness and Scenarios

*   **Leverage Existing Harness:** We will use the existing `tests/util/churn_harness.py` and `tests/test_churn_calculation.py`.
*   **New Scenario Files:** A new directory, `tests/churn_scenarios_moves/`, will be created to hold test cases specific to line moves.
*   **Harness Extension:**
    *   The `ScenarioParser` will be updated to recognize a new `expected_moves` field in the scenario files.
    *   The `run_churn_test_scenario` function will be modified to accept a flag to run the analysis in move-aware mode and assert the `lines_moved` metric against the expected value.

### 3.2. Detailed Test Cases

The following scenarios will be created in `tests/churn_scenarios_moves/`:

**File: `01_simple_move.txt`**
*   **Commit 1:** Adds a block of three distinct lines.
*   **Commit 2:** Moves the entire block to a different location in the same file.
*   **Expected:** `lines_moved: 3`, `lines_churned: 0`, `lines_stable: 3`.

**File: `02_swap_lines.txt`**
*   **Commit 1:** Adds `line_a` on line 1, `line_b` on line 2.
*   **Commit 2:** Swaps their positions.
*   **Expected:** `lines_moved: 2`, `lines_churned: 0`, `lines_stable: 2`.

**File: `03_move_and_modify.txt`**
*   **Commit 1:** Adds `line_to_move` and `line_to_modify`.
*   **Commit 2:** Moves `line_to_move` and simultaneously changes `line_to_modify` to `line_was_modified`.
*   **Expected:** `lines_moved: 1`. The modified line should be treated as a standard deletion and addition, resulting in `lines_churned: 1`.

**File: `04_move_is_not_churn.txt`**
*   **Commit 1 (Day 1):** Adds `line_a`.
*   **Commit 2 (Day 5):** Moves `line_a`.
*   **Expected (14-day window):** `lines_moved: 1`, `lines_churned: 0`, `lines_stable: 1`. This is a critical test to ensure a move doesn't reset the line's survival clock.

**File: `05_move_one_of_two_identical_lines.txt`**
*   **Commit 1:** Adds `identical_line` to line 5 and `identical_line` to line 10.
*   **Commit 2:** Moves the `identical_line` from line 5 to line 15.
*   **Expected:** `lines_moved: 1`, `lines_churned: 0`, `lines_stable: 2`. The logic must correctly match only one of the identical lines as moved.

**File: `06_move_and_delete.txt`**
*   **Commit 1:** Adds `line_a` and `line_b`.
*   **Commit 2:** Moves `line_a` and deletes `line_b`.
*   **Expected:** `lines_moved: 1`, `lines_deleted: 1`, `lines_churned: 0`.
