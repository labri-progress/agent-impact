# Testing Plan: Churn Calculation

This document details the testing strategy for verifying the core churn calculation logic in `aie/analysis/productivity/churn.py`. The goal is to ensure our algorithm for identifying churned and stable lines is accurate and robust across a wide variety of scenarios, independent of author or category attribution.

## 1. Testing Strategy: The "Churn Sandbox" Repository

We will create a dedicated, programmatically-built Git repository named `tests/churn_sandbox_repo`. This repo will serve as a controlled environment to test the churn calculation logic.

### 1.1. Test Harness (`tests/test_churn_calculation.py`)

A `pytest` test file will orchestrate the entire process:

1.  **Setup (`setup_churn_repo` function):**
    *   This function will be responsible for building the `churn_sandbox_repo`.
    *   It will be idempotent, checking if the repo already exists before creating it.
    *   It will use `subprocess` to execute a scripted sequence of `git` commands, creating files and making commits with specific content, authors, and **precisely controlled dates** to test different churn windows.

2.  **Test Execution:**
    *   The test functions will invoke the refactored `ChurnAnalyzer` on the sandbox repo.
    *   The analysis will be run with multiple churn thresholds simultaneously (e.g., 7, 14, and 30 days) to ensure the logic works for different time windows in a single pass.

3.  **Assertion:**
    *   Each test case (represented by a file in the repo) will have a corresponding assertion block.
    *   The test will compare the calculated metrics (`lines_churned`, `lines_stable`) for each file against hardcoded, expected values for each churn window.

### 1.2. Test Case Design Philosophy

The files within the `churn_sandbox_repo` will be self-documenting. Their names will describe the scenario they test, and their content will be crafted to trigger specific behaviors in the churn analyzer.

---

## 2. Detailed Test Cases for Churn Calculation

The following scenarios will be implemented as versioned files within the `churn_sandbox_repo`.

### 2.1. Foundational Cases

**File: `case_simple_churn.txt`**
*   **Commit 1 (Day 1):** Adds line `"short_lived_line"`.
*   **Commit 2 (Day 5):** Deletes `"short_lived_line"`.
*   **Expected (7-day window):** 1 churned, 0 stable.
*   **Expected (14-day window):** 1 churned, 0 stable.

**File: `case_simple_stability.txt`**
*   **Commit 1 (Day 1):** Adds line `"very_stable_line"`.
*   **Commit 2 (Day 40):** No change to the line.
*   **Expected (7, 14, 30-day windows):** 0 churned, 1 stable.

**File: `case_boundary_churn.txt`**
*   **Commit 1 (Day 1):** Adds line `"churn_at_boundary"`.
*   **Commit 2 (Day 15):** Deletes `"churn_at_boundary"`.
*   **Expected (7-day window):** 0 churned, 1 stable (survived > 7 days).
*   **Expected (14-day window):** 1 churned, 0 stable (survived <= 14 days).

### 2.2. Multiple and Interleaved Churn Events

**File: `case_multiple_churn_events.txt`**
*   **Commit 1 (Day 2):** Adds `"line_a"`, `"line_b"`, `"line_c"`.
*   **Commit 2 (Day 6):** Deletes `"line_a"`.
*   **Commit 3 (Day 10):** Deletes `"line_c"`.
*   **Commit 4 (Day 20):** No change to `"line_b"`.
*   **Expected (7-day window):** 1 churned (`line_a`), 1 stable (`line_c`), 1 stable (`line_b`).
*   **Expected (14-day window):** 2 churned (`line_a`, `line_c`), 1 stable (`line_b`).

**File: `case_interleaved_changes.py`**
*   **Commit 1 (Day 3):** Adds `print("one")` at line 1.
*   **Commit 2 (Day 5):** Adds `print("two")` at line 2.
*   **Commit 3 (Day 8):** Deletes `print("one")` from line 1.
*   **Expected (7-day window):** 1 churned, 1 stable.

### 2.3. Edge Cases for Robustness

**File: `edge_case_identical_lines.py`**
*   **Commit 1 (Day 4):** Adds `return 0` to line 5.
*   **Commit 2 (Day 5):** Adds `return 0` to line 10.
*   **Commit 3 (Day 9):** Deletes `return 0` from line 5.
*   **Expected (14-day window):** 1 churned, 1 stable. This validates the "closest predecessor" matching logic.

**File: `edge_case_re_add.txt`**
*   **Commit 1 (Day 2):** Adds `"recycled_line"`.
*   **Commit 2 (Day 5):** Deletes `"recycled_line"`.
*   **Commit 3 (Day 20):** Adds `"recycled_line"` back again.
*   **Expected (14-day window):** 1 churned event from the first add/delete cycle. The re-added line is a new, stable line. Total: 1 churned, 1 stable.

**File: `edge_case_indentation.py`**
*   **Commit 1 (Day 1):** Adds `  indented_line`.
*   **Commit 2 (Day 3):** Adds `    indented_line`.
*   **Commit 3 (Day 8):** Deletes `  indented_line`.
*   **Expected (14-day window):** 1 churned, 1 stable. This verifies that syntactically significant whitespace changes produce different hashes.

**File: `edge_case_modification_as_churn.txt`**
*   **Commit 1 (Day 1):** Adds `"original_line"`.
*   **Commit 2 (Day 4):** Replaces `"original_line"` with `"modified_line"` (this is a deletion of the old line and an addition of the new one).
*   **Expected (7-day window):** 1 churned (`"original_line"`), 1 stable (`"modified_line"`).

**File: `edge_case_no_changes.txt`**
*   **Commit 1 (Day 1):** Adds a file with content.
*   **Commit 2 (Day 5):** A commit that does not touch this file.
*   **Expected:** The metrics for this file should not change.

**File: `edge_case_empty_and_whitespace.txt`**
*   **Commit 1 (Day 1):** Adds a file containing only empty lines and lines with mixed spaces and tabs.
*   **Expected:** The analyzer should produce zero `LineChange` objects and therefore zero churn/stability metrics for this file.

### 2.4. Cross-Author Interaction Case

This case is critical for validating the core fix described in the refactoring plan: churn must be tracked regardless of who adds or deletes a line. This test verifies the *detection* of churn, which is distinct from the more complex *attribution* scenarios tested in `test_churn_attribution.py`.

**File: `case_cross_author_churn.txt`**
*   **Commit 1 (Day 1):** Author **Alice** adds `"line_added_by_alice"`.
*   **Commit 2 (Day 6):** Author **Bob** deletes `"line_added_by_alice"`.
*   **Expected (7-day window):** 1 churned line.
*   **Expected (14-day window):** 1 churned line.
