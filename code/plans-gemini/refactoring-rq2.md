# Refactoring Analysis for `2-productivity/productivity.py`

This document outlines a plan to refactor the `2-productivity/productivity.py` script to better integrate with the shared `aie` toolkit. The goal is to improve maintainability, performance, and consistency with the rest of the project.

## 1. Functionality Summary

### `2-productivity/productivity.py`

This script is a command-line tool for analyzing developer productivity using a local Git repository. Its core functionalities are:

- **Commit Analysis**: It iterates through commits within a specified date range.
- **Diff Parsing**: For each commit, it parses the diff to identify added and deleted lines of code.
- **Line Tracking**: It calculates a hash for each line's content to track its lifecycle across commits.
- **Churn Calculation**: It determines if a recently added line is "churn" by checking if it is deleted again within a short timeframe (e.g., 7 days).
- **Commit Categorization**: It can optionally load a CSV file that maps commit hashes to specific categories (e.g., 'feature', 'bugfix', 'refactor').
- **Filtering**: It uses filters from `aie.analysis.filters` to exclude commits from bots, merge commits, and files that are auto-generated, binary, or from dependency folders. It can also exclude commits that are excessively large.
- **Metric Aggregation**: It aggregates data into periods (e.g., weekly) and calculates metrics like lines added, lines deleted, churn ratio, number of commits, and files touched for each author and category.
- **Reporting**: It prints a detailed summary to the console and can export the raw metrics to CSV or JSON files.

The script is built around several key classes:
- `LineChange`, `ChurnMetrics`, `ProductivityMetrics`: Dataclasses for data modeling.
- `CommitCategoryManager`: Handles loading commit categories from a CSV.
- `DiffProcessor`: Uses the `GitPython` library to process diffs and extract line changes.
- `ChurnAnalyzer`: Implements the logic for calculating churn.
- `GitProductivityAnalyzer`: The main orchestrator that drives the analysis and reporting.

### `aie` Package

The `aie` package is the shared toolkit for the `agent-impact` project. Its relevant modules are:

- **`aie.git.repository`**: Provides a `GitRepository` class that acts as a wrapper around the `git` command-line tool using Python's `subprocess` module. It offers a more direct and often more performant way to interact with Git repositories compared to `GitPython`. It can retrieve detailed commit logs, file history, and run arbitrary Git commands.
- **`aie.utils.parallel`**: Contains a `run_parallel` function, a high-level utility for executing a function over a list of tasks in parallel using either threads or processes. This is ideal for speeding up I/O-bound or CPU-bound tasks.
- **`aie.io.csv`**: A set of helper functions for reading and writing CSV files, intended to standardize CSV operations across the project.
- **`aie.analysis.filters`**: Provides `FileFilter` and `CommitFilter` classes, which are already used by `productivity.py`.

## 2. Refactoring Possibilities

The primary opportunity is to replace external dependencies and custom logic in `productivity.py` with components from the `aie` toolkit.

### P1: Unify Git Interaction by Replacing `GitPython`

- **Goal**: Replace the `GitPython` library with the project's standard `aie.git.repository.GitRepository`.
- **Why**:
    - **Consistency**: Aligns the script with the project's standard for Git operations.
    - **Performance**: The `subprocess`-based approach in `aie` can be significantly faster and more memory-efficient for large repositories than `GitPython`.
    - **Dependency Reduction**: Removes a major third-party dependency.
- **Challenge**: The most complex part of this refactoring is that `DiffProcessor` relies on `GitPython`'s object model (e.g., `commit.parents[0].diff(commit)`). This must be replaced with calls to `aie.git.repository.run_command` to execute `git diff-tree` or `git show` and parse the raw text output.

### P2: Boost Performance with Parallel Processing

- **Goal**: Parallelize the processing of Git commits.
- **Why**:
    - **Speed**: Analyzing diffs for thousands of commits is a slow, sequential process. Processing them in parallel would dramatically reduce the script's runtime.
    - **Efficiency**: The task is highly parallelizable, as the analysis of one commit does not depend on another.
- **How**: After refactoring to get a list of commits (per P1), the `aie.utils.parallel.run_parallel` function can be used to distribute the `DiffProcessor`'s work across multiple worker threads.

### P3: Standardize CSV Handling

- **Goal**: Use `aie.io.csv` for all CSV input and output.
- **Why**:
    - **Consistency**: Ensures all scripts in the project handle CSVs in the same way.
    - **Simplicity**: Centralizes CSV logic into the `aie` toolkit.
- **How**: Replace the `csv.DictReader` in `CommitCategoryManager` and the `pandas.DataFrame.to_csv` call in `GitProductivityAnalyzer` with the equivalent functions from `aie.io.csv`.

## 3. Concrete Refactoring Plan

The refactoring will be executed in the following steps:

### Step 1: Replace `GitPython` with `aie.git.repository.GitRepository` (Detailed)

This is the most critical part of the refactoring. The goal is to completely remove the `GitPython` dependency and use the `aie.git.repository.GitRepository` for all Git operations.

1.  **Enhance `aie.git.repository.get_commit_info`**:
    *   **Purpose**: The current method is a good starting point, but it needs to be extended to support all the data required by the productivity script.
    *   **Action**: Modify the `get_commit_info` method in `aie/git/repository.py`.
        *   Add `start_date` and `end_date` parameters. These will be translated into `--since` and `--until` flags for the `git log` command.
        *   Update the `--pretty=format` string to include parent hashes. The new format will be `format:%H|%P|%an|%ae|%ad|%B`, where `%P` is the placeholder for parent hashes.
        *   Update the parsing logic within the method to handle the new parent hash field. The 'parents' key in the returned dictionary will be a list of strings.

2.  **Update `GitProductivityAnalyzer`**:
    *   **Purpose**: Switch from `GitPython` to the `aie` Git wrapper and use the enhanced method to fetch commit data.
    *   **Action**:
        *   In `__init__`, change `self.repo = git.Repo(repo_path)` to `self.repo = aie.git.repository.GitRepository(repo_path)`. Remove the `import git`.
        *   In `analyze_repository`, replace the `self.repo.iter_commits(...)` loop with a single call to `self.repo.get_commit_info(start_date=start_date, end_date=end_date)`. This will return a list of commit data dictionaries.

3.  **Adapt `CommitFilter.should_include_commit`**:
    *   **Purpose**: The filter currently expects a `GitPython` `Commit` object. It must be adapted to work with the dictionary structure returned by `get_commit_info`.
    *   **Action**:
        *   Change the method signature to `should_include_commit(self, commit_data: dict) -> bool`.
        *   The check for merge commits `len(commit.parents) > 1` becomes `len(commit_data['parents']) > 1`.
        *   The author check `commit.author.email.lower()` becomes `commit_data['email'].lower()`.
        *   The message check `commit.message.strip()` becomes `commit_data['message'].strip()`.

4.  **Rework `DiffProcessor`**:
    *   **Purpose**: This is the core of the change. The `DiffProcessor` must be rewritten to use `git diff-tree` instead of `GitPython`'s `diff()` method.
    *   **Action**:
        *   Change `process_commit` to accept `commit_data: dict` and `repo: GitRepository`.
        *   Determine the correct `git diff-tree` command:
            *   If `not commit_data['parents']`, it's the root commit. The command is `['diff-tree', '--patch', '--root', '--ignore-blank-lines', '--ignore-space-change', commit_data['hash']]`.
            *   Otherwise, it's a regular commit. The command is `['diff-tree', '--patch', '--ignore-blank-lines', '--ignore-space-change', commit_data['parents'][0], commit_data['hash']]`. We only consider the first parent to match the original logic.
        *   Execute the command using `raw_diff = repo.run_command(command)`.
        *   Create a new private method, e.g., `_parse_raw_diff_output(self, raw_diff: str, commit_data: dict, category: str) -> List[LineChange]`.
        *   This new method will:
            *   Split `raw_diff` into per-file diffs. A reliable separator is `\ndiff --git`.
            *   For each per-file diff string:
                *   Extract the file path (e.g., from the `--- a/path` and `+++ b/path` lines).
                *   Apply the `self.file_filter.should_include_file(file_path)` check.
                *   If the file is included, pass its diff text to the existing `_parse_diff_lines` method.
        *   Modify `_parse_diff_lines` to accept `diff_text: str`, `file_path: str`, `commit_data: dict`, and `category: str`. It will no longer need a `GitPython` object. Its internal logic for parsing hunk headers (`@@...`) and `+/-` lines remains valid.
        *   Remove the now-unused `_parse_initial_commit_file` method.

### Step 2: Implement Parallel Commit Processing

1.  **Define a Worker Function**: In `GitProductivityAnalyzer.analyze_repository`, create a new `_worker_process_commit(commit_dict)` function. This function will call `self.diff_processor.process_commit(commit_dict, self.repo)` and return the resulting list of `LineChange` objects.
2.  **Integrate `run_parallel`**:
    - After filtering the list of commits, pass it to `aie.utils.parallel.run_parallel` with the worker function.
    - The result will be a list of lists. Flatten this into the `all_changes` list.

### Step 3: Standardize CSV I/O

1.  **Update `CommitCategoryManager`**: In `load_categories`, replace the manual file opening and `csv.DictReader` with a call to `aie.io.csv.read_csv`.
2.  **Update `GitProductivityAnalyzer`**: In `export_to_csv`, replace the creation of a pandas DataFrame and the call to `to_csv` with a direct call to `aie.io.csv.write_csv`.

### Step 4: Verification

1.  Execute the refactored script against a sample repository.
2.  Execute the original script against the same repository with the same arguments.
3.  Compare the console output, generated CSV files, and JSON files to ensure the numerical results are identical, proving the refactoring did not alter the core logic.
