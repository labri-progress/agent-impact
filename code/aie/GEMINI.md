# `aie` Package Documentation

> _This document was last updated on August 9, 2025._

This document provides a detailed overview of the `aie` package, which serves as the core, reusable toolkit for all data analysis in the `agent-impact` repository.

## Overview

The `aie` package encapsulates all the fundamental operations required for software engineering analysis. It provides a stable, well-defined API for interacting with Git repositories, calling the GitHub API, processing data, and running parallel tasks. By centralizing this functionality, the main analysis scripts in the `adoption`, `productivity`, and `quality` directories can focus on their specific logic without duplicating boilerplate code.

---

## `aie.api` - GitHub API Interaction

This package handles all communication with the GitHub API.

### `github.py`

This is the central module for any GitHub API calls. It is designed to be robust and efficient, especially when dealing with rate limits.

*   **`TokenPool` class**: A sophisticated, thread-safe class that manages a list of GitHub Personal Access Tokens (PATs). It automatically rotates tokens to distribute API load and intelligently waits if all tokens become rate-limited, finding the one that will reset soonest.
*   **`GitHubAPI` class**: The main client for making API calls. It uses the `TokenPool` to handle authentication and rate limiting automatically. It provides methods for common tasks like searching commits (`search_commits`) and fetching a repository's file list (`get_file_list_by_api`).
*   **`get_github_tokens()`**: A utility function that loads tokens from the `AIE_GITHUB_TOKENS` environment variable or the `config/tokens.ini` file.
*   **`parse_github_url()` / `get_repo_name_from_url()`**: Helper functions to extract structured information (owner, repo name) from repository URLs.

---

## `aie.git` - Local Git Repository Interaction

This package provides a high-level, object-oriented interface for interacting with local Git repositories that have already been cloned.

### `repository.py`

*   **`GitRepository` class**: This is a powerful wrapper around the `git` command-line tool. It abstracts away the complexities of running `subprocess` calls and parsing their output.
    *   **Key Methods**:
        *   `get_commit_info()`: A robust method to get a detailed history of commits, with options to filter by date, include/exclude merges, and scan all branches.
        *   `get_raw_diff_tree()`: Retrieves the raw `git diff-tree` output for a specific commit, which is the foundation for detailed code analysis.
        *   `get_file_history_metrics()`: Efficiently retrieves the creation timestamp and modification count for a list of files.
        *   `deepen_shallow_history()`: A crucial method for fixing analysis on shallow clones by fetching missing parent commits.

### `commit_hash.py`

*   A simple utility module containing a regular expression and the `is_valid()` function to verify if a string is a valid Git commit hash.

---

## `aie.analysis` - Core Analysis Logic

This is the largest package, containing the primary logic for processing and analyzing the data extracted from Git repositories.

### `classification.py`

*   This module is responsible for classifying commits based on author patterns.
*   **`classify_repository_commits()`**: The main function that takes a repository path and pattern files (for AI and bots) and returns a list of classifications for each commit. It uses `run_parallel` to speed up the process.
*   **`compile_patterns_with_names()`**: An efficient utility that compiles a list of string patterns into a single, large regular expression for fast matching.

### `filters.py`

*   This module provides a standardized way to exclude irrelevant files and commits from analysis.
*   **`FileFilter` class**: Contains extensive lists of file extensions, directories, and regex patterns that correspond to auto-generated code, build artifacts, assets, and other non-source files. Its `should_include_file()` method is used throughout the analysis code.
*   **`CommitFilter` class**: Contains patterns to identify and exclude common "noise" commits, such as merges, reverts, and automated dependency updates.

### `aie.analysis.productivity`

This sub-package contains the tools for analyzing code productivity, with a special focus on code churn.

*   **`analyzer.py` (`GitProductivityAnalyzer`)**: The main orchestrator for productivity analysis. It combines the `DiffProcessor` and `ChurnAnalyzer` to calculate detailed metrics.
*   **`processor.py` (`DiffProcessor`)**: A fundamental component that parses the output of `git diff-tree`. Its `process_commit()` method breaks down a commit into a list of `FileDiffResult` objects, each containing a list of `LineChange` objects. This provides the fine-grained, line-by-line data needed for churn and attribution analysis.
*   **`churn.py` (`ChurnAnalyzer`)**: Implements the logic for calculating code churn.
    *   **Multi-Period Analysis**: Its key feature is the ability to calculate churn across multiple time horizons simultaneously (e.g., 7, 14, and 28 days) in a single pass.
    *   **Closest Predecessor Matching**: It uses a sophisticated algorithm to match line additions to their corresponding deletions, providing a more accurate measure of line survival time.
*   **`daily_analyzer.py` (`DailyActivityAnalyzer`)**: A specialized analyzer to calculate the total lines added and removed per author, per day.
*   **`category.py` (`CommitCategoryManager`)**: A helper class to load and manage commit classifications from a CSV file, allowing analyzers to know if a commit was authored by a human, AI, or bot.
*   **`dataclasses.py`**: Defines the core data structures used throughout the productivity analysis, such as `LineChange`, `FileDiffResult`, and `ProductivityMetrics`.

### `aie.analysis.attribution`

*   **`analyzer.py` (`FileAttributionAnalyzer`)**: A new analyzer that performs attribution at the file level. It tracks the origin of every line of code (human, AI, or bot) and calculates metrics on how different author types interact (e.g., how many AI-originated lines are deleted by humans).

---

## `aie.io` - Input/Output Operations

This package contains helpers for file system operations, primarily reading and writing CSV files.

### `csv.py`

*   Provides a set of simple, robust functions for handling CSV files:
    *   `read_csv()`: Reads a CSV into a list of dictionaries (if headers exist) or a list of lists.
    *   `write_csv()`: Writes a list of dictionaries or lists to a CSV file, automatically handling headers.
    *   `read_csv_column()` / `read_csv_column_named()`: Utilities for reading a single column from a CSV.

---

## `aie.utils` - Common Utilities

This package contains miscellaneous helper modules that are used across the entire project.

### `cloning.py`

*   **`clone_repo()`**: The standardized, project-wide function for cloning Git repositories. It is highly robust, with features for:
    *   Automatic token injection for authentication.
    *   Shallow and partial cloning.
    *   Automatic retries with exponential backoff on failure.
    *   Rate limit detection.
*   **`update_repo()`**: A utility to pull the latest changes for an already-cloned repository.

### `parallel.py`

*   **`run_parallel()`**: A simple but powerful wrapper around Python's `ThreadPoolExecutor` and `ProcessPoolExecutor`. It provides a one-line way to parallelize a worker function over a list of tasks, complete with a `tqdm` progress bar. It is used by nearly every main analysis script to process repositories in parallel.

### `plotting.py`

*   Contains helper functions for generating visualizations (currently empty but intended for future use).
