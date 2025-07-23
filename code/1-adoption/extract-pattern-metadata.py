#!/usr/bin/env python3
"""
Extracts file-level adoption metadata from partial Git clones.

This script processes a directory of repositories cloned with --no-checkout.
For each repository, it identifies files matching given regex patterns and
extracts metadata for each file, such as its creation date and number of
modifications.

The process is parallelized for efficiency, and the script generates three
types of output:
1. A detailed CSV for each project.
2. A global summary CSV aggregating all projects.
3. A per-tool adoption CSV showing when each tool was first used.
"""

import argparse
import csv
import re
import sys
import os
from pathlib import Path
from datetime import datetime

from aie.git.repository import GitRepository
from aie.utils import parallel

def parse_args():
    parser = argparse.ArgumentParser(
        description="Check out matching files and collect Git metrics in parallel."
    )
    parser.add_argument('-r', '--repos-dir', required=True, help='Directory containing cloned repos with --no-checkout')
    parser.add_argument('-l', '--filelists-dir', required=True, help='Directory containing *_files.txt lists')
    parser.add_argument('-p', '--patterns', required=True, help='CSV with tool_name and file_pattern columns')
    parser.add_argument('-o', '--output-dir', required=True, help='Directory for all output CSVs')
    parser.add_argument("-w", "--max-workers", type=int, default=os.cpu_count(), help="Number of parallel workers (default: number of CPU cores)")
    return parser.parse_args()

def load_patterns(pattern_file):
    tool_patterns = {}
    with open(pattern_file, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            tool = row['tool_name']
            pattern = row['file_pattern']
            tool_patterns.setdefault(tool, []).append(re.compile(pattern))
    return tool_patterns

def count_lines(file_path):
    try:
        with open(file_path, encoding='utf-8', errors='ignore') as f:
            return sum(1 for _ in f)
    except Exception:
        return 0

def timestamp_to_str(ts):
    if ts is None:
        return ""
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")

def process_repository_task(task: dict):
    """
    Worker function to process a single repository and return its metadata.
    """
    repo_path_str = task["repo_path"]
    filelist_path_str = task["filelist_path"]
    patterns = task["patterns"]
    
    repo_path = Path(repo_path_str)
    filelist_path = Path(filelist_path_str)
    repo_name = repo_path.name
    
    try:
        repo = GitRepository(repo_path_str)
        repo.populate_index()

        with filelist_path.open(encoding='utf-8') as f:
            all_files = [line.strip() for line in f if line.strip()]

        file_metrics = []
        for rel_path in all_files:
            matched_tools = []
            for tool, regex_list in patterns.items():
                if any(regex.search(rel_path) for regex in regex_list):
                    matched_tools.append(tool)
            
            if not matched_tools:
                continue

            repo.checkout_file(rel_path)
            abs_path = repo_path / rel_path
            if not abs_path.exists():
                continue

            added_ts = repo.get_file_add_timestamp(rel_path)
            n_mods = repo.get_file_modification_count(rel_path)
            n_lines = count_lines(abs_path)

            for tool in matched_tools:
                file_metrics.append({
                    "tool_name": tool,
                    "file_path": rel_path,
                    "added_timestamp": added_ts,
                    "lines": n_lines,
                    "modifications": n_mods
                })
        
        return {"repo_name": repo_name, "status": "Success", "metrics": file_metrics}

    except Exception as e:
        return {"repo_name": repo_name, "status": "Failed", "message": str(e)}


def main():
    args = parse_args()
    repos_dir = Path(args.repos_dir)
    filelists_dir = Path(args.filelists_dir)
    patterns_file = Path(args.patterns)
    output_dir = Path(args.output_dir)

    projects_dir = output_dir / "projects"
    tools_dir = output_dir / "tools"
    projects_dir.mkdir(parents=True, exist_ok=True)
    tools_dir.mkdir(parents=True, exist_ok=True)

    tool_patterns = load_patterns(patterns_file)

    # --- Prepare Tasks ---
    tasks = []
    for repo_dir in sorted(repos_dir.iterdir()):
        if not repo_dir.is_dir() or not (repo_dir / '.git').exists():
            continue
        
        repo_name = repo_dir.name
        filelist_path = filelists_dir / f"{repo_name}_files.txt"
        if not filelist_path.exists():
            print(f"Warning: No file list found for {repo_name}, skipping.", file=sys.stderr)
            continue
        
        tasks.append({
            "repo_path": str(repo_dir),
            "filelist_path": str(filelist_path),
            "patterns": tool_patterns
        })

    # --- Execute in Parallel ---
    print(f"Found {len(tasks)} repositories. Starting metadata extraction with {args.max_workers} workers...")
    results = parallel.run_parallel(process_repository_task, tasks, max_workers=args.max_workers)

    # --- Aggregate and Write Results ---
    print("Aggregation phase: writing output CSVs...")
    global_summary_rows = []
    tool_adoption_map = {tool: {} for tool in tool_patterns.keys()}

    for result in results:
        if result.get("status") != "Success":
            print(f"Skipping failed repo {result.get('repo_name')}: {result.get('message')}", file=sys.stderr)
            continue

        repo_name = result["repo_name"]
        metrics = result["metrics"]
        
        if not metrics:
            continue

        # Write per-repo CSV
        per_repo_csv_path = projects_dir / f"{repo_name}_metrics.csv"
        with open(per_repo_csv_path, 'w', newline='', encoding='utf-8') as outcsv:
            writer = csv.writer(outcsv)
            writer.writerow(['tool_name', 'file_path', 'added_timestamp', 'lines', 'modifications'])
            
            for m in metrics:
                writer.writerow([
                    m['tool_name'], m['file_path'], timestamp_to_str(m['added_timestamp']),
                    m['lines'], m['modifications']
                ])

        # Calculate aggregates for global and tool summaries
        repo_total_lines = sum(m['lines'] for m in metrics)
        repo_total_mods = sum(m['modifications'] for m in metrics)
        
        valid_timestamps = [m['added_timestamp'] for m in metrics if m['added_timestamp'] is not None]
        repo_earliest_added = min(valid_timestamps) if valid_timestamps else None

        global_summary_rows.append([
            repo_name, timestamp_to_str(repo_earliest_added), len(metrics),
            repo_total_lines, repo_total_mods
        ])

        for tool in tool_patterns.keys():
            tool_timestamps = [m['added_timestamp'] for m in metrics if m['tool_name'] == tool and m['added_timestamp'] is not None]
            if tool_timestamps:
                tool_adoption_map[tool][repo_name] = min(tool_timestamps)

    # Write global summary CSV
    global_csv_path = output_dir / "global_summary.csv"
    with open(global_csv_path, 'w', newline='', encoding='utf-8') as globalcsv:
        writer = csv.writer(globalcsv)
        writer.writerow(['repo', 'first_file_added_timestamp', 'total_files', 'total_lines', 'total_modifications'])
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

    print(f"All CSVs written to {output_dir}")

if __name__ == '__main__':
    main()