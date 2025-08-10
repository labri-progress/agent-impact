# `productivity` Package Documentation

> _This document was last updated on August 9, 2025._

This document provides a detailed overview of the scripts within the `productivity` directory. These tools are designed to analyze developer productivity across software projects, with a focus on metrics like code churn, daily activity, and commit classifications.

## Overview

The `productivity` scripts form two primary analysis pipelines. The main pipeline is an end-to-end workflow that takes a list of repositories and produces detailed, multi-period churn and productivity metrics. A second, more specialized pipeline focuses on generating daily activity data and visualizations to compare different groups of developers (e.g., AI vs. Human).

---

## Core Workflows & Scripts

### 1. Main Productivity Pipeline (`run_productivity_pipeline.py`)

This is the primary, all-in-one script for conducting a deep productivity analysis. It is designed to be a single entry point for a comprehensive analysis.

*   **Input**: A simple CSV file containing a list of repository URLs.
*   **Workflow**:
    1.  **Cloning**: For each repository, it calls the robust `aie.utils.cloning.clone_repo` utility to ensure a local copy is available.
    2.  **Commit Classification**: It runs the `aie.analysis.classification.classify_repository_commits` function to categorize every commit as 'ai', 'bot', or 'human' based on author patterns.
    3.  **Productivity Analysis**: It then uses the `aie.analysis.productivity.analyzer.GitProductivityAnalyzer` to perform the core analysis. This includes calculating lines added, deleted, and, most importantly, code churn across multiple, configurable time windows (e.g., 7, 14, and 28 days) in a single pass.
    4.  **File Attribution (Optional)**: If run with the `--file-attribution` flag, it will also perform a detailed file-level attribution analysis using the `aie.analysis.attribution.analyzer.FileAttributionAnalyzer`.
*   **Output**: A set of CSV files for each repository, containing the commit classifications, detailed productivity metrics, and optional file attribution data.

### 2. Daily Activity Pipeline (`run_daily_activity_pipeline.sh`)

This is a more specialized workflow designed to compare the daily coding activity of different developer cohorts (e.g., tool adopters vs. non-adopters).

The pipeline is orchestrated as follows:

1.  **`select_projects.py`**:
    *   **Input**: A large manifest file from the `adoption` pipeline, which contains information about which tools each repository uses.
    *   **Action**: Filters and samples this manifest to create a balanced cohort of projects. For example, it can select N projects that exclusively use "Tool A" and N projects that use no tools.
    *   **Output**: A smaller, focused CSV (`selected_repos.csv`) containing the repositories to be analyzed.

2.  **`clone_repos.py`**:
    *   **Input**: The `selected_repos.csv` from the previous step.
    *   **Action**: Clones or updates all repositories in the manifest, ensuring they are available locally for analysis. It uses shallow clones and the "deepen" feature to be efficient.
    *   **Output**: A "clean" manifest (`cloned_repos.csv`) containing only the repositories that were successfully cloned.

3.  **`run_daily_activity_analysis.py`**:
    *   **Input**: The `cloned_repos.csv` manifest.
    *   **Action**: For each repository, it first classifies all commits (similar to the main pipeline) and then runs the `aie.analysis.productivity.daily_analyzer.DailyActivityAnalyzer` to calculate the total lines added and removed per author, per day.
    *   **Output**: A detailed CSV for each repository containing the daily activity metrics.

4.  **`generate_daily_activity_visualizations.py`**:
    *   **Input**: The directory containing the daily activity CSVs from the previous step.
    *   **Action**: Generates multi-page PDF reports containing violin plots that visualize the distribution of daily productivity for each author, categorized by type (AI vs. Human).
    *   **Output**: A set of PDF files, one for each project.

### Utility Scripts

*   **`merge_manifests.py`**: A helper utility used in various pipelines to merge two CSV manifests based on a common URL column. This is useful for combining data from different pipeline stages.
