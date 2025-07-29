# Agent Impact Analysis Toolkit

This repository contains a suite of command-line tools for conducting data analysis in software engineering research. It is designed to process a large number of Git repositories, extract relevant metrics, and produce CSV files and visualizations for further study.

The toolkit is organized into two main analysis modules:
1.  **Adoption (`adoption/`)**: Analyzes the adoption of specific development tools and practices across thousands of repositories.
2.  **Productivity (`productivity/`)**: Measures developer productivity, with a focus on code churn and commit classification.

The project is built around a central library package, `aie`, which provides shared utilities for interacting with the GitHub API, managing Git repositories, and running parallel data processing tasks.

## Installation

1.  **Clone the repository:**
    ```bash
    git clone <repository-url>
    cd agent-impact/code
    ```

2.  **Create and activate a virtual environment:**

    You can use the standard `venv` module or a faster, modern alternative like `uv`.

    **Option A: Using `venv` (Standard)**
    ```bash
    python3 -m venv venv
    source venv/bin/activate
    ```

    **Option B: Using `uv` (Recommended)**
    If you don't have `uv`, install it first (`pip install uv`).
    ```bash
    uv venv
    source venv/bin/activate
    ```

3.  **Install dependencies:**
    The project uses `setuptools` for packaging and dependency management. All dependencies and script entry points are defined in `pyproject.toml`.

    **With `pip`:**
    ```bash
    pip install -e .
    ```

    **With `uv`:**
    ```bash
    uv pip install -e .
    ```
    The `-e` flag (editable mode) is recommended for development, as it allows you to modify the source code without needing to reinstall the package.

4.  **Set up GitHub API Tokens:**
    Many scripts require GitHub API access. To provide credentials, copy the template file and add your personal access tokens:
    ```bash
    cp config/tokens.ini.template config/tokens.ini
    ```
    Then, edit `config/tokens.ini` to add one or more tokens. The system will automatically rotate through them to manage rate limits.

## Usage

The toolkit is primarily used through two main pipeline scripts that orchestrate a series of analysis steps.

### 1. Tool Adoption Analysis

This pipeline analyzes which repositories are using a predefined set of tools (based on file patterns) and generates a detailed comparison report.

**To run the pipeline:**
```bash
./adoption/run_pipeline.sh <input_repos.csv> <input_patterns.csv> <output_directory>
```
*   `<input_repos.csv>`: A CSV file containing a `github_url` column with the repositories to analyze.
*   `<input_patterns.csv>`: A CSV file defining the tools and their corresponding file path patterns.
*   `<output_directory>`: A directory where all results, intermediate files, and reports will be saved.

**The pipeline generates:**
*   **Timeline Visualizations**: Plots showing the adoption of tools over time.
*   **Comparison Report (`comparison_report.pdf`)**: A rich, multi-page PDF comparing projects that adopt the tools vs. those that do not. It includes:
    *   Grouped violin plots for various metrics (e.g., popularity, activity).
    *   Statistical analysis (Mann-Whitney U test, Cohen's d effect size).
    *   Language ecosystem breakdown.
    *   Correlation analysis scatter plots.
*   **Summary CSV (`comparison_summary.csv`)**: A CSV file with the raw data from the statistical tests.

### 2. Productivity Analysis

This pipeline clones repositories and performs a code churn analysis to measure productivity.

**To run the pipeline:**
```bash
./productivity/run_pipeline.sh <input_repos.csv> <output_directory>
```
*   `<input_repos.csv>`: A CSV file containing a `github_url` column.
*   `<output_directory>`: A directory to store cloned repositories and analysis results.

### Individual Scripts

The pipelines are composed of smaller, reusable scripts that are installed as command-line entry points via `pyproject.toml`. You can also run these individually. Key scripts include:
*   `generate-file-lists`
*   `find-tools`
*   `partial-clone-repos`
*   `extract-pattern-metadata`
*   `generate-visualizations`
*   `create-comparison-report`
*   `run-productivity-pipeline`

Use the `--help` flag on any script to see its specific options.

## Testing

The project uses `pytest` for testing.

**To run the full test suite:**
```bash
./run_tests.sh
```
You can also pass arguments to `pytest`, for example, to run a specific test file:
```bash
./run_tests.sh -v tests/test_churn_calculation.py
```
