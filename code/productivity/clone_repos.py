#!/usr/bin/env python3
"""
Clones or updates Git repositories from a list of URLs in a CSV file.
"""
import os
import argparse
from typing import Dict, List
from collections import Counter

from aie.utils.cloning import clone_repo, update_repo
from aie.git.repository import GitRepository
from aie.utils.parallel import run_parallel
from aie.io import csv as csv_utils
from aie.api.github import get_github_tokens


def clone_or_update_worker(task: Dict) -> Dict:
    """
    Worker function to clone a new repository or update an existing one.
    Returns a dictionary with the result of the deepening operation.
    """
    repo_url = task['repo_url']
    clone_path = task['clone_path']
    update = task['update']
    token = task.get('token')
    shallow_since = task.get('shallow_since')
    deepen = task.get('deepen')
    repo_name = repo_url.split('/')[-1]
    result = {'repo_url': repo_url, 'deepen_status': 'NOT_APPLICABLE'}

    try:
        if os.path.exists(clone_path):
            if update:
                print(f"--- Updating {repo_name} ---")
                update_repo(clone_path, repo_url, token=token)
            else:
                print(f"--- Skipping {repo_name}, already exists. ---")
        else:
            print(f"--- Cloning {repo_name} ---")
            clone_successful = clone_repo(
                repo_url, clone_path, token=token, shallow_since=shallow_since)
            if clone_successful and shallow_since and deepen:
                repo = GitRepository(clone_path)
                status = repo.deepen_shallow_history()
                result['deepen_status'] = status
            elif clone_successful:
                result['deepen_status'] = 'NOT_SHALLOW'

    except Exception as e:
        print(f"--- ❌ Failed to process {repo_name}: {e} ---")
        result['deepen_status'] = 'CLONE_FAILED'
    
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Clone or update Git repositories from a CSV file.")
    parser.add_argument("input_repos_csv",
                        help="Path to a CSV file with a 'github_url' column.")
    parser.add_argument(
        "output_dir", help="The directory where repositories will be cloned/updated.")
    parser.add_argument('--update', action='store_true',
                        help="Update existing repositories to the latest commit.")
    parser.add_argument(
        '--shallow-since', help="Perform a shallow clone of commits since a specific date (YYYY-MM-DD).")
    parser.add_argument('--deepen-for-analysis', action='store_true',
                        help="After a shallow clone, fetch parent commits to ensure accurate diffs.")
    parser.add_argument('--max-workers', type=int, default=os.cpu_count(),
                        help="Number of repositories to process in parallel.")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    # Get a token for potential private repos or rate limiting
    tokens = get_github_tokens()
    token = tokens[0] if tokens else None

    repo_urls = csv_utils.read_csv_column_named(
        args.input_repos_csv, "github_url")

    tasks = []
    for url in repo_urls:
        repo_name = f"{url.split('/')[-2]}_{url.split('/')[-1]}"
        task = {
            'repo_url': url,
            'clone_path': os.path.join(args.output_dir, repo_name),
            'update': args.update,
            'token': token,
            'shallow_since': args.shallow_since,
            'deepen': args.deepen_for_analysis,
        }
        tasks.append(task)

    action = "Cloning/Updating" if args.update else "Cloning"
    print(
        f"Starting to process {len(tasks)} repositories with {args.max_workers} workers ({action})...")
    
    results = run_parallel(
        clone_or_update_worker,
        tasks,
        max_workers=args.max_workers,
        executor_type='process',
        description=f"{action} Repositories"
    )
    
    print(f"\n{action} process complete.")

    # --- Report Deepening Statistics ---
    if args.deepen_for_analysis:
        print("\n--- Shallow Clone Deepening Statistics ---")
        stats = Counter(r['deepen_status'] for r in results if r)
        total_processed = len(results)
        
        deepened_count = stats.get('DEEPENED', 0)
        not_shallow_count = stats.get('NOT_SHALLOW', 0)
        failed_count = stats.get('DEEPEN_FAILED', 0)
        clone_failed_count = stats.get('CLONE_FAILED', 0)
        not_applicable_count = stats.get('NOT_APPLICABLE', 0)

        print(f"Total repositories processed: {total_processed}")
        print(f"  - Successfully deepened: {deepened_count}")
        print(f"  - Not shallow or already deep: {not_shallow_count}")
        print(f"  - Deepening failed: {failed_count}")
        print(f"  - Cloning failed (deepening skipped): {clone_failed_count}")
        print(f"  - Not applicable (e.g., repo existed): {not_applicable_count}")
        print("----------------------------------------")


if __name__ == "__main__":
    main()
