#!/usr/bin/env python3
"""
Clones or updates Git repositories from an enriched CSV file into category-specific directories.
This script tracks the status of each clone and produces a new, clean manifest file containing
only the repositories that were successfully cloned or already existed.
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
    Returns a dictionary with the original task data and the final status.
    """
    repo_url = task['project']['github_url']
    clone_path = task['clone_path']
    repo_name = os.path.basename(clone_path)

    result = task.copy()
    result.update({
        'clone_status': 'UNKNOWN',
        'deepen_status': 'NOT_APPLICABLE'
    })

    try:
        os.makedirs(os.path.dirname(clone_path), exist_ok=True)

        if os.path.isdir(os.path.join(clone_path, '.git')):
            if task['update']:
                print(
                    f"--- Updating {repo_name} in {task['project']['category']} ---")
                update_repo(clone_path, repo_url, token=task.get('token'))
            else:
                print(
                    f"--- Skipping {repo_name}, already exists in {task['project']['category']}. ---")
            result['clone_status'] = 'SKIPPED_EXISTS'
        else:
            print(
                f"--- Cloning {repo_name} into {task['project']['category']} ---")
            clone_successful = clone_repo(
                repo_url, clone_path, token=task.get('token'), shallow_since=task.get('shallow_since'), no_checkout=True)

            if clone_successful:
                result['clone_status'] = 'SUCCESS'
                if task.get('shallow_since') and task.get('deepen'):
                    repo = GitRepository(clone_path)
                    status = repo.deepen_shallow_history()
                    result['deepen_status'] = status
                else:
                    result['deepen_status'] = 'NOT_SHALLOW'
            else:
                result['clone_status'] = 'FAILED'
                result['deepen_status'] = 'CLONE_FAILED'

    except Exception as e:
        print(f"--- ❌ Failed to process {repo_name}: {e} ---")
        result['clone_status'] = 'FAILED'
        result['deepen_status'] = 'CLONE_FAILED'

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Clone or update Git repositories from an enriched CSV file into categorized directories.")
    parser.add_argument("input_repos_csv",
                        help="Path to an enriched CSV file with 'github_url' and 'category' columns.")
    parser.add_argument("output_dir",
                        help="The base directory where categorized repositories will be cloned.")
    parser.add_argument("--output-manifest", required=True,
                        help="Path to write the new manifest CSV file containing only successful clones.")
    parser.add_argument('--update', action='store_true',
                        help="Update existing repositories to the latest commit.")
    parser.add_argument('--shallow-since',
                        help="Perform a shallow clone of commits since a specific date (YYYY-MM-DD).")
    parser.add_argument('--deepen-for-analysis', action='store_true',
                        help="After a shallow clone, fetch parent commits to ensure accurate diffs.")
    parser.add_argument('--max-workers', type=int, default=os.cpu_count(),
                        help="Number of repositories to process in parallel.")
    args = parser.parse_args()

    repos_base_dir = os.path.join(args.output_dir, "repos")
    os.makedirs(repos_base_dir, exist_ok=True)

    tokens = get_github_tokens()
    token = tokens[0] if tokens else None

    try:
        projects = csv_utils.read_csv(
            args.input_repos_csv, expect_headers=True)
    except FileNotFoundError:
        print(f"Error: Input CSV not found at {args.input_repos_csv}")
        exit(1)

    tasks = []
    for project in projects:
        url = project.get('github_url')
        if not url:
            continue

        repo_name = f"{url.split('/')[-2]}_{url.split('/')[-1]}"
        category = project.get('category', 'uncategorized')

        task = {
            'project': project,
            'clone_path': os.path.join(repos_base_dir, category, repo_name),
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

    # --- Process Results and Generate Clean Manifest ---
    successful_projects = []
    for result in results:
        if result and result.get('clone_status') in ['SUCCESS', 'SKIPPED_EXISTS']:
            # Add the clone_path to the original project data
            project_data = result['project']
            project_data['clone_path'] = result['clone_path']
            successful_projects.append(project_data)

    print(
        f"\nSuccessfully cloned or found {len(successful_projects)} out of {len(tasks)} total repositories.")

    if successful_projects:
        # The header for the new manifest should be the keys from the original manifest plus 'clone_path'
        new_header = list(projects[0].keys()) + ['clone_path']
        # Ensure clone_path is last and prevent duplicates
        if 'clone_path' in projects[0].keys():
            new_header = list(projects[0].keys())

        try:
            csv_utils.write_csv(args.output_manifest,
                                successful_projects, headers=new_header)
            print(
                f"Clean manifest of successful clones written to: {args.output_manifest}")
        except Exception as e:
            print(f"Error writing clean manifest file: {e}")
            exit(1)
    else:
        print("Warning: No repositories were successfully cloned.")

    # --- Report Deepening Statistics ---
    if args.deepen_for_analysis:
        print("\n--- Shallow Clone Deepening Statistics ---")
        stats = Counter(r['deepen_status'] for r in results if r)
        total_processed = len(results)

        print(f"Total repositories processed: {total_processed}")
        print(f"  - Successfully deepened: {stats.get('DEEPENED', 0)}")
        print(
            f"  - Not shallow or already deep: {stats.get('NOT_SHALLOW', 0)}")
        print(f"  - Deepening failed: {stats.get('DEEPEN_FAILED', 0)}")
        print(
            f"  - Cloning failed (deepening skipped): {stats.get('CLONE_FAILED', 0)}")
        print(
            f"  - Not applicable (e.g., repo existed): {stats.get('NOT_APPLICABLE', 0)}")
        print("----------------------------------------")


if __name__ == "__main__":
    main()
