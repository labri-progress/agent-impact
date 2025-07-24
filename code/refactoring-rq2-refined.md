# Refined Refactoring Plan for `2-productivity/productivity.py`

This document presents a concrete plan to refactor the `2-productivity/productivity.py` script. The primary goal is to align it with the project's shared `aie` toolkit, leading to significant improvements in performance, maintainability, and consistency.

## 1. Executive Summary

The refactoring is centered around three main objectives:

1.  **Replace `GitPython` with `aie.git.repository`**: Unify all Git operations under the project's standard, `subprocess`-based wrapper for better performance and to remove a heavy dependency.
2.  **Parallelize Commit Processing**: Leverage `aie.utils.parallel` to dramatically speed up the analysis of commit diffs, which is the script's main bottleneck.
3.  **Standardize I/O**: Use `aie.io.csv` for all CSV file operations to ensure consistency across the project.

The key risk lies in accurately replicating the diff-parsing logic of `GitPython` using raw `git diff-tree` output. This plan includes a rigorous verification step to mitigate this risk.

## 2. Detailed Refactoring Plan

The refactoring will be executed in three distinct phases.

### Phase 1: Core Git Logic Replacement

This phase is the most critical and involves replacing the `GitPython` dependency entirely.

1.  **Enhance `aie.git.repository.GitRepository`**:
    *   **Objective**: Make `get_commit_info` more powerful and suitable for the script's needs.
    *   **Action**: Modify `aie/git/repository.py`.
        *   Update the `get_commit_info` method signature to accept optional `start_date: datetime` and `end_date: datetime` parameters. These will be used to add `--since` and `--until` flags to the `git log` command.
        *   Modify the `--pretty=format` string to include parent hashes: `format:%H|%P|%an|%ae|%ad|%B`. The `%P` placeholder provides parent hashes.
        *   Update the internal parsing logic to split the parent hashes into a list, storing it in a `parents` key in the returned commit dictionary.

2.  **Refactor `productivity.py` Data Structures and Filters**:
    *   **Objective**: Adapt the script's data structures and filters to work with the new dictionary-based commit representation.
    *   **Action**:
        *   In `LineChange.__init__`, change the `commit` parameter from a `GitPython` object to `commit_data: dict`. Update assignments accordingly (e.g., `self.commit_hash = commit_data['hash']`, `self.timestamp = commit_data['date']`).
        *   In `CommitFilter.should_include_commit`, change the signature to accept `commit_data: dict`. Update the logic to use dictionary keys (e.g., `len(commit_data['parents']) > 1`, `commit_data['email']`, `commit_data['message']`).

3.  **Rewrite `DiffProcessor`**:
    *   **Objective**: Replace `GitPython`-based diffing with raw `git diff-tree` parsing.
    *   **Action**:
        *   Modify `DiffProcessor.process_commit` to accept `commit_data: dict` and `repo: GitRepository`.
        *   Inside `process_commit`, construct the appropriate `git diff-tree` command.
            *   **Root commit**: If `not commit_data['parents']`, use `['diff-tree', '--patch', '--root', '--no-renames', commit_data['hash']]`.
            *   **Regular commit**: Otherwise, use `['diff-tree', '--patch', '--no-renames', commit_data['parents'][0], commit_data['hash']]`. Using `--no-renames` simplifies parsing and matches the likely behavior of the original script.
        *   Execute the command with `repo.run_command(...)` to get the raw diff output.
        *   The logic in `_parse_diff_lines` for parsing hunk headers (`@@...`) and `+/-` lines remains valid and should be reused. Modify its signature to accept the raw diff text, file path, and commit dictionary.
        *   Remove the `_parse_initial_commit_file` method, as its logic is now covered by the unified `diff-tree` approach.

### Phase 2: Performance and Standardization

With the core logic refactored, this phase focuses on optimization and consistency.

1.  **Parallelize Commit Analysis**:
    *   **Objective**: Drastically reduce runtime by processing commits in parallel.
    *   **Action**: In `GitProductivityAnalyzer.analyze_repository`:
        *   First, get the full list of commit dictionaries from `get_commit_info` and filter them using `CommitFilter`.
        *   Define a simple worker function, e.g., `_worker(commit_data)`, that calls `self.diff_processor.process_commit(commit_data, self.repo)`.
        *   Pass the list of filtered commits and the worker function to `aie.utils.parallel.run_parallel`.
        *   Flatten the returned list of lists into the final `all_changes` list.

2.  **Standardize CSV Input/Output**:
    *   **Objective**: Align all CSV handling with the `aie.io.csv` module.
    *   **Action**:
        *   In `CommitCategoryManager.load_categories`, replace the `with open(...)` block and `csv.DictReader` with a single call to `aie.io.csv.read_csv`.
        *   In `GitProductivityAnalyzer.export_to_csv`, replace the `pandas` DataFrame creation and `.to_csv()` call with `aie.io.csv.write_csv`.

3.  **Clarify `pandas` Usage**:
    *   **Stance**: The `pandas` library is still used within `print_summary` for data aggregation and formatted console output. This is an acceptable use case.
    *   **Action**: No code change is required. The refactoring will focus on standardizing file I/O, not removing `pandas` where it provides clear value for in-memory analysis and presentation.

### Phase 3: Rigorous Verification

This phase ensures that the refactoring has not introduced any logical errors.

1.  **Establish a Baseline**:
    *   Select a suitable test repository.
    *   Run the **original** `productivity.py` script with a fixed set of arguments (e.g., a specific date range).
    *   Save the console output and the generated CSV/JSON files. These are the "expected results".

2.  **Test the Refactored Script**:
    *   Run the **refactored** script with the exact same repository and arguments.

3.  **Compare Outputs**:
    *   Use a file comparison tool (e.g., `diff`) to ensure the new CSV and JSON outputs are identical to the baseline.
    *   Visually inspect the console summary to confirm that all reported numbers match perfectly. Any discrepancy indicates a flaw in the refactored logic that must be fixed before completion.
