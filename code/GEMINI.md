# Gemini Project Context

> _This document was last updated on August 9, 2025._

This document summarizes the key architectural patterns, workflows, and conventions of the `agent-impact` repository.

## Project Overview

This repository appears to be a data analysis toolkit for software engineering research. The top-level directories (`adoption`, `productivity`, `quality`) suggest a focus on measuring different facets of software development. The scripts are primarily command-line tools designed to gather data from a large number of Git repositories and produce CSV files for further analysis.

## Core Toolkit: The `aie` Package

The `aie` package is the central, reusable library for this project. It contains utilities for common tasks, and new, shared functionality should be added here rather than duplicated in scripts.

### Key Modules:

*   **`aie.git.repository.py`**: A powerful wrapper class for local Git repositories. It is used for all direct Git operations on already-cloned repos.
    *   **Key Methods**: `populate_index()`, `checkout_file()`, `get_file_add_timestamp()`, `get_file_modification_count()`.
*   **`aie.utils.cloning.py`**: The centralized module for cloning repositories.
    *   **Key Methods**: `clone_repo()` which handles shallow and partial clones with robust retry logic, and `get_file_list_by_clone()` which is used as a fallback mechanism.
*   **`aie.api.github.py`**: A client for the GitHub API.
    *   **Key Features**: Manages a pool of GitHub tokens (`TokenPool`) to distribute API load and handle rate limiting effectively. It should be used for all GitHub API interactions.
*   **`aie.analysis.productivity.processor.py`**: The `DiffProcessor` class is a fundamental component for analyzing code changes.
    *   **Key Function**: Parses raw `git diff-tree` output to provide detailed, line-by-line change information for a single commit.
    *   **Key Output**: Returns a list of `FileDiffResult` objects, each detailing the status (added, modified, deleted, renamed) and specific line changes for a file.
    *   **Features**: Includes an optional `detect_renames` parameter to toggle Git's rename detection (`-M`).
*   **`aie.utils.parallel.py`**: A utility for parallel processing.
    *   **Key Method**: `run_parallel()` is the standard way to parallelize tasks that operate on a list of items (like repositories).
*   **`aie.io.csv.py`**: Contains helpers for reading from and writing to CSV files.
*   **`aie.analysis.productivity`**: A package for analyzing developer productivity, with a focus on code churn.

## Testing Strategy: Scenario-Based Harnesses

The project uses a robust, scenario-based testing strategy to ensure the accuracy of its analysis tools. This approach isolates test cases and makes them easy to create, understand, and debug.

### Core Components

*   **Scenario Files (`.txt`)**: Located in `tests/*_scenarios/`, these files define a complete test case in a human-readable format. Each file specifies a Git history (commits, authors, dates, file changes) and a set of expectations for the analysis output.
*   **Test Harnesses (`tests/harnesses/*.py`)**: These are Python classes responsible for orchestrating the execution of a test scenario. Each harness corresponds to a specific type of analysis (e.g., `ProcessorHarness`, `ChurnHarness`, `AttributionHarness`).
*   **`GitRepoBuilder` (`tests/util/git_builder.py`)**: A utility class used by the harnesses to programmatically build a temporary Git repository based on the history defined in a scenario file.
*   **`ScenarioParser` (`tests/util/scenario_parser.py`)**: This class reads and parses the `.txt` scenario files into structured `TestScenario` objects that the harnesses can use.

### Workflow

1.  A `pytest` test function (e.g., in `tests/test_processor.py`) is parameterized to run against all scenarios found in its corresponding scenario directory.
2.  For each scenario, the appropriate **Test Harness** is instantiated.
3.  The harness uses the **`GitRepoBuilder`** to create a temporary, clean Git repository that precisely matches the history defined in the scenario file.
4.  The harness then runs the specific analysis tool it is designed to test (e.g., the `DiffProcessor`).
5.  Finally, the harness compares the actual results from the analysis against the `expectations` block from the scenario file and provides a detailed report of any mismatches.

## Key Workflows & Scripts

### Adoption Workflow

The scripts in `adoption` have been refactored into a sequential data processing pipeline orchestrated by the `run_pipeline.sh` script. This script manages the entire workflow, passing an enriched CSV file from one step to the next.

The pipeline consists of the following automated steps:

1.  **`generate-file-lists.py`**: Takes an initial CSV of repository URLs. It uses an "API-first, clone-as-fallback" strategy to produce a file list for each repository and outputs an enriched CSV (`1_file_lists.csv`) containing the status and path to these file lists.

2.  **`find-tools.py`**: Consumes the CSV from the previous step and, based on a patterns file, identifies which repositories use specific tools. It enriches the CSV with boolean flags and match counts for each tool. Crucially, it also generates a new, filtered file list for each repository containing only the paths of the files that matched the patterns. It adds the path to this new file in a `matched_file_path` column, producing `2_tools_found.csv`.

3.  **`partial-clone-repos.py`**: Reads the enriched CSV and performs a partial clone (`--filter=blob:none`) of the repositories. It has an `--only-adopters` flag (used by default in the pipeline) to efficiently clone only those repos identified as using at least one tool. It outputs `3_cloned.csv` with the status and local path of each clone.

4.  **`extract-pattern-metadata.py`**: This script now performs a dual function. It takes the data from the cloning step and uses the `matched_file_path` to efficiently extract both Git history metadata (e.g., creation date, modification count) and the full file *content* for the relevant files. It enriches the manifest further, producing the final data manifest `4_metadata_extracted.csv`. It can also generate a directory of detailed reports and save the extracted file contents.

5.  **`generate-visualizations.py`**: Reads the data from the detailed reports directory (generated in step 4) to create a series of plots, including per-tool adoption timelines and a summary stacked-area chart.

6.  **`create-comparison-report.py`**: The final step, which takes the enriched data from step 4 and a separate, richer CSV of repository metrics (e.g., stars, forks). It produces a detailed PDF report (`comparison_report.pdf`) that statistically compares projects that adopt the target tools vs. those that do not, analyzing differences in popularity, activity, and maturity. It also generates a summary CSV of all statistical results.

### Adoption Classification Workflow

Separate from the main adoption pipeline, the `run_adoption_classification_pipeline.sh` script provides a focused workflow for classifying repositories into detailed AI adoption levels. It combines file-based metrics with a deep analysis of commit history to generate a final classification for each project.

The pipeline is orchestrated as follows:

1.  **Prepare Initial Manifest**: The pipeline starts with a manifest of repositories. This can be generated via the main adoption workflow or provided directly. In `--analysis-only` mode, it merges a file-metrics manifest with a pre-existing clone manifest. In standard mode, it runs `productivity/clone_repos.py` to perform an initial clone or update of the repositories.

2.  **Ensure Clones (Optional)**: A key feature of this pipeline is its robustness. If the `--ensure-clones` flag is provided, the pipeline executes the `adoption/ensure_repos_cloned.py` script. This script iterates through the manifest, checks if each repository has a valid local clone, and clones any that are missing. This guarantees that the analysis step has all the data it needs, even if the initial cloning step was incomplete. This step is crucial for making the pipeline resilient to failures and for running analysis on manifests that have not been fully pre-processed.

3.  **Run Classification Analysis**: The final step runs `adoption/run_adoption_classification.py`. This script analyzes the commit history of each cloned repository, identifies AI-authored commits using pattern matching, and combines this data with the file-based metrics from the manifest to assign a final adoption level (e.g., "Pervasive", "Commit-Driven", "Experimental"). The script was recently improved to robustly handle repositories that were newly cloned in Step 2 and may be missing file-based metrics.

### Productivity Workflow

The `productivity/run_productivity_pipeline.py` script orchestrates a productivity analysis. For each repository, it:
1.  Clones the repository.
2.  Classifies commits into categories (e.g., AI, bot, human).
3.  Analyzes the commit history to calculate productivity metrics.

A key feature of this pipeline is its **multi-period churn analysis**. The `aie.analysis.productivity.analyzer.ChurnAnalyzer` can calculate code churn across multiple time horizons simultaneously (e.g., 7, 14, and 28 days).

This is controlled via the `--churn-periods` command-line argument in `run_productivity_pipeline.py`. The final output CSV will contain flattened churn metrics for each specified period (e.g., `lines_churned_7d`, `lines_stable_14d`, etc.), providing a rich, multi-dimensional view of code stability.

## Common Conventions & Data Flow

*   **Data Input**: The primary input for workflows is typically a single CSV file containing a list of GitHub repository URLs.
*   **Data Flow**: Pipelines are often orchestrated by shell scripts (`run_pipeline.sh`). Each script in the pipeline takes a CSV file as input and produces a new, enriched CSV file as output for the next step.
*   **Data Output**: The main output is a series of enriched CSV files. Pipelines may also generate directories for clones, reports, and visualizations.
*   **Authentication**: All scripts that interact with the GitHub API use a centralized token management system located in `aie.api.github`. It automatically loads tokens from the `AIE_GITHUB_TOKENS` environment variable or a `config/tokens.ini` file. This file should be created from the `config/tokens.ini.template` and is ignored by Git.
*   **Parallelism**: Any script that processes a list of repositories is parallelized using `aie.utils.parallel.run_parallel`.
*   **Legacy Code**: Outdated or deprecated scripts are moved into a `legacy` subdirectory within their original folder.
