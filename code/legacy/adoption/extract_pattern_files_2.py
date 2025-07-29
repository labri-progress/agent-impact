#!/usr/bin/env python3
"""
Extracts files from partial Git clones based on regex patterns.

This script processes a list of repositories from an input CSV. For each
repository, it reads a corresponding file list, checks file paths against a
set of regex patterns, and for each match, checks out the individual file
and copies it to a structured output directory.

The process is parallelized for efficiency.
"""

import argparse
import csv
import os
import re
import sys
from pathlib import Path
from shutil import copy2
from urllib.parse import urlparse

from aie.git.repository import GitRepository
from aie.utils import parallel
from aie.io import csv as aie_csv

def get_repo_name_from_url(url: str) -> str:
    """Extracts a unique, file-system-friendly name from a GitHub URL."""
    try:
        path_parts = urlparse(url).path.strip('/').split('/')
        if len(path_parts) >= 2:
            user_name = path_parts[0]
            repo_name = path_parts[1].replace('.git', '')
            return f'{user_name}-{repo_name}'
        return None
    except Exception:
        return None

def parse_patterns(patterns_csv_path):
    """Read the CSV and return a dict: tool_name -> list of compiled regexes"""
    patterns = {}
    try:
        with open(patterns_csv_path, newline='', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                tool = row['tool_name']
                pat = row['file_pattern']
                try:
                    regex = re.compile(pat)
                    patterns.setdefault(tool, []).append(regex)
                except re.error as e:
                    print(f"Error compiling regex for tool {tool}: {pat}: {e}", file=sys.stderr)
    except FileNotFoundError:
        print(f"Error: Patterns CSV file not found at {patterns_csv_path}", file=sys.stderr)
        sys.exit(1)
    return patterns


def encode_path(path: str) -> str:
    """
    Make a file-system-safe encoding of a relative path.
    Example: "src/foo/bar.txt" -> "src_foo_bar.txt"
    """
    return re.sub(r'[^A-Za-z0-9._-]', '_', path)


def process_repository_task(task: dict):
    """
    Worker function to process a single repository.
    This function is executed in parallel by the main script.
    """
    url = task["url"]
    repo_path_str = task["repo_path"]
    filelist_path_str = task["filelist_path"]
    patterns = task["patterns"]
    tool_output_dirs = task["tool_output_dirs"]
    
    repo_path = Path(repo_path_str)
    repo_name = get_repo_name_from_url(url)
    if not repo_name:
        return {"url": url, "status": "Failed", "message": "Could not derive repo name from URL"}

    files_extracted = 0
    
    try:
        repo = GitRepository(str(repo_path))
        # Populate the index so we can check out individual files
        repo.populate_index()

        with Path(filelist_path_str).open(encoding='utf-8') as f:
            for line in f:
                relative_file = line.strip()
                if not relative_file:
                    continue

                matched_tools = []
                for tool, regex_list in patterns.items():
                    if any(regex.search(relative_file) for regex in regex_list):
                        matched_tools.append(tool)

                if not matched_tools:
                    continue

                # Materialize the file from the partial clone
                repo.checkout_file(relative_file)

                abs_src_file = repo_path / relative_file
                if not abs_src_file.is_file():
                    print(f"Warning: Could not find checked-out file {relative_file} in {repo_name}", file=sys.stderr)
                    continue

                # Copy the materialized file to the output directories
                for tool in matched_tools:
                    encoded_name = f"{repo_name}__{encode_path(relative_file)}"
                    dest_file = tool_output_dirs[tool] / encoded_name
                    copy2(abs_src_file, dest_file)
                
                files_extracted += 1
        
        return {"url": url, "status": "Success", "files_extracted": files_extracted, "message": ""}

    except ValueError as e:
        return {"url": url, "status": "Failed", "message": f"Not a valid Git repo: {e}"}
    except Exception as e:
        return {"url": url, "status": "Failed", "message": str(e)}


def main():
    parser = argparse.ArgumentParser(
        description="Extract matching files from partial Git clones based on an input CSV.")
    parser.add_argument("input_csv", help="Input CSV from a previous step (e.g., partial-clone-repos.py).")
    parser.add_argument("patterns_csv", help="CSV with columns: tool_name, file_pattern.")
    parser.add_argument("output_dir", help="Output base directory for extracted files.")
    parser.add_argument("output_csv", help="Path for the output CSV with added extraction status columns.")
    
    parser.add_argument("-w", "--max-workers", type=int, default=os.cpu_count(), help="Number of parallel workers (default: number of CPU cores).")
    
    # Optional column name overrides
    parser.add_argument('--url-column', default='url', help="Name of the column with repo URLs.")
    parser.add_argument('--clone-path-column', default='clone_path', help="Name of the column with the path to the cloned repo.")
    parser.add_argument('--file-list-path-column', default='file_path', help="Name of the column with the path to the repo's file list.")
    parser.add_argument('--clone-status-column', default='clone_status', help="Name of the column with the clone status.")

    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    patterns_csv = Path(args.patterns_csv)

    patterns = parse_patterns(patterns_csv)
    if not patterns:
        print("No valid patterns found in CSV. Exiting.", file=sys.stderr)
        sys.exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)

    # Create per-tool output directories ahead of time
    tool_output_dirs = {
        tool: output_dir / tool for tool in patterns.keys()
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
        filelist_path = row.get(args.file_list_path_column)
        url = row.get(args.url_column)

        if clone_status == 'Success' and repo_path and filelist_path and url:
            if Path(repo_path).exists() and Path(filelist_path).exists():
                tasks.append({
                    "url": url,
                    "repo_path": repo_path,
                    "filelist_path": filelist_path,
                    "patterns": patterns,
                    "tool_output_dirs": tool_output_dirs
                })
            else:
                print(f"Warning: For repo {url}, paths not found, skipping. Repo path: '{repo_path}', File list: '{filelist_path}'", file=sys.stderr)

    if not tasks:
        print("No valid repositories found to process from the input CSV.")
        aie_csv.write_csv(args.output_csv, input_data)
        return

    # --- Execute in Parallel ---
    print(f"Found {len(tasks)} repositories. Starting extraction with {args.max_workers} workers...")
    results = parallel.run_parallel(process_repository_task, tasks, max_workers=args.max_workers)

    # --- Aggregate and Enrich Results ---
    print("Aggregating results and enriching input CSV...")
    results_map = {res['url']: res for res in results}
    
    output_data = []
    final_headers = list(input_data[0].keys()) if input_data else []
    new_headers = ['extraction_status', 'extraction_message', 'files_extracted']
    for header in new_headers:
        if header not in final_headers:
            final_headers.append(header)

    for row in input_data:
        url = row.get(args.url_column)
        result = results_map.get(url)

        if not result:
            row['extraction_status'] = 'Skipped'
            row['extraction_message'] = 'Repository not processed in this step'
        else:
            row['extraction_status'] = result.get('status')
            row['extraction_message'] = result.get('message')
            row['files_extracted'] = result.get('files_extracted', 0)
        
        output_data.append(row)

    # --- Write Enriched CSV ---
    aie_csv.write_csv(args.output_csv, output_data, headers=final_headers)
    print(f"Enriched data written to {args.output_csv}")

    # --- Summary ---
    success_count = sum(1 for r in results if r['status'] == "Success")
    failed_count = len(results) - success_count
    total_files = sum(r.get('files_extracted', 0) for r in results)

    print(f"\n{'='*50}")
    print(f"📊 EXTRACTION SUMMARY")
    print(f"{'='*50}")
    print(f"✅ Successfully processed: {success_count}/{len(tasks)} repositories")
    print(f"❌ Failed to process:      {failed_count}/{len(tasks)} repositories")
    print(f"📄 Total files extracted:  {total_files}")
    print(f"🗂️  Extracted files are located in: {output_dir.resolve()}")


if __name__ == "__main__":
    main()