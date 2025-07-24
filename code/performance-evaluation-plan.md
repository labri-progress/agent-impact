# Performance Evaluation Plan: `subprocess` vs. `GitPython`

This document outlines a plan to quantitatively measure and compare the performance of the existing `subprocess`-based `aie.git.repository` with an equivalent implementation using the `GitPython` library.

## 1. Objective

The goal is to gather empirical data on two key performance metrics for fetching commit history from a Git repository:

1.  **Execution Time (Speed)**: How long does it take to retrieve a complete history of commits?
2.  **Memory Usage (Efficiency)**: What is the peak memory consumption during the operation?

The results will provide a solid, evidence-based foundation for deciding on the best core Git interaction strategy for the `aie` toolkit.

## 2. Methodology

We will create a dedicated Python script, `benchmark_performance.py`, to conduct the evaluation. This script will implement two distinct functions, one for each approach, ensuring both perform the exact same task for a fair comparison.

*   **Task**: Iterate through every commit in a repository (`--all` branches) and access the following attributes: commit hash, author name, author email, commit date, and the full commit message. Accessing the attributes is crucial to ensure we are not just measuring a lazy-loading iterator.

*   **Tooling**:
    *   **Timing**: Python's built-in `time` module will be used to measure wall-clock time for each run.
    *   **Memory Profiling**: The `memory-profiler` library will be used to measure peak memory usage.

*   **Test Subjects**: The benchmark will be run against several local Git repositories of varying sizes to understand how each approach scales:
    *   **Small**: The current `agent-impact` project repository itself.
    *   **Medium**: A moderately sized, popular open-source project (e.g., `requests` or `flask`).
    *   **Large**: A very large and complex repository (e.g., the Linux kernel, `torvalds/linux`).

## 3. Plan: `benchmark_performance.py` Script

The benchmark script will be structured as follows:

1.  **Setup**:
    *   Import necessary libraries: `time`, `argparse`, `git` (from `GitPython`), `tracemalloc` (or `memory_profiler`), and `aie.git.repository`.
    *   Use `argparse` to accept the path to the repository to be tested.

2.  **Function 1: `benchmark_subprocess(repo_path)`**:
    *   Initializes the existing `aie.git.repository.GitRepository`.
    *   Starts the timer and memory profiler.
    *   Calls `repo.get_commit_info()` to fetch all commit data into a list of dictionaries.
    *   Iterates through every dictionary in the list, accessing each value to ensure the data is fully processed.
    *   Stops the timer and profiler.
    *   Records and returns the execution time and peak memory usage.

3.  **Function 2: `benchmark_gitpython(repo_path)`**:
    *   Initializes a `git.Repo` object from `GitPython`.
    *   Starts the timer and memory profiler.
    *   Calls `repo.iter_commits('--all')` to get an iterator.
    *   Iterates through every `Commit` object yielded by the iterator. In each iteration, it will access `commit.hexsha`, `commit.author.name`, `commit.author.email`, `commit.committed_datetime`, and `commit.message`. This ensures a fair comparison by triggering the loading of commit data.
    *   Stops the timer and profiler.
    *   Records and returns the execution time and peak memory usage.

4.  **Main Execution Block**:
    *   Takes the repository path from the command line.
    *   Runs each benchmark function (e.g., 3-5 times) and averages the results to ensure statistical stability, minimizing the impact of system-level fluctuations.
    *   Prints a clear, formatted table summarizing the results for both approaches, showing the average time and peak memory for the given repository.

## 4. Execution Steps

1.  **Create the Script**: Write the `benchmark_performance.py` script according to the plan above.
2.  **Install Dependencies**: Run `pip install GitPython memory-profiler`.
3.  **Prepare Repositories**: Clone the small, medium, and large test repositories to the local machine.
4.  **Run Benchmarks**: Execute the script for each repository, e.g.:
    ```bash
    python benchmark_performance.py --repo-path /path/to/agent-impact
    python benchmark_performance.py --repo-path /path/to/flask
    python benchmark_performance.py --repo-path /path/to/linux
    ```
5.  **Analyze Results**: Collect the output from each run. The resulting data will show how each implementation performs and scales, enabling an informed decision.

## 5. Expected Outcome

The final output will be a clear set of data points comparing the two methods. We expect to see that the `subprocess` method is faster and more memory-efficient, especially on the large repository, but the data will show *by how much*. This quantitative result will allow us to weigh the trade-offs between performance and developer convenience accurately.
