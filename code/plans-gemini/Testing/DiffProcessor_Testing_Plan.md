# Plan: Comprehensive Test Suite for `DiffProcessor`

This document outlines a plan to enhance the test suite for `aie/analysis/productivity/processor.py`, specifically the `DiffProcessor` class. The goal is to add new scenarios that cover edge cases and specific parsing behaviors not fully addressed by the existing tests.

## 1. Recap of Existing Scenarios

The current `tests/processor_scenarios/` directory contains the following test cases:

*   **`01_simple_addition.txt`**: Tests adding a new file with content.
*   **`02_simple_deletion.txt`**: Tests deleting an existing file.
*   **`03_file_modification.txt`**: Tests modifying a file by adding and removing lines.
*   **`04_file_rename_as_delete_add.txt`**: Tests how a file rename is handled (as a deletion of the old path and an addition of the new path).
*   **`05a_binary_file_ignored_default.txt`**: Verifies that binary files are ignored by the default `FileFilter`.
*   **`05b_binary_file_processed_permissive.txt`**: Verifies that binary files are processed when a permissive `FileFilter` is used.
*   **`06_multiple_file_changes.txt`**: Tests a single commit that modifies one file and deletes another.
*   **`07_change_in_subdirectory.txt`**: Tests adding a file within a nested directory structure.
*   **`08_empty_file_addition.txt`**: Tests adding a file that contains no content (empty string).

These scenarios provide a good foundation for basic file operations and filter interactions.

## 2. New Test Scenarios

The following new scenarios will be created to provide more comprehensive testing for the `DiffProcessor`. These will be added to `tests/processor_scenarios/` and will utilize the existing `ProcessorHarness` in `tests/harnesses/processor.py`.

### 2.1. Whitespace-Only Modification

*   **Scenario File**: `09_whitespace_only_modification.txt`
*   **Description**: A commit introduces changes that consist solely of modifications to whitespace (e.g., changing indentation, adding/removing spaces or tabs on a line without altering non-whitespace characters).
*   **Rationale**: The `DiffProcessor` uses `git diff-tree -b` (which ignores changes in whitespace amount) and `content.strip()` when creating `LineChange` objects. This scenario will verify that such changes do not result in `added` or `deleted` `LineChange` objects, as they are considered non-substantive by the `DiffProcessor`'s current logic.
*   **Git Operations**:
    *   **Commit 1**: Add a file with a few lines of code.
    *   **Commit 2**: Modify one or more lines in the file by changing only their leading indentation or adding/removing internal whitespace.
*   **Expected Output**: The `ProcessorHarness` should report 0 `added_lines` and 0 `removed_lines` for the modified file in the second commit.

### 2.2. Root Commit with Multiple Files

*   **Scenario File**: `10_root_commit_multiple_files.txt`
*   **Description**: The very first commit in the repository introduces multiple distinct files simultaneously.
*   **Rationale**: The `_parse_diff_text` and `_parse_single_file_diff` methods are responsible for correctly splitting the raw `git diff-tree` output into per-file diffs. This scenario will ensure that the `DiffProcessor` accurately identifies and processes changes across multiple files when they are all introduced in the initial (root) commit, which uses a different `diff-tree` command (`--root`).
*   **Git Operations**:
    *   **Commit 1 (Root)**: Add `file_a.py`, `file_b.txt`, and `file_c.js` all in a single commit.
*   **Expected Output**: The `ProcessorHarness` should report `added_lines` for all lines in all three files, and `is_new_file: true` for each.

### 2.3. File Move with Content Changes

*   **Scenario File**: `11_file_move_with_content_changes.txt`
*   **Description**: A file is moved to a new location, and its content is also modified in the same commit.
*   **Rationale**: The `DiffProcessor` uses `--no-renames`, treating moves as a deletion at the old path and an addition at the new path. This scenario combines this behavior with content modification, ensuring the processor correctly attributes changes to both the old and new paths, reflecting the actual lines added/removed during the modification.
*   **Git Operations**:
    *   **Commit 1**: Add `old_directory/source_file.py` with initial content (e.g., 5 lines).
    *   **Commit 2**: Move `old_directory/source_file.py` to `new_directory/target_file.py` AND modify its content (e.g., remove 2 lines, add 3 new lines).
*   **Expected Output**: The `ProcessorHarness` should report:
    *   For `old_directory/source_file.py`: `added_lines: 0`, `removed_lines: 5`, `is_deleted_file: true`.
    *   For `new_directory/target_file.py`: `added_lines: 3`, `removed_lines: 0`, `is_new_file: true`.

### 2.4. Extensive File Modification (Multiple Hunks)

*   **Scenario File**: `12_extensive_modification_multiple_hunks.txt`
*   **Description**: A single commit introduces changes across multiple, non-contiguous sections of a file, resulting in several distinct diff hunks.
*   **Rationale**: This tests the `_parse_diff_lines` method's ability to correctly track line numbers and extract changes when a file has complex modifications spread throughout its content.
*   **Git Operations**:
    *   **Commit 1**: Add a long file (e.g., 30-50 lines) with several distinct functions or logical sections.
    *   **Commit 2**: Modify lines in the first section, then in a middle section, and finally in a last section, ensuring at least three distinct hunks are generated in the diff output.
*   **Expected Output**: The `ProcessorHarness` should report the correct total `added_lines` and `removed_lines` reflecting all changes across all hunks in the file.

### 2.5. Large Block Addition/Deletion

*   **Scenario File**: `13_large_block_changes.txt`
*   **Description**: A commit adds a large contiguous block of new code or deletes a large existing block of code.
*   **Rationale**: This tests the `DiffProcessor`'s performance and accuracy when dealing with significant, contiguous changes, ensuring it can handle large diff outputs efficiently and correctly.
*   **Git Operations**:
    *   **Commit 1**: Add a file with some initial content (e.g., 10 lines).
    *   **Commit 2 (Addition)**: Add a large block of new lines (e.g., 50-100 lines) in the middle of the file.
    *   **Commit 3 (Deletion)**: Delete a large block of existing lines (e.g., 50-100 lines) from the file.
*   **Expected Output**: The `ProcessorHarness` should report the correct `added_lines` for Commit 2 and `removed_lines` for Commit 3, corresponding to the size of the large blocks.

## 3. Implementation Steps

1.  **Create Scenario Files**: Create the `.txt` files (`09_whitespace_only_modification.txt`, `10_root_commit_multiple_files.txt`, `11_file_move_with_content_changes.txt`, `12_extensive_modification_multiple_hunks.txt`, `13_large_block_changes.txt`) in `tests/processor_scenarios/` using the unified scenario format.
2.  **Run Tests**: Execute the `pytest` suite (e.g., `pytest tests/test_diff_processor.py` or `pytest tests/`) to ensure the new scenarios are picked up and pass.
