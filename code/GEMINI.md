# Gemini Project Context

This document summarizes the key architectural patterns, workflows, and conventions of the `agent-impact` repository.

## Project Overview

This repository appears to be a data analysis toolkit for software engineering research. The top-level directories (`1-adoption`, `2-productivity`, `3-quality`) suggest a focus on measuring different facets of software development. The scripts are primarily command-line tools designed to gather data from a large number of Git repositories and produce CSV files for further analysis.

## Core Toolkit: The `aie` Package

The `aie` package is the central, reusable library for this project. It contains utilities for common tasks, and new, shared functionality should be added here rather than duplicated in scripts.

### Key Modules:

*   **`aie.git.repository.py`**: A powerful wrapper class for local Git repositories. It is used for all direct Git operations on already-cloned repos.
    *   **Key Methods**: `populate_index()`, `checkout_file()`, `get_file_add_timestamp()`, `get_file_modification_count()`.
*   **`aie.utils.cloning.py`**: The centralized module for cloning repositories.
    *   **Key Methods**: `clone_repo()` which handles shallow and partial clones with robust retry logic, and `get_file_list_by_clone()` which is used as a fallback mechanism.
*   **`aie.api.github.py`**: A client for the GitHub API.
    *   **Key Features**: Manages a pool of GitHub tokens (`TokenPool`) to distribute API load and handle rate limiting effectively. It should be used for all GitHub API interactions.
*   **`aie.utils.parallel.py`**: A utility for parallel processing.
    *   **Key Method**: `run_parallel()` is the standard way to parallelize tasks that operate on a list of items (like repositories).
*   **`aie.io.csv.py`**: Contains helpers for reading from and writing to CSV files.

## Key Workflows & Scripts

The scripts in `1-adoption` follow a common multi-step workflow for data gathering.

1.  **File List Generation**: The first step is to get a list of all files in a set of repositories.
    *   **Primary Script**: `1-adoption/generate-file-lists.py`
    *   **Strategy**: This script is the main entry point. It uses an "API-first, clone-as-fallback" strategy. It attempts to use the very fast GitHub API and only falls back to a slower shallow clone if the API fails for a large repository.
    *   **Output**: A directory of `_files.txt` files and a summary CSV.

2.  **File & Metadata Extraction**: Once file lists are generated, other scripts use them to extract specific files or metadata from partial clones.
    *   **Primary Scripts**:
        *   `1-adoption/extract-pattern-files.py`: Extracts the *content* of files whose paths match given regex patterns.
        *   `1-adoption/extract-pattern-metadata.py`: Extracts *Git history metadata* (e.g., creation date, modification count) for files matching regex patterns.
    *   **Prerequisite**: These scripts require that the repositories have already been cloned using a partial (`--filter=blob:none`) or shallow (`--no-checkout`) strategy.

## Common Conventions & Data Flow

*   **Data Input**: The primary input for most workflows is a CSV file containing a list of GitHub repository URLs.
*   **Data Output**: The scripts typically generate multiple CSV files in a specified output directory. It's common to see per-project reports, a global summary report, and per-tool/pattern reports.
*   **Authentication**: Scripts that use the GitHub API rely on a list of hardcoded `GITHUB_TOKENS` defined at the top of the file. These must be populated with valid Personal Access Tokens to work correctly.
*   **Parallelism**: Any script that processes a list of repositories should be parallelized using `aie.utils.parallel.run_parallel`. The standard pattern is to define a `worker` function that processes a single item and a `main` function that prepares and dispatches the tasks.
*   **Legacy Code**: Outdated or deprecated scripts are moved into a `legacy` subdirectory within their original folder to preserve them for historical context without cluttering the main workflow.
