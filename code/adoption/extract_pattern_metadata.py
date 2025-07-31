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
from urllib.parse import urlparse
from typing import Dict


from aie.git.repository import GitRepository
from aie.utils import parallel
from aie.io import csv as aie_csv
from aie.api.github import get_repo_name_from_url


def encode_path(path: str) -> str:
    """
    Make a file-system-safe encoding of a relative path.
    Example: "src/foo/bar.txt" -> "src_foo_bar.txt"
    """
    return re.sub(r'[^A-Za-z0-9._-]', '_', path)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Extract Git metadata and content for files matching patterns from a list of repositories."
    )
    parser.add_argument('input_csv', help='Input CSV from partial-clone-repos.py, with clone_path and matched_file_path columns.')
    parser.add_argument('patterns_csv', help='CSV with columns: tool_name, file_pattern.')
    parser.add_argument('output_csv', help='Path for the output CSV with added metadata and extraction columns.')
    
    parser.add_argument('--detailed-reports-dir', help='Optional: Directory to store detailed per-project, global, and per-tool reports.')
    parser.add_argument('--extracted-files-dir', help='Optional: Directory to store the content of matched files.')
    
    parser.add_argument("-w", "--max-workers", type=int, default=os.cpu_count(), help="Number of parallel workers (default: number of CPU cores).")
    
    # Optional column name overrides
    parser.add_argument('--url-column', default='url', help="Name of the column with repo URLs.")
    parser.add_argument('--clone-path-column', default='clone_path', help="Name of the column with the path to the cloned repo.")
    parser.add_argument('--matched-file-path-column', default='matched_file_path', help="Name of the column with the path to the repo's matched file list.")
    parser.add_argument('--clone-status-column', default='clone_status', help="Name of the column with the clone status.")
    parser.add_argument('--no-summaries', action='store_true', help="Only generate per-project metric files, skip global summaries.")

    return parser.parse_args()


def load_patterns(pattern_file):
    tool_patterns = {}
    try:
        with open(pattern_file, newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                tool = row['tool_name']
                pattern = row['file_pattern']
                tool_patterns.setdefault(tool, []).append(re.compile(pattern))
    except FileNotFoundError:
        print(f"Error: Patterns CSV file not found at {pattern_file}", file=sys.stderr)
        sys.exit(1)
    return tool_patterns

def timestamp_to_str(ts):
    if ts is None:
        return ""
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")

def process_repository_task(task: dict):
    """
    Worker function to process a single repository and return its metadata.
    """
    url = task["url"]
    repo_path_str = task["repo_path"]
    matched_files_path_str = task["matched_files_path"]
    patterns = task["patterns"]
    tool_output_dirs = task.get("tool_output_dirs") # May not be present

    if not matched_files_path_str or not Path(matched_files_path_str).exists():
        return {"url": url, "status": "Success", "metrics": [], "files_extracted": 0}

    try:
        repo = GitRepository(repo_path_str)
        repo.populate_index()
        
        repo_name = get_repo_name_from_url(url)
        if not repo_name:
            return {"url": url, "status": "Failed", "message": "Could not derive repo name from URL"}

        with open(matched_files_path_str, 'r', encoding='utf-8') as f:
            matched_files = [line.strip() for line in f if line.strip()]

        if not matched_files:
            return {"url": url, "status": "Success", "metrics": [], "files_extracted": 0}

        all_file_history_metrics = repo.get_file_history_metrics(file_paths=matched_files)

        file_metrics = []
        files_extracted_count = 0
        for rel_path in matched_files:
            matched_tools = []
            for tool, regex_list in patterns.items():
                if any(regex.search(rel_path) for regex in regex_list):
                    matched_tools.append(tool)
            
            if not matched_tools:
                continue

            file_content = repo.get_file_content_from_blob(rel_path)
            if file_content is None:
                print(f"Warning: Could not get content for file from blob: {rel_path} in {url}", file=sys.stderr)
                continue
            
            n_lines = len(file_content.splitlines())

            # If requested, write the extracted file content
            if tool_output_dirs:
                for tool in matched_tools:
                    encoded_name = f"{repo_name}__{encode_path(rel_path)}"
                    dest_file = tool_output_dirs[tool] / encoded_name
                    with open(dest_file, 'w', encoding='utf-8') as f_out:
                        f_out.write(file_content)
                files_extracted_count += 1

            file_history = all_file_history_metrics.get(rel_path)
            if file_history is None:
                print(f"Warning: No history metrics found for file: {rel_path} in {url}", file=sys.stderr)
                added_ts, n_mods = None, 0
            else:
                added_ts = file_history.get('added_timestamp')
                n_mods = file_history.get('modifications', 0)

            for tool in matched_tools:
                file_metrics.append({
                    "tool_name": tool, "file_path": rel_path,
                    "added_timestamp": added_ts, "lines": n_lines,
                    "modifications": n_mods
                })
        
        return {"url": url, "status": "Success", "metrics": file_metrics, "files_extracted": files_extracted_count}

    except Exception as e:
        return {"url": url, "status": "Failed", "message": str(e)}


def write_detailed_reports(output_dir: Path, results: list, tool_patterns: dict, skip_summaries: bool = False):
    """
    Writes the detailed, original-style reports to the specified directory.
    """
    print("Writing detailed reports...")
    projects_dir = output_dir / "projects"
    projects_dir.mkdir(parents=True, exist_ok=True)

    # This part always runs, as it generates the per-project files needed for aggregation.
    for result in results:
        if result.get("status") != "Success" or not result.get("metrics"):
            continue

        url = result["url"]
        repo_name = get_repo_name_from_url(url)
        if not repo_name:
            print(f"Warning: Could not derive repo name from URL '{url}' for detailed report, skipping.", file=sys.stderr)
            continue
        
        metrics = result["metrics"]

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

    if skip_summaries:
        print("Skipping global summary generation as requested.")
        return

    # --- The following summary generation is skipped if --no-summaries is used ---
    print("Generating global summaries...")
    tools_dir = output_dir / "tools"
    tools_dir.mkdir(parents=True, exist_ok=True)

    global_summary_rows = []
    tool_adoption_map = {tool: {} for tool in tool_patterns.keys()}

    for result in results:
        if result.get("status") != "Success" or not result.get("metrics"):
            continue
        
        url = result["url"]
        repo_name = get_repo_name_from_url(url)
        if not repo_name:
            continue # Already warned above

        metrics = result["metrics"]
        # Aggregates for global and tool summaries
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

    print(f"Detailed reports written to {output_dir}")


def main():
    args = parse_args()
    
    tool_patterns = load_patterns(args.patterns_csv)

    # --- Setup output directories for extracted files if requested ---
    tool_output_dirs = None
    if args.extracted_files_dir:
        extracted_files_dir = Path(args.extracted_files_dir)
        extracted_files_dir.mkdir(parents=True, exist_ok=True)
        tool_output_dirs = {
            tool: extracted_files_dir / tool for tool in tool_patterns.keys()
        }
        for tool_dir in tool_output_dirs.values():
            tool_dir.mkdir(exist_ok=True)

    # --- Read Input and Prepare Tasks ---
    try:
        input_data = aie_csv.read_csv(args.input_csv)
    except FileNotFoundError:
        print(f"Error: Input CSV '{args.input_csv}' not found.", file=sys.stderr)
        sys.exit(1)

    tasks = []
    for row in input_data:
        clone_status = row.get(args.clone_status_column)
        repo_path = row.get(args.clone_path_column)
        matched_files_path = row.get(args.matched_file_path_column)
        url = row.get(args.url_column)

        if clone_status == 'Success' and repo_path and url:
            if Path(repo_path).exists():
                task = {
                    "url": url,
                    "repo_path": repo_path,
                    "matched_files_path": matched_files_path,
                    "patterns": tool_patterns
                }
                if tool_output_dirs:
                    task["tool_output_dirs"] = tool_output_dirs
                tasks.append(task)
            else:
                print(f"Warning: For repo {url}, clone path not found, skipping. Path: '{repo_path}'", file=sys.stderr)
        
    if not tasks:
        print("No valid repositories found to process from the input CSV.")
        aie_csv.write_csv(args.output_csv, input_data)
        sys.exit(0)

    # --- Execute in Parallel ---
    print(f"Found {len(tasks)} repositories. Starting metadata extraction with {args.max_workers} workers...")
    results = parallel.run_parallel(process_repository_task, tasks, max_workers=args.max_workers)

    # --- Aggregate and Enrich Results ---
    print("Aggregating results and enriching input CSV...")
    results_map = {res['url']: res for res in results}
    
    output_data = []
    all_tools = sorted(tool_patterns.keys())

    # Define new headers to add
    new_headers_to_add = [
        'metadata_status', 'metadata_message', 'earliest_adoption_ts',
        'matched_files_count', 'matched_files_lines', 'matched_files_mods',
        'files_extracted'
    ]
    for tool in all_tools:
        new_headers_to_add.append(f'adoption_ts_{tool}')

    # Get original headers and add new ones if they don't exist
    final_headers = list(input_data[0].keys()) if input_data else []
    for header in new_headers_to_add:
        if header not in final_headers:
            final_headers.append(header)

    for row in input_data:
        url = row.get(args.url_column)
        result = results_map.get(url)

        if not result:
            row['metadata_status'] = 'Skipped'
            row['metadata_message'] = 'Repository not processed in this step'
            output_data.append(row)
            continue
        
        if result.get("status") != "Success":
            row['metadata_status'] = 'Failed'
            row['metadata_message'] = result.get('message', 'An unknown error occurred.')
            output_data.append(row)
            continue

        metrics = result.get("metrics", [])
        if not metrics:
            row['metadata_status'] = 'Success'
            row['metadata_message'] = 'No matching files found'
            row['matched_files_count'] = 0
            row['files_extracted'] = 0
            output_data.append(row)
            continue

        # Calculate aggregates for this repo
        row['metadata_status'] = 'Success'
        row['metadata_message'] = ''
        row['matched_files_count'] = len(metrics)
        row['matched_files_lines'] = sum(m['lines'] for m in metrics)
        row['matched_files_mods'] = sum(m['modifications'] for m in metrics)
        row['files_extracted'] = result.get('files_extracted', 0)

        valid_timestamps = [m['added_timestamp'] for m in metrics if m['added_timestamp'] is not None]
        earliest_ts = min(valid_timestamps) if valid_timestamps else None
        row['earliest_adoption_ts'] = timestamp_to_str(earliest_ts)

        for tool in all_tools:
            tool_timestamps = [m['added_timestamp'] for m in metrics if m['tool_name'] == tool and m['added_timestamp'] is not None]
            earliest_tool_ts = min(tool_timestamps) if tool_timestamps else None
            row[f'adoption_ts_{tool}'] = timestamp_to_str(earliest_tool_ts)
        
        output_data.append(row)

    # --- Write Enriched CSV ---
    aie_csv.write_csv(args.output_csv, output_data, headers=final_headers)
    print(f"Enriched data written to {args.output_csv}")

    # --- Write Optional Detailed Reports ---
    if args.detailed_reports_dir:
        write_detailed_reports(
            Path(args.detailed_reports_dir), 
            results, 
            tool_patterns, 
            skip_summaries=args.no_summaries
        )

    print("\nMetadata extraction complete!")


if __name__ == '__main__':
    main()
