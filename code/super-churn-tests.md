# Plan: Comprehensive Test Suite for Churn Analyzer

## 1. Objective

The goal is to create a highly comprehensive and robust test suite for the `ChurnAnalyzer` located in `aie/analysis/productivity/churn.py`. This plan outlines the creation of numerous new test cases designed to cover a wide array of standard, complex, and edge-case scenarios. The aim is to ensure the analyzer's accuracy in tracking line survival, stability, and churn under diverse conditions.

## 2. Methodology

The existing test framework in `tests/test_churn_calculation.py` will be extended. This involves:
1.  **Expanding the `churn_sandbox_repo` fixture**: New commit scenarios will be added to the `GitRepoBuilder` sequence to create the necessary history for each test case.
2.  **Populating `EXPECTED_RESULTS`**: A corresponding entry for each new test file will be added to the `EXPECTED_RESULTS` dictionary, specifying the exact expected counts for `lines_churned` and `lines_stable` for both 7-day and 14-day survival windows.
3.  **No Change to Test Logic**: The core test execution logic, which iterates through the files and compares actual vs. expected results, will remain unchanged, as it is already designed to be data-driven.

## 3. Test Case Matrix

The following table details both existing and new proposed test cases. New cases are marked with `[NEW]`.

| Test Case ID | Scenario Description | File Name | Git Operations & Timeline | Expected (7d) | Expected (14d) | Rationale |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Basic Lifecycle** |
| TC-01 | **Simple Churn**: Line deleted well within all thresholds. | `case_simple_churn.txt` | D+0: Add line. D+4: Delete line. | (1C, 0S) | (1C, 0S) | Verifies the most basic definition of churn. |
| TC-02 | **Simple Stability**: Line survives long past all thresholds. | `case_simple_stability.txt` | D+0: Add line. (Remains for duration) | (0C, 1S) | (0C, 1S) | Verifies the most basic definition of stability. |
| TC-03 | **Boundary Churn**: Line deleted exactly on the 14-day threshold. | `case_boundary_churn.txt` | D+0: Add line. D+14: Delete line. | (0C, 1S) | (1C, 0S) | Tests the inclusivity of the threshold boundary (`<=`). A 14-day survival is churn for a 14-day window. |
| TC-04 `[NEW]` | **Boundary Stability**: Line deleted just after the 14-day threshold. | `case_boundary_stability.txt` | D+0: Add line. D+15: Delete line. | (0C, 1S) | (0C, 1S) | Confirms that survival *greater than* the threshold correctly counts as stable. |
| **Complex Lifecycles & Modifications** |
| TC-05 | **Multiple Churn Events**: Sequential removal of lines from a block. | `case_multiple_churn_events.txt` | D+1: Add a,b,c. D+5: Del a. D+9: Del c. | (1C, 2S) | (2C, 1S) | Tests tracking of multiple lines with different survival times within the same file. |
| TC-06 | **Re-adding a Deleted Line**: A line is deleted, then re-added later. | `edge_case_re_add.txt` | D+1: Add line. D+4: Del line. D+19: Re-add line. | (1C, 1S) | (1C, 1S) | Ensures the first instance is counted as churn and the second instance is correctly tracked as a new, separate line. |
| TC-07 `[NEW]` | **Rapid Re-add and Churn**: Line is added, deleted, re-added, and deleted again, all within the shortest window. | `case_churn_and_re_add.txt` | D+1: Add. D+2: Del. D+3: Add. D+4: Del. | (2C, 0S) | (2C, 0S) | Tests the analyzer's ability to track two distinct, short lifecycles for identical content. |
| TC-08 | **Line Modification**: A line's content is changed. | `edge_case_modification.txt` | D+0: Add "original". D+3: Change to "modified". | (1C, 1S) | (1C, 1S) | A modification is a deletion and an addition. The original line is churned; the new one is stable. |
| TC-09 `[NEW]` | **Rapid Modification Chain**: A line is modified twice in quick succession. | `case_modification_rapid.txt` | D+0: Add "v1". D+2: Change to "v2". D+4: Change to "v3". | (2C, 1S) | (2C, 1S) | Tests a chain of churn events where intermediate versions ("v1", "v2") are short-lived. |
| TC-10 `[NEW]` | **Undo a Change**: A line is modified, then reverted to its original state. | `case_undo_change.txt` | D+1: Add "v1". D+5: Change to "v2". D+10: Revert to "v1". | (1C, 2S) | (1C, 2S) | The intermediate line "v2" is churn. The restored "v1" is a new instance and should be tracked separately. |
| **Identical & Whitespace-only Lines** |
| TC-11 | **Identical Lines**: Two functions with an identical line; one is removed. | `edge_case_identical_lines.py` | D+3: Add func1. D+4: Add func2. D+8: Del line from func1. | (1C, 3S) | (1C, 3S) | Tests the "Closest Predecessor" logic to ensure the correct added line is matched with its deletion. |
| TC-12 | **Indentation Change**: A line is removed and re-added with different indentation. | `edge_case_indentation.py` | D+0: Add "  line". D+2: Add "    line". D+7: Del "  line". | (1C, 1S) | (1C, 1S) | Content hashes are identical, so this tests the matching logic. The original line is churn. |
| TC-13 | **Empty & Whitespace Lines**: File contains only newlines and tabs. | `edge_case_empty_and_whitespace.txt` | D+0: Add empty/whitespace lines. | (0C, 0S) | (0C, 0S) | Confirms that empty or whitespace-only lines are ignored and do not contribute to metrics. |
| **File & Author Context** |
| TC-14 | **Cross-Author Churn**: One author adds a line, another deletes it. | `case_cross_author_churn.txt` | D+0: Alice adds line. D+5: Bob deletes line. | (1C, 0S) | (1C, 0S) | Confirms that churn is tracked irrespective of the author. |
| TC-15 | **No Relevant Changes**: A file exists but is not changed during the period. | `edge_case_no_changes.txt` | D+0: Add line. D+4: Commit to another file. | (0C, 1S) | (0C, 1S) | Ensures that commits to other files do not impact the analysis of an unchanged file. |
| TC-16 `[NEW]` | **File Rename**: A file with a stable line is renamed. | `edge_case_file_rename.txt` | D+2: Add line to `old_name.txt`. D+10: Rename file to `new_name.txt`. | (1C, 1S) | (1C, 1S) | Git handles a rename as a deletion and an addition. The line in `old_name.txt` should be considered deleted (churn), and the line in `new_name.txt` is a new stable line. |
| **Interleaved & Complex Scenarios** |
| TC-17 | **Interleaved Additions**: Lines are added around an existing line, then the original is removed. | `case_interleaved_changes.py` | D+2: Add "one". D+4: Add "two". D+7: Del "one". | (1C, 1S) | (1C, 1S) | Tests accurate tracking when the file context (surrounding lines) changes. |

*C = Churned, S = Stable*

## 4. Implementation Steps

1.  Open `tests/test_churn_calculation.py`.
2.  Locate the `churn_sandbox_repo` fixture.
3.  For each `[NEW]` test case in the matrix above, add the corresponding `builder.make_commit(...)` and `builder.delete_file_and_commit(...)` calls. Use the specified file names and timelines.
4.  Locate the `EXPECTED_RESULTS` dictionary.
5.  For each `[NEW]` test case, add a new key (the file name) with the specified expected churn and stable counts for the 7 and 14-day windows.
6.  Run the tests using `pytest tests/test_churn_calculation.py` to confirm that all new and existing tests pass.

This structured approach will systematically enhance the test suite, providing strong guarantees about the correctness of the churn analysis logic.
