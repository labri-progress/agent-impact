#!/usr/bin/env python3
"""
A consolidated, parallel, and resumable "big task" pipeline for adoption analysis.

This script encapsulates the logic of the entire 4-step adoption pipeline.
It processes a list of repositories from a CSV file in parallel.
It is resumable, saving the state of each completed repository, so it can be
restarted without losing progress.

Usage:
  python adoption/big_task.py <input_repos.csv> <patterns.csv> <output_dir> <final_report.csv>

Example:
  python adoption/big_task.py repos.csv config/file-patterns.csv output/big_task_run final_results.csv
"""

import argparse
import csv
import json
import re
import sys
import os
import tempfile
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse
from typing import Dict, List, Tuple, Any
from collections import defaultdict, deque

from aie.api.github import GitHubAPI, RepositoryTooLargeError, get_github_tokens, parse_github_url, get_repo_name_from_url
from aie.git.repository import GitRepository
from aie.utils import cloning, parallel
from aie.io import csv as aie_csv

# --- Utility Functions (Consolidated from multiple scripts) ---


def encode_path(path: str) -> str:
    """
    Make a file-system-safe encoding of a relative path.
    Example: "src/foo/bar.txt" -> "src_foo_bar.txt"
    """
    return re.sub(r'[^A-Za-z0-9._-]', '_', path)


def load_and_compile_tool_patterns(patterns_csv: str) -> Dict[str, re.Pattern]:
    """Loads patterns from a CSV and compiles them into a single regex per tool."""
    patterns_by_tool = defaultdict(list)
    try:
        with open(patterns_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                tool_name = row['tool_name'].strip()
                pattern_str = row['file_pattern'].strip()
                # Escape dots to treat them as literals, not wildcards
                if '.' in pattern_str and r'\.' not in pattern_str:
                    pattern_str = pattern_str.replace('.', r'\.')
                # Ensure the pattern matches from the start of the path or after a slash
                if not pattern_str.startswith('(^|/)') and not pattern_str.startswith('^'):
                    pattern_str = '(^|/)' + pattern_str
                patterns_by_tool[tool_name].append(pattern_str)
    except FileNotFoundError:
        print(
            f"Error: Pattern file '{patterns_csv}' not found.", file=sys.stderr)
        sys.exit(1)

    compiled_patterns = {}
    for tool_name, patterns in patterns_by_tool.items():
        # Combine all patterns for the tool into a single regex string
        combined_regex_str = "|".join(f"({p})" for p in patterns)
        compiled_patterns[tool_name] = re.compile(combined_regex_str)

    return compiled_patterns


def timestamp_to_str(ts: int) -> str:
    """Converts a Unix timestamp to a string, or returns empty string."""
    if ts is None:
        return ""
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def print_rate_limit_summary(rate_limits: Dict[str, Dict]):
    """Prints a formatted summary of the current rate limit status."""
    print("\n📊 Current Rate Limit Status:")
    if not rate_limits:
        print("  - No token status available.")
        return

    for token, limits in sorted(rate_limits.items()):
        token_short = f"{token[:8]}...{token[-4:]}"
        remaining = limits.get('remaining', 'N/A')
        reset_time_ts = limits.get('reset_time', 0)
        reset_time_str = datetime.fromtimestamp(
            reset_time_ts).strftime('%H:%M:%S') if reset_time_ts else 'N/A'
        print(
            f"  - Token {token_short}: {remaining} requests remaining (resets at {reset_time_str})")
    print("")


# --- Core Pipeline Logic (The "Big Task" Worker) ---

def process_repository_task(task: Dict[str, Any]) -> Dict[str, Any]:
    """
    Main worker function that runs the entire 4-step pipeline for a single repo.
    Designed to be called by `aie.utils.parallel.run_parallel`.
    """
    repo_url = task["url"]
    tool_patterns = task["tool_patterns"]
    temp_clone_dir = task["temp_clone_dir"]
    tokens = task["tokens"]
    tool_output_dirs = task.get("tool_output_dirs")  # May not be present
    clone_timeout = task.get("clone_timeout", 600)

    # Each worker process creates its own API client from the passed token list
    api_client = GitHubAPI(tokens=tokens)

    final_result = {"url": repo_url, "status": "Failed", "data": {}}

    try:
        # Step 1: Get file list
        owner, repo = parse_github_url(repo_url)
        if not owner or not repo:
            raise ValueError("Invalid GitHub URL")

        try:
            file_list = api_client.get_file_list_by_api(owner, repo)
        except RepositoryTooLargeError:
            clone_token = api_client.token_pool.get_token()
            file_list = cloning.get_file_list_by_clone(
                repo_url, token=clone_token, timeout=clone_timeout)
            if file_list is None:
                raise RuntimeError("Clone fallback for file list failed.")

        # Step 2: Find tools (optimized)
        all_matched_files = set()
        for combined_pattern in tool_patterns.values():
            for file_path in file_list:
                if combined_pattern.search(file_path):
                    all_matched_files.add(file_path)

        if not all_matched_files:
            final_result["status"] = "Success (Not an Adopter)"
            final_result["rate_limit_status"] = api_client.get_updated_rate_limits()
            return final_result

        matched_files = sorted(list(all_matched_files))

        # Step 3: Partial clone
        repo_name = get_repo_name_from_url(repo_url)
        clone_path = os.path.join(temp_clone_dir, repo_name)
        if not cloning.clone_repo(repo_url, clone_path, partial=True, no_checkout=True, timeout=clone_timeout):
            raise RuntimeError("Cloning process failed.")

        # Step 4: Extract metadata
        git_repo = GitRepository(clone_path)
        git_repo.populate_index()
        all_history = git_repo.get_file_history_metrics(
            file_paths=matched_files)

        file_metrics = []
        files_extracted_count = 0
        for rel_path in matched_files:
            # Find which tools match this specific file path (optimized)
            matched_tools_for_file = [
                tool_name for tool_name, combined_pattern in tool_patterns.items()
                if combined_pattern.search(rel_path)
            ]
            if not matched_tools_for_file:
                continue

            file_content = git_repo.get_file_content_from_blob(rel_path)
            if file_content is None:
                print(
                    f"Warning: Could not get content for file from blob: {rel_path} in {repo_url}", file=sys.stderr)
                continue

            n_lines = len(file_content.splitlines())

            # If requested, write the extracted file content
            if tool_output_dirs:
                for tool in matched_tools_for_file:
                    encoded_name = f"{repo_name}__{encode_path(rel_path)}"
                    dest_file = tool_output_dirs[tool] / encoded_name
                    with open(dest_file, 'w', encoding='utf-8') as f_out:
                        f_out.write(file_content)
                files_extracted_count += 1

            history = all_history.get(rel_path, {})
            for tool in matched_tools_for_file:
                file_metrics.append({
                    "tool_name": tool, "file_path": rel_path,
                    "added_timestamp": history.get('added_timestamp'),
                    "modifications": history.get('modifications', 0),
                    "lines": n_lines
                })

        final_result["status"] = "Success"
        final_result["data"] = {"files": file_metrics,
                                "files_extracted": files_extracted_count}
        final_result["rate_limit_status"] = api_client.get_updated_rate_limits()
        return final_result

    except Exception as e:
        # Log error but don't stop the whole pipeline
        print(f"ERROR processing {repo_url}: {e}", file=sys.stderr)
        final_result["data"] = {"error": str(e)}
        if 'api_client' in locals() and api_client:
            final_result["rate_limit_status"] = api_client.get_updated_rate_limits()
        return final_result


def aggregate_results(results_dir: Path, output_csv: str, all_tools: List[str]):
    """Reads all individual result JSONs and creates a final summary CSV."""
    print("\n--- Aggregating all results into final CSV ---")
    
    # Check if the output file already exists to determine if we need to append.
    output_path = Path(output_csv)
    existing_data = []
    if output_path.exists():
        try:
            existing_data = aie_csv.read_csv(output_csv)
        except (IOError, csv.Error) as e:
            print(f"Warning: Could not read existing CSV file at {output_csv}. It might be corrupted or empty. Starting fresh. Error: {e}", file=sys.stderr)
            existing_data = []

    existing_urls = {row['url'] for row in existing_data}
    
    all_rows = existing_data
    new_rows_added = 0

    for result_file in results_dir.glob("*.json"):
        with open(result_file, 'r', encoding='utf-8') as f:
            result = json.load(f)

        repo_url = result.get("url")
        if repo_url in existing_urls:
            continue # Skip if this repo's data is already in the CSV

        status = result.get("status")
        data = result.get("data", {})

        row = {"url": repo_url,
               "pipeline_status": status, "error_message": ""}

        if status == "Failed":
            row["error_message"] = data.get("error", "Unknown error")
            all_rows.append(row)
            new_rows_added += 1
            continue

        if status == "Success (Not an Adopter)":
            row["uses_any_tool"] = False
            all_rows.append(row)
            new_rows_added += 1
            continue

        # If we reach here, it was a successful run on an adopter
        row["uses_any_tool"] = True
        file_metrics = data.get("files", [])

        # Aggregate stats for the repo
        row["matched_files_count"] = len(
            set(m['file_path'] for m in file_metrics))
        row['matched_files_lines'] = sum(m['lines'] for m in file_metrics)
        row['matched_files_mods'] = sum(
            m['modifications'] for m in file_metrics)
        row['files_extracted'] = data.get('files_extracted', 0)

        valid_timestamps = [m['added_timestamp']
                            for m in file_metrics if m['added_timestamp'] is not None]
        row['earliest_adoption_ts'] = timestamp_to_str(
            min(valid_timestamps) if valid_timestamps else None)

        # Per-tool stats
        for tool in all_tools:
            tool_timestamps = [m['added_timestamp']
                               for m in file_metrics if m['tool_name'] == tool and m['added_timestamp'] is not None]
            row[f'adoption_ts_{tool}'] = timestamp_to_str(
                min(tool_timestamps) if tool_timestamps else None)

        all_rows.append(row)
        new_rows_added += 1

    if not all_rows:
        print("No results to aggregate.")
        return

    if new_rows_added == 0:
        print("No new results to add to the summary file.")
        return

    # Write to CSV
    # Collect all unique keys from all result dictionaries to create a complete header.
    # This prevents errors if the first repository is not an adopter and has missing columns.
    all_keys = set()
    for row in all_rows:
        all_keys.update(row.keys())
    headers = sorted(list(all_keys))

    # A bit of header ordering for readability
    first_cols = ['url', 'pipeline_status',
                  'uses_any_tool', 'earliest_adoption_ts']
    # Filter first_cols to only include keys that are actually present
    final_headers = [h for h in first_cols if h in headers]
    # Add the rest of the headers
    final_headers.extend([h for h in headers if h not in final_headers])

    aie_csv.write_csv(output_csv, all_rows, headers=final_headers)
    print(
        f"✅ Final report with {len(all_rows)} repositories written to {output_csv}")


def write_detailed_reports(output_dir: Path, results_dir: Path, tool_patterns: dict):
    """
    Writes the detailed, original-style reports to the specified directory.
    """
    print("Writing detailed reports...")
    projects_dir = output_dir / "projects"
    tools_dir = output_dir / "tools"
    projects_dir.mkdir(parents=True, exist_ok=True)
    tools_dir.mkdir(exist_ok=True)

    global_summary_rows = []
    tool_adoption_map = {tool: {} for tool in tool_patterns.keys()}

    all_results = []
    for result_file in results_dir.glob("*.json"):
        with open(result_file, 'r', encoding='utf-8') as f:
            all_results.append(json.load(f))

    for result in all_results:
        if result.get("status") != "Success" or not result.get("data", {}).get("files"):
            continue

        url = result["url"]
        repo_name = get_repo_name_from_url(url)
        if not repo_name:
            print(
                f"Warning: Could not derive repo name from URL '{url}' for detailed report, skipping.", file=sys.stderr)
            continue

        metrics = result["data"]["files"]

        # Write per-repo CSV
        per_repo_csv_path = projects_dir / f"{repo_name}_metrics.csv"
        with open(per_repo_csv_path, 'w', newline='', encoding='utf-8') as outcsv:
            writer = csv.writer(outcsv)
            writer.writerow(['tool_name', 'file_path',
                            'added_timestamp', 'lines', 'modifications'])
            for m in metrics:
                writer.writerow([
                    m['tool_name'], m['file_path'], timestamp_to_str(
                        m['added_timestamp']),
                    m['lines'], m['modifications']
                ])

        # Aggregates for global and tool summaries
        repo_total_lines = sum(m['lines'] for m in metrics)
        repo_total_mods = sum(m['modifications'] for m in metrics)
        valid_timestamps = [m['added_timestamp']
                            for m in metrics if m['added_timestamp'] is not None]
        repo_earliest_added = min(
            valid_timestamps) if valid_timestamps else None

        global_summary_rows.append([
            repo_name, timestamp_to_str(repo_earliest_added), len(metrics),
            repo_total_lines, repo_total_mods
        ])

        for tool in tool_patterns.keys():
            tool_timestamps = [m['added_timestamp']
                               for m in metrics if m['tool_name'] == tool and m['added_timestamp'] is not None]
            if tool_timestamps:
                tool_adoption_map[tool][repo_name] = min(tool_timestamps)

    # Write global summary CSV
    global_csv_path = output_dir / "global_summary.csv"
    with open(global_csv_path, 'w', newline='', encoding='utf-8') as globalcsv:
        writer = csv.writer(globalcsv)
        writer.writerow(['repo', 'first_file_added_timestamp',
                        'total_files', 'total_lines', 'total_modifications'])
        global_summary_rows.sort()
        writer.writerows(global_summary_rows)

    # Write per-tool adoption CSVs
    for tool, repo_map in tool_adoption_map.items():
        if not repo_map:
            continue
        tool_csv_path = tools_dir / f"{tool}_adoption.csv"
        with open(tool_csv_path, 'w', newline='', encoding='utf-8') as toolcsv:
            writer = csv.writer(toolcsv)
            writer.writerow(['repo', 'first_adoption_timestamp'])
            for repo_name, ts in sorted(repo_map.items()):
                writer.writerow([repo_name, timestamp_to_str(ts)])

    print(f"Detailed reports written to {output_dir}")


def write_adoption_statistics(output_csv: str, results_dir: Path, all_tools: List[str], total_repos: int):
    """Calculates and writes adoption statistics to a CSV file."""
    print("\n--- Calculating adoption statistics ---")

    repos_with_tools = set()
    tool_summary = defaultdict(dict)

    for result_file in results_dir.glob("*.json"):
        with open(result_file, 'r', encoding='utf-8') as f:
            result = json.load(f)

        if result.get("status") == "Success":
            repo_url = result["url"]
            repos_with_tools.add(repo_url)

            file_metrics = result.get("data", {}).get("files", [])
            for metric in file_metrics:
                tool_name = metric["tool_name"]
                tool_summary[repo_url][tool_name] = tool_summary[repo_url].get(
                    tool_name, 0) + 1

    with open(output_csv, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['metric', 'value', 'percentage'])

        repos_using_any_tool = len(repos_with_tools)
        any_tool_pct = (repos_using_any_tool / total_repos *
                        100) if total_repos else 0

        writer.writerow(['total_repositories_analyzed', total_repos, '100.0%'])
        writer.writerow(
            ['repos_using_any_tool', repos_using_any_tool, f'{any_tool_pct:.1f}%'])
        writer.writerow(['repos_using_no_tools', total_repos -
                        repos_using_any_tool, f'{100 - any_tool_pct:.1f}%'])
        writer.writerow([])

        for tool_name in all_tools:
            count = sum(
                1 for repo_url in repos_with_tools if tool_name in tool_summary.get(repo_url, {}))
            pct = (count / total_repos * 100) if total_repos else 0
            writer.writerow([f'{tool_name}_adoption', count, f'{pct:.1f}%'])

    print(f"✅ Adoption statistics written to {output_csv}")


def main():
    parser = argparse.ArgumentParser(
        description="Run the full 4-step adoption pipeline in parallel.")
    parser.add_argument(
        "input_csv", help="Input CSV file with a column of repository URLs.")
    parser.add_argument(
        "patterns_csv", help="Path to the CSV file containing tool patterns.")
    parser.add_argument(
        "output_dir", help="Directory for all outputs, including state files.")
    parser.add_argument(
        "output_csv", help="Path for the final aggregated CSV report.")
    parser.add_argument("--url-column", default="github_url",
                        help="Name of the column with repo URLs.")
    parser.add_argument("-w", "--max-workers", type=int,
                        default=os.cpu_count(), help="Number of parallel workers.")
    parser.add_argument("--status-interval", type=int, default=500,
                        help="How often to print rate limit status (in number of repos).")
    parser.add_argument('--detailed-reports-dir',
                        help='Optional: Directory to store detailed per-project, global, and per-tool reports for visualization.')
    parser.add_argument('--extracted-files-dir',
                        help='Optional: Directory to store the content of matched files.')
    parser.add_argument("--task-timeout", type=int, default=1200,
                        help="Timeout in seconds for a single repository task (default: 1200).")
    parser.add_argument("--clone-timeout", type=int, default=120,
                        help="Timeout in seconds for a single git clone operation (default: 600).")
    args = parser.parse_args()

    # --- Setup ---
    output_dir = Path(args.output_dir)
    results_dir = output_dir / "repo_results"
    results_dir.mkdir(parents=True, exist_ok=True)

    tool_patterns = load_and_compile_tool_patterns(args.patterns_csv)

    tool_output_dirs = None
    if args.extracted_files_dir:
        extracted_files_dir = Path(args.extracted_files_dir)
        extracted_files_dir.mkdir(parents=True, exist_ok=True)
        tool_output_dirs = {
            tool: extracted_files_dir / tool for tool in tool_patterns.keys()
        }
        for tool_dir in tool_output_dirs.values():
            tool_dir.mkdir(exist_ok=True)

    try:
        # Load tokens once in the main process
        tokens = get_github_tokens()
        if not tokens:
            print("Error: No GitHub tokens found. Exiting.", file=sys.stderr)
            sys.exit(1)
        print(f"Loaded {len(tokens)} GitHub tokens.")
        tokens_deque = deque(tokens)

        all_urls = aie_csv.read_csv_column_named(
            args.input_csv, args.url_column)
    except (ValueError, FileNotFoundError) as e:
        print(f"Error during setup: {e}", file=sys.stderr)
        sys.exit(1)

    # --- State Management: Determine which repos to process ---
    completed_repo_names = {f.stem for f in results_dir.glob("*.json")}
    pending_urls = [
        url for url in all_urls if get_repo_name_from_url(url) not in completed_repo_names
    ]

    print(f"Found {len(all_urls)} total repositories in input file.")
    print(
        f"Found {len(completed_repo_names)} already completed. Processing {len(pending_urls)} pending repositories.")

    if not pending_urls:
        print("No new repositories to process.")
    else:
        # --- Parallel Execution ---
        with tempfile.TemporaryDirectory(prefix="pipeline_clones_") as temp_clone_dir:
            tasks = []
            for url in pending_urls:
                # For each task, pass a copy of the *current* token order.
                task = {
                    "url": url,
                    "tool_patterns": tool_patterns,
                    "temp_clone_dir": temp_clone_dir,
                    "tokens": list(tokens_deque),
                    "clone_timeout": args.clone_timeout
                }
                if tool_output_dirs:
                    task["tool_output_dirs"] = tool_output_dirs
                tasks.append(task)
                # Rotate the deque for the next task to ensure workers start with different tokens.
                tokens_deque.rotate(-1)

            print(
                f"\nStarting parallel processing with {args.max_workers} workers...")
            results = parallel.run_parallel(process_repository_task, tasks, max_workers=args.max_workers,
                                            description="Processing Repositories", executor_type="process", timeout=args.task_timeout)

            # --- Save state and report status periodically ---
            master_rate_limits = {}
            for i, res in enumerate(results):
                # The worker now only returns fresh data, so we can do a simple update.
                worker_limits = res.pop("rate_limit_status", None)
                if worker_limits:
                    master_rate_limits.update(worker_limits)

                # Save the actual result to a file
                repo_name = get_repo_name_from_url(res["url"])
                if repo_name:
                    output_file = results_dir / f"{repo_name}.json"
                    with open(output_file, 'w', encoding='utf-8') as f:
                        json.dump(res, f, indent=2)

                # Print status periodically
                if (i + 1) % args.status_interval == 0 and master_rate_limits:
                    print(
                        f"\n--- Processed {i + 1} / {len(pending_urls)} repositories ---")
                    print_rate_limit_summary(master_rate_limits)

    # --- Final Aggregation & Optional Reports (No Stats Generation Here) ---
    all_tool_names = sorted(tool_patterns.keys())
    aggregate_results(results_dir, args.output_csv, all_tool_names)

    if args.detailed_reports_dir:
        write_detailed_reports(
            Path(args.detailed_reports_dir), results_dir, tool_patterns)

    print("\n✅ Pipeline finished.")


if __name__ == "__main__":
    main()
