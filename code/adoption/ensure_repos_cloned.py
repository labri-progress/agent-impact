#!/usr/bin/env python3
"""
Ensure Repositories are Cloned

This script takes a manifest file and ensures that every repository listed
with a 'repo_url' is cloned locally. It checks for the existence of the
repository at the specified 'clone_path' and, if it's missing, attempts
to clone it.

This is useful as a preliminary step in a pipeline to guarantee that all
necessary repositories are available for subsequent analysis steps.
"""
import argparse
import os
import sys

from aie.io import csv as aie_csv
from aie.utils.parallel import run_parallel
from aie.utils.cloning import clone_repo
from aie.api.github import get_repo_name_from_url


def ensure_clone_worker(task: dict) -> dict:
    """
    Worker function that checks if a repo is cloned and clones it if not.
    """
    row = task['row']
    # This is an absolute path
    clones_dir = task['clones_dir']
    
    # Accommodate both 'repo_url' and 'github_url' as column names
    repo_url = row.get('repo_url') or row.get('github_url')
    
    if not repo_url:
        print(f"⚠️ Skipping row - no 'repo_url' or 'github_url': {row}", file=sys.stderr)
        row['clone_status'] = 'skipped_no_url'
        return row

    # If we found a github_url, ensure repo_url is also set for consistency
    if 'github_url' in row and 'repo_url' not in row:
        row['repo_url'] = repo_url

    # --- Start of the new, robust checking logic ---

    # 1. Check the clone_path from the input manifest first.
    # This path might be relative, so we need to handle it carefully.
    original_clone_path = row.get('clone_path')
    if original_clone_path:
        # Check if it's a valid git repo. It could be a relative path.
        # The pipeline script runs from the project root, so this should be a safe assumption.
        if os.path.isdir(os.path.join(original_clone_path, '.git')):
            # It exists. Make sure the path is absolute for the output manifest.
            row['clone_path'] = os.path.abspath(original_clone_path)
            row['clone_status'] = 'exists'
            return row

    # 2. If the original path is invalid, construct a standardized, absolute path.
    repo_name = get_repo_name_from_url(repo_url)
    if not repo_name:
        print(f"⚠️ Could not determine repo name from url: {repo_url}", file=sys.stderr)
        row['clone_status'] = 'error_bad_url'
        return row
    
    # This is the new, standardized, and absolute path for the clone.
    dest_path = os.path.join(clones_dir, repo_name)
    row['clone_path'] = dest_path # Update the row immediately

    # 3. Check if a repo already exists at this new standardized path.
    if os.path.isdir(os.path.join(dest_path, '.git')):
        row['clone_status'] = 'exists'
        return row

    # 4. If it doesn't exist at either location, clone it to the standardized path.
    success = clone_repo(
        repo_url=repo_url,
        dest_path=dest_path,
        shallow=False,
        partial=False 
    )

    if success:
        row['clone_status'] = 'cloned'
    else:
        row['clone_status'] = 'failed'

    return row


def main():
    parser = argparse.ArgumentParser(description="Ensures all repositories in a manifest are cloned locally.")
    parser.add_argument("input_csv", help="Path to the manifest CSV file. Must contain a 'repo_url' column.")
    parser.add_argument("output_csv", help="Path for the updated output CSV file.")
    parser.add_argument("--clones-dir", required=True, help="The base directory where repositories should be cloned.")
    parser.add_argument('--max-workers', type=int, default=os.cpu_count(), help="Number of repositories to process in parallel.")
    args = parser.parse_args()

    # --- Load Inputs ---
    try:
        manifest = aie_csv.read_csv(args.input_csv, expect_headers=True)
    except FileNotFoundError:
        print(f"Error: Input manifest not found at '{args.input_csv}'", file=sys.stderr)
        exit(1)

    # Convert clones_dir to an absolute path to ensure all constructed paths are absolute
    abs_clones_dir = os.path.abspath(args.clones_dir)
    os.makedirs(abs_clones_dir, exist_ok=True)
    print(f"ℹ️ Repositories will be ensured in: {abs_clones_dir}")

    # --- Prepare Tasks ---
    tasks = [{'row': row, 'clones_dir': abs_clones_dir} for row in manifest]

    if not tasks:
        print("No repositories to process from the input manifest.")
        open(args.output_csv, 'w').close()
        exit(0)

    # --- Parallel Execution ---
    print(f"Checking and cloning {len(tasks)} repositories with {args.max_workers} workers...")
    results = run_parallel(
        ensure_clone_worker,
        tasks,
        max_workers=args.max_workers,
        executor_type='process',
        description="Ensuring Repositories are Cloned"
    )

    # --- Aggregate and Write Output ---
    if results:
        # The worker returns the full, enriched dictionary.
        aie_csv.write_csv(args.output_csv, results)
        
        cloned_count = sum(1 for r in results if r.get('clone_status') == 'cloned')
        exists_count = sum(1 for r in results if r.get('clone_status') == 'exists')
        failed_count = sum(1 for r in results if r.get('clone_status') == 'failed')

        print(f"\n✅ Processing complete.")
        print(f"   - Already existed: {exists_count}")
        print(f"   - Newly cloned:    {cloned_count}")
        print(f"   - Failed:          {failed_count}")
        print(f"✅ Updated manifest written to {args.output_csv}")
    else:
        print("No results were generated from the analysis.")


if __name__ == "__main__":
    main()
