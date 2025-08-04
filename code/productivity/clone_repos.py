#!/usr/bin/env python3
"""
Clones or updates Git repositories from an enriched CSV file into category-specific directories.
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
    Worker function to clone a new repository or update an existing one into a categorized path.
    Returns a dictionary with the result of the deepening operation.
    """
    repo_url = task['repo_url']
    clone_path = task['clone_path']
    repo_name = os.path.basename(clone_path)
    result = {'repo_url': repo_url, 'deepen_status': 'NOT_APPLICABLE'}

    try:
        # Ensure the category-specific directory exists before cloning
        os.makedirs(os.path.dirname(clone_path), exist_ok=True)

        if os.path.exists(clone_path):
            if task['update']:
                print(f"--- Updating {repo_name} in {task['category']} ---")
                update_repo(clone_path, repo_url, token=task.get('token'))
            else:
                print(f"--- Skipping {repo_name}, already exists in {task['category']}. ---")
        else:
            print(f"--- Cloning {repo_name} into {task['category']} ---")
            clone_successful = clone_repo(
                repo_url, clone_path, token=task.get('token'), shallow_since=task.get('shallow_since'))
            
            if clone_successful and task.get('shallow_since') and task.get('deepen'):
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
        description="Clone or update Git repositories from an enriched CSV into categorized directories.")
    parser.add_argument("input_repos_csv",
                        help="Path to an enriched CSV file with 'github_url' and 'category' columns.")
    parser.add_argument(
        "output_dir", help="The base directory where categorized repositories will be cloned.")
    parser.add_argument('--update', action='store_true',
                        help="Update existing repositories to the latest commit.")
    parser.add_argument(
        '--shallow-since', help="Perform a shallow clone of commits since a specific date (YYYY-MM-DD).")
    parser.add_argument('--deepen-for-analysis', action='store_true',
                        help="After a shallow clone, fetch parent commits to ensure accurate diffs.")
    parser.add_argument('--max-workers', type=int, default=os.cpu_count(),
                        help="Number of repositories to process in parallel.")
    args = parser.parse_args()

    # This script creates a 'repos' subdirectory for the clones
    repos_base_dir = os.path.join(args.output_dir, "repos")
    os.makedirs(repos_base_dir, exist_ok=True)

    # Get a token for potential private repos or rate limiting
    tokens = get_github_tokens()
    token = tokens[0] if tokens else None

    try:
        projects = csv_utils.read_csv(args.input_repos_csv, expect_headers=True)
    except FileNotFoundError:
        print(f"Error: Input CSV not found at {args.input_repos_csv}")
        exit(1)
    except Exception as e:
        print(f"Error reading CSV file: {e}")
        exit(1)

    tasks = []
    for project in projects:
        url = project.get('github_url')
        category = project.get('category', 'uncategorized')
        if not url:
            continue
        
        repo_name = f"{url.split('/')[-2]}_{url.split('/')[-1]}"
        task = {
            'repo_url': url,
            'clone_path': os.path.join(repos_base_dir, category, repo_name),
            'category': category,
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
