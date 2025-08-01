# Plan for Daily Activity Analysis

This document outlines the plan to implement a new analysis script for calculating daily lines added and removed per author.

## Phase 1: Core Logic Implementation

1.  **New Analyzer Class (`DailyActivityAnalyzer`)**:
    *   **File**: `aie/analysis/productivity/daily_analyzer.py`
    *   **Class**: `DailyActivityAnalyzer`
    *   **Functionality**:
        *   The main method, `analyze_repository()`, will iterate through commits within a specified date range (defaulting to 2024-2025).
        *   It will calculate lines added and removed for each commit, respecting the `FileFilter` and `CommitFilter` from `aie.analysis.filters`.
        *   Results will be aggregated by author and date.

2.  **New Pipeline Script (`run_daily_activity_analysis.py`)**:
    *   **Location**: `productivity/` directory.
    *   **Functionality**:
        *   Manages the end-to-end analysis process.
        *   Handles command-line arguments: input CSV, output directory, author patterns (`--ai-patterns`, `--bot-patterns`), and a `--comparison-date`.
        *   Uses `aie.utils.parallel.run_parallel` for efficient processing of multiple repositories.
        *   The main worker will:
            1.  Clone the repository.
            2.  Classify authors.
            3.  Invoke `DailyActivityAnalyzer` to generate metrics.
        *   **Output**: A CSV file per repository with the columns: `repo_name`, `author_email`, `author_type`, `date`, `lines_added`, `lines_removed`, and `period` (if `--comparison-date` is used).

## Phase 2: Testing

A comprehensive test suite will be developed to ensure accuracy.

1.  **Test Scenarios**:
    *   **Directory**: `tests/daily_activity_scenarios/`
    *   **Content**: `.txt` files defining Git histories and expected outputs. Scenarios will cover:
        *   Simple additions and deletions.
        *   Mixed commits.
        *   Multiple authors.
        *   Commits with both source and non-source files.

2.  **Test Harness**:
    *   **File**: `tests/util/daily_activity_harness.py`
    *   **Functionality**: A harness to parse scenarios, build Git repos, run the analysis, and assert correctness.

3.  **Test Runner**:
    *   **File**: `tests/test_daily_activity.py`
    *   **Functionality**: A `pytest`-based runner to automatically discover and execute all scenarios.

## Phase 3: Integration

1.  **Pipeline Script**:
    *   **File**: `productivity/run_daily_activity_pipeline.sh`
    *   **Functionality**: An orchestrator script for the new analysis pipeline.

2.  **Documentation**:
    *   All new classes and methods will have clear docstrings.
    *   The main script will have well-documented command-line arguments.

## Confirmed Decisions

*   **Output Format**: CSV with `repo_name`, `author_email`, `author_type`, `date`, `lines_added`, `lines_removed`.
*   **Date Comparison**: A `period` column ('before'/'after') will be added when `--comparison-date` is used.
*   **Inactive Days**: Only days with author activity will be included in the output.
*   **File Renames**: Initially treated as delete + add.
*   **Author Categorization**: Will use the same `--ai-patterns` and `--bot-patterns` files as the existing productivity pipeline.
