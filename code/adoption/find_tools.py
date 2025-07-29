#!/usr/bin/env python3
"""
Git Repository Tool Configuration Analyzer (Chained Version)

This script analyzes repository file lists to detect which development tools
are used, based on configuration files.

It is designed to run as the second step in a chain, taking a manifest CSV
from the `generate-file-lists.py` script as input. It enriches this CSV
with tool usage information and can optionally generate detailed reports.
"""

import os
import sys
import csv
import re
import argparse
from pathlib import Path
from collections import defaultdict
from typing import Dict, List, Tuple

from aie.io import csv as aie_csv
from aie.utils import parallel


def load_patterns(patterns_csv: str) -> Dict[str, List[str]]:
    patterns = defaultdict(list)
    try:
        with open(patterns_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                tool_name = row['tool_name'].strip()
                pattern = row['file_pattern'].strip()
                if '.' in pattern and '\\.' not in pattern:
                    pattern = pattern.replace('.', '\\.')
                if not pattern.startswith('(^|/)') and not pattern.startswith('^'):
                    pattern = '(^|/)' + pattern
                patterns[tool_name].append(pattern)
    except FileNotFoundError:
        print(f"Error: Pattern file '{patterns_csv}' not found.")
        sys.exit(1)
    except KeyError as e:
        print(f"Error: Missing column {e} in patterns CSV file.")
        sys.exit(1)
    return dict(patterns)


def compile_tool_patterns(tool_patterns: Dict[str, List[str]]) -> Dict[str, Tuple[re.Pattern, List[str]]]:
    compiled = {}
    for tool_name, patterns in tool_patterns.items():
        parts = [f"(?P<P{i}>{p})" for i, p in enumerate(patterns)]
        combined_regex = re.compile("|".join(parts))
        compiled[tool_name] = (combined_regex, patterns)
    return compiled


def fast_search_patterns_in_file(file_path: str, compiled_regex: re.Pattern, patterns: List[str]) -> Tuple[Dict[str, int], List[str]]:
    pattern_counts = {pattern: 0 for pattern in patterns}
    matched_files = []
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                match = compiled_regex.search(line)
                if match:
                    matched_files.append(line)
                    for i, pattern in enumerate(patterns):
                        if match.group(f'P{i}'):
                            pattern_counts[pattern] += 1
                            break
    except Exception as e:
        print(f"Warning: Could not read file {file_path}: {e}")
    return pattern_counts, matched_files


def analyze_repo_task(task: dict):
    """
    Worker function to analyze a single repository's file list.
    """
    file_path = task["file_path"]
    compiled_tool_patterns = task["compiled_tool_patterns"]
    matched_files_dir = task["matched_files_dir"]

    repo_tool_summary = {}
    repo_detailed_results = {}
    all_matched_files = set()

    for tool_name, (compiled_regex, patterns) in compiled_tool_patterns.items():
        pattern_counts, matched_files = fast_search_patterns_in_file(
            file_path, compiled_regex, patterns)
        total_matches = sum(pattern_counts.values())
        if total_matches > 0:
            repo_tool_summary[tool_name] = total_matches
            repo_detailed_results[tool_name] = pattern_counts
            all_matched_files.update(matched_files)

    # Write the matched files to a dedicated file for the next step
    matched_file_path = None
    if all_matched_files:
        repo_name = Path(file_path).stem
        matched_file_path = matched_files_dir / f"{repo_name}_matched_files.txt"
        with open(matched_file_path, 'w', encoding='utf-8') as f:
            for file in sorted(list(all_matched_files)):
                f.write(f"{file}\n")

    return {
        "url": task["url"],
        "status": "Success",
        "summary": repo_tool_summary,
        "details": repo_detailed_results,
        "matched_file_path": str(matched_file_path) if matched_file_path else ""
    }


def write_main_summary(output_dir: str, tool_summary: Dict[str, Dict[str, int]], all_tools: List[str]):
    output_file = Path(output_dir) / 'tool_usage_summary.csv'
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        header = ['repo_name'] + all_tools
        writer.writerow(header)
        for repo_name in sorted(tool_summary.keys()):
            row = [repo_name] + \
                [tool_summary[repo_name].get(tool, 0) for tool in all_tools]
            writer.writerow(row)
    print(f"Main summary written to: {output_file}")


def write_tool_details(output_dir: str, tool_name: str, detailed_results: Dict[str, Dict[str, Dict[str, int]]], patterns: List[str]):
    output_file = Path(output_dir) / 'tools' / f'{tool_name}_details.csv'
    tool_repos = {repo: details for repo,
                  details in detailed_results.items() if tool_name in details}
    if not tool_repos:
        return
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        header = ['repo_name'] + patterns
        writer.writerow(header)
        for repo_name in sorted(tool_repos.keys()):
            row = [repo_name] + [tool_repos[repo_name]
                                 [tool_name].get(pattern, 0) for pattern in patterns]
            writer.writerow(row)


def write_adoption_statistics(output_dir: str, tool_summary: Dict[str, Dict[str, int]], all_tools: List[str], total_repos: int, repos_with_tools: set):
    output_file = Path(output_dir) / 'adoption_statistics.csv'
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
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
            # Count how many of the repos that had *any* tool, had *this specific* tool.
            count = sum(1 for repo_name in repos_with_tools if tool_name in tool_summary.get(
                repo_name, {}))
            pct = (count / total_repos * 100) if total_repos else 0
            writer.writerow([f'{tool_name}_adoption', count, f'{pct:.1f}%'])


def main():
    parser = argparse.ArgumentParser(
        description='Analyze repository file lists for tool usage, enriching an input manifest CSV.')
    parser.add_argument(
        'input_csv', help='Input manifest CSV from generate-file-lists.py')
    parser.add_argument(
        'patterns_csv', help='CSV with tool_name and file_pattern')
    parser.add_argument(
        'output_csv', help='Path for the output CSV with added tool columns')
    parser.add_argument('--detailed-reports-dir',
                        help='Optional: Directory to store the original detailed summary and statistics files.')
    parser.add_argument('--matched-files-dir', required=True,
                        help='Directory to store lists of matched files for the next pipeline step.')
    parser.add_argument('--workers', type=int, default=os.cpu_count(),
                        help='Number of parallel worker processes')
    parser.add_argument('--force-processes', action='store_true',
                        help='Force the use of ProcessPoolExecutor instead of the default ThreadPoolExecutor.')
    args = parser.parse_args()

    # --- Create output directories ---
    matched_files_dir = Path(args.matched_files_dir)
    matched_files_dir.mkdir(parents=True, exist_ok=True)

    # --- Load Inputs ---
    print("Loading and compiling tool patterns...")
    tool_patterns = load_patterns(args.patterns_csv)
    if not tool_patterns:
        sys.exit(1)
    compiled_tool_patterns = compile_tool_patterns(tool_patterns)

    try:
        input_data = aie_csv.read_csv(args.input_csv)
    except FileNotFoundError:
        print(f"Error: Input CSV '{args.input_csv}' not found.")
        sys.exit(1)

    # --- Prepare Tasks ---
    tasks = []
    urls_to_process = set()
    for row in input_data:
        if row.get('status', '').startswith('Success') and row.get('file_path') and row.get('url'):
            if os.path.exists(row['file_path']):
                tasks.append({
                    "url": row['url'],
                    "file_path": row['file_path'],
                    "compiled_tool_patterns": compiled_tool_patterns,
                    "matched_files_dir": matched_files_dir
                })
                urls_to_process.add(row['url'])
            else:
                print(
                    f"Warning: File list for {row['url']} not found at {row['file_path']}, skipping.")

    if not tasks:
        print("No valid file lists to process from the input CSV.")
        # Write the original data back out if no tasks, ensuring the file is created
        aie_csv.write_csv(args.output_csv, input_data)
        sys.exit(0)

    # --- Execute in Parallel ---
    # This task is CPU-bound (regex matching), so ProcessPoolExecutor is a better choice.
    executor = 'process'  # if args.force_processes else 'thread'
    print(
        f"Analyzing {len(tasks)} repositories using {args.workers} workers...")
    results = parallel.run_parallel(
        analyze_repo_task,
        tasks,
        max_workers=args.workers,
        executor_type=executor,
        description="Finding tools"
    )

    # --- Aggregate and Enrich Results ---
    print("Aggregating results and enriching input CSV...")
    results_map = {res['url']: res for res in results}

    output_data = []
    all_tools = sorted(tool_patterns.keys())

    for row in input_data:
        repo_url = row['url']
        # Only enrich rows that were actually processed
        if repo_url in urls_to_process:
            result_data = results_map.get(repo_url, {})
            tool_summary = result_data.get('summary', {})

            row['uses_any_tool'] = bool(tool_summary)
            row['tool_matches'] = sum(tool_summary.values())
            for tool in all_tools:
                row[f'uses_{tool}'] = tool_summary.get(tool, 0)
            row['matched_file_path'] = result_data.get('matched_file_path', '')
        output_data.append(row)

    # --- Write Enriched CSV ---
    if output_data:
        # Dynamically add new headers while preserving the original order
        # and ensuring the new matched_file_path is included.
        final_headers = list(input_data[0].keys()) if input_data else []
        if 'uses_any_tool' not in final_headers:
            final_headers.extend(['uses_any_tool', 'tool_matches'])
            final_headers.extend([f'uses_{tool}' for tool in all_tools])
        if 'matched_file_path' not in final_headers:
            final_headers.append('matched_file_path')

        aie_csv.write_csv(args.output_csv, output_data, headers=final_headers)
        print(f"Enriched manifest written to: {args.output_csv}")
    else:
        # if for some reason there is no output data, write the original data back
        aie_csv.write_csv(args.output_csv, input_data)
        print(f"No new data generated. Original data written to {args.output_csv}")

    # --- Write Optional Detailed Reports ---
    if args.detailed_reports_dir:
        print("\nGenerating detailed reports...")
        report_dir = Path(args.detailed_reports_dir)
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / 'tools').mkdir(exist_ok=True)

        # Re-create the data structures needed for the old reporting functions
        tool_summary_reports = {}
        detailed_results_reports = {}
        repos_with_tools_found = set()

        for res in results:
            if res.get("status") == "Success":
                # Derive a file-system safe name from the URL for the report
                repo_name = res["url"].split('/')[-1].replace('.git', '')
                tool_summary_reports[repo_name] = res["summary"]
                detailed_results_reports[repo_name] = res["details"]
                if res["summary"]:
                    repos_with_tools_found.add(repo_name)

        # The total number of repos for statistics is the number of repos we actually processed
        total_processed_repos = len(urls_to_process)

        if tool_summary_reports:
            write_main_summary(
                str(report_dir), tool_summary_reports, all_tools)
            for tool_name, patterns in tool_patterns.items():
                write_tool_details(str(report_dir), tool_name,
                                   detailed_results_reports, patterns)

            # Pass the correct total and the set of adopters to the stats function
            write_adoption_statistics(
                str(report_dir),
                tool_summary_reports,
                all_tools,
                total_processed_repos,
                repos_with_tools_found
            )
        else:
            print("No tools detected, skipping detailed reports.")

    print("\nAnalysis complete!")


if __name__ == '__main__':
    main()
