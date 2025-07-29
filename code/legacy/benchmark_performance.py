"""
Benchmark script to compare the performance of subprocess-based Git interaction
versus the GitPython library for fetching commit history.

Usage for timing comparison:
    python benchmark_performance.py --repo-path /path/to/your/repo

Usage for memory profiling:
    pip install memory-profiler
    mprof run benchmark_performance.py --repo-path /path/to/your/repo
    mprof plot
"""

import argparse
import time
import sys
import os
from memory_profiler import profile

# Add the parent directory to the path to allow importing 'aie'
sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..')))

try:
    import git
    from aie.git.repository import GitRepository
except ImportError as e:
    print(f"Error: A required library is not installed. {e}", file=sys.stderr)
    print("Please run: pip install GitPython memory-profiler", file=sys.stderr)
    sys.exit(1)


@profile
def benchmark_subprocess(repo_path: str):
    """
    Benchmarks the subprocess-based approach using aie.git.repository.
    """
    print("--- Running Subprocess Benchmark ---")
    repo = GitRepository(repo_path)

    start_time = time.perf_counter()

    commits = repo.get_commit_info(include_merges=True)

    # Ensure all data is accessed to prevent lazy loading from skewing results
    commit_count = 0
    for commit_data in commits:
        _ = (
            commit_data['hash'],
            commit_data['author'],
            commit_data['email'],
            commit_data['date'],
            commit_data['message']
        )
        commit_count += 1

    end_time = time.perf_counter()

    elapsed = end_time - start_time
    print(
        f"Subprocess: Found {commit_count} commits in {elapsed:.4f} seconds.")
    return elapsed


@profile
def benchmark_gitpython(repo_path: str):
    """
    Benchmarks the GitPython library approach.
    """
    print("\n--- Running GitPython Benchmark ---")
    repo = git.Repo(repo_path)

    start_time = time.perf_counter()

    commits = repo.iter_commits(
        '--all', '--no-merges' if '--no-merges' in sys.argv else None)

    # Ensure all data is accessed
    commit_count = 0
    for commit in commits:
        _ = (
            commit.hexsha,
            commit.author.name,
            commit.author.email,
            commit.committed_datetime,
            commit.message
        )
        commit_count += 1

    end_time = time.perf_counter()

    elapsed = end_time - start_time
    print(f"GitPython: Found {commit_count} commits in {elapsed:.4f} seconds.")
    return elapsed


def main():
    parser = argparse.ArgumentParser(
        description="Benchmark GitPython vs. subprocess for commit history retrieval.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        '--repo-path',
        required=True,
        help="Absolute path to the local Git repository to benchmark."
    )
    parser.add_argument(
        '--runs',
        type=int,
        default=3,
        help="Number of times to run each benchmark to get an average."
    )
    args = parser.parse_args()

    if not os.path.isdir(args.repo_path):
        print(
            f"Error: Repository path not found at '{args.repo_path}'", file=sys.stderr)
        sys.exit(1)

    print(f"Starting benchmark for repository: {args.repo_path}")
    print(f"Number of runs per implementation: {args.runs}\n")

    subprocess_times = []
    gitpython_times = []

    # The @profile decorator for memory profiling only works once per function call,
    # so we only do one run if memory profiling is detected.
    # `mprof` works by re-executing the script, so we don't need to loop.
    is_mprof_run = 'mprof' in sys.argv[0]
    runs = 1 if is_mprof_run else args.runs

    for i in range(runs):
        print(f"\n===== Run {i + 1}/{runs} =====")
        subprocess_times.append(benchmark_subprocess(args.repo_path))
        gitpython_times.append(benchmark_gitpython(args.repo_path))

    if not is_mprof_run:
        avg_subprocess = sum(subprocess_times) / runs
        avg_gitpython = sum(gitpython_times) / runs

        print("\n\n===== Average Execution Time =====")
        print(f"Subprocess Approach: {avg_subprocess:.4f} seconds")
        print(f"GitPython Approach:  {avg_gitpython:.4f} seconds")

        faster_method = "Subprocess" if avg_subprocess < avg_gitpython else "GitPython"
        slower_method_time = max(avg_subprocess, avg_gitpython)
        faster_method_time = min(avg_subprocess, avg_gitpython)

        if faster_method_time > 0:
            diff_percent = (slower_method_time -
                            faster_method_time) / faster_method_time * 100
            print(
                f"\nResult: The {faster_method} approach was {diff_percent:.2f}% faster.")
        print("====================================")
    else:
        print("\n\n===== Memory Profiling Run Complete =====")
        print("To see the memory usage graph, run:")
        print("mprof plot")
        print("=======================================")


if __name__ == "__main__":
    main()
