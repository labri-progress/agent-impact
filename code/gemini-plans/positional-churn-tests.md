# Plan: Positional and Ambiguous Churn Test Cases

## 1. Objective

To introduce new test cases that verify the `ChurnAnalyzer`'s "Closest Predecessor" algorithm correctly uses positional information to resolve ambiguity when identical or similar lines are present in a file. This ensures that churn is attributed to the correct line instance based on its location within the file, which is critical for accuracy.

## 2. Methodology

The existing test framework in `tests/test_churn_calculation.py` will be extended by:
1.  Adding new commit scenarios to the `churn_sandbox_repo` fixture in `GitRepoBuilder`.
2.  Adding corresponding entries for the new test files to the `EXPECTED_RESULTS` dictionary, defining the precise expected outcomes for churned and stable lines.

## 3. New Test Scenarios

The following new cases are designed to stress the position-matching logic of the churn analyzer.

| Test Case ID | Scenario Description | File Name | Git Operations & Timeline | Expected (7d) | Expected (14d) | Rationale |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Positional Matching** |
| TC-18 `[NEW]` | **Delete Middle Identical**: A file has three identical lines; the middle one is deleted. | `case_delete_middle_identical.txt` | D+1: Add `line\nline\nline`. D+5: Remove the middle line. | (1C, 2S) | (1C, 2S) | Verifies that the deletion is matched with the closest preceding addition (the second line), not the first or last. |
| TC-19 `[NEW]` | **Swap Distinct Lines**: Two distinct lines, A and B, are swapped. | `case_swap_lines.txt` | D+2: Add `line_A\nline_B`. D+6: Change content to `line_B\nline_A`. | (2C, 2S) | (2C, 2S) | A swap is a deletion of both lines at their original positions and an addition of both at new positions. This tests the handling of reordering. |
| TC-20 `[NEW]` | **Delete First, Add Last**: Delete the first of two identical lines, then add a new identical line at the end. | `case_delete_first_add_last.txt` | D+3: Add `line\nline`. D+7: Remove the first line. D+11: Add a new `line` at the end. | (1C, 2S) | (1C, 2S) | Ensures the deletion is matched with its correct predecessor and is not confused by a subsequent, non-proximate addition of identical content. |

*C = Churned, S = Stable*

## 4. Implementation Steps

1.  Open `tests/test_churn_calculation.py`.
2.  Locate the `churn_sandbox_repo` fixture.
3.  Add the `builder.make_commit(...)` calls for the three new scenarios as detailed in the matrix.
4.  Locate the `EXPECTED_RESULTS` dictionary.
5.  Add the new file names as keys with their corresponding expected metrics.
6.  Execute the test suite via `./run_tests.sh` to confirm that all new and existing tests pass.

