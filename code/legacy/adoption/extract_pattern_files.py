#!/usr/bin/env python3
"""
Extracts files from partial Git clones based on regex patterns.

This script processes a directory of repositories that were cloned with
--no-checkout. For each repository, it reads a corresponding file list,
checks file paths against a set of regex patterns, and for each match,
checks out the individual file and copies it to a structured output directory.

The process is parallelized for efficiency.
"""

import argparse
import csv
import os
import re
import sys
from pathlib import Path
from shutil import copy2

from aie.git.repository import GitRepository
from aie.utils import parallel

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
    repo_path = Path(task["repo_path"])
    filelist_path = Path(task["filelist_path"])
    patterns = task["patterns"]
    tool_output_dirs = task["tool_output_dirs"]
    
    repo_name = repo_path.name
    files_extracted = 0
    
    try:
        repo = GitRepository(str(repo_path))
        # Populate the index so we can check out individual files
        repo.populate_index()

        with filelist_path.open(encoding='utf-8') as f:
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
        
        return {"url": repo_name, "status": "Success", "files_extracted": files_extracted}

    except ValueError as e:
        return {"url": repo_name, "status": "Failed", "message": f"Not a valid Git repo: {e}"}
    except Exception as e:
        return {"url": repo_name, "status": "Failed", "message": str(e)}


def main():
    parser = argparse.ArgumentParser(
        description="Extract matching files from partial Git clones in parallel.")
    parser.add_argument("-r", "--repos-dir", required=True, help="Directory with --no-checkout git clones")
    parser.add_argument("-l", "--filelists-dir", required=True, help="Directory with *_files.txt lists")
    parser.add_argument("-p", "--patterns-csv", required=True, help="CSV with columns: tool_name,file_pattern")
    parser.add_argument("-o", "--output-dir", required=True, help="Output base directory for extracted files")
    parser.add_argument("-w", "--max-workers", type=int, default=os.cpu_count(), help="Number of parallel workers (default: number of CPU cores)")

    args = parser.parse_args()

    repos_dir = Path(args.repos_dir)
    filelists_dir = Path(args.filelists_dir)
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

    # --- Prepare Tasks for Parallel Execution ---
    tasks = []
    for repo_dir in repos_dir.iterdir():
        if not repo_dir.is_dir():
            continue
        
        repo_name = repo_dir.name
        filelist_path = filelists_dir / f"{repo_name}_files.txt"
        if not filelist_path.exists():
            print(f"Warning: No file list found for {repo_name}, skipping.", file=sys.stderr)
            continue
        
        tasks.append({
            "repo_path": str(repo_dir),
            "filelist_path": str(filelist_path),
            "patterns": patterns,
            "tool_output_dirs": tool_output_dirs
        })

    if not tasks:
        print("No repositories found to process. Exiting.")
        return

    # --- Execute in Parallel ---
    print(f"Found {len(tasks)} repositories. Starting extraction with {args.max_workers} workers...")
    results = parallel.run_parallel(process_repository_task, tasks, max_workers=args.max_workers)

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


if __name__ == "__main__":
    main()
