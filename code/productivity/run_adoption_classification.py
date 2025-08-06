#!/usr/bin/env python3
"""
AI Adoption Classification Analysis

This script takes a manifest of successfully cloned repositories, analyzes their
commit history to detect AI-authored commits, and then classifies each
repository into a specific level of AI adoption based on both the commit data
and file-based metrics from the input manifest.
"""
import argparse
import os
from typing import Dict, List, Tuple

from aie.git.repository import GitRepository
from aie.analysis.classification import classify_repository_commits
from aie.io import csv as aie_csv
from aie.utils.parallel import run_parallel


def read_patterns_from_csv(file_path: str) -> List[Tuple[str, str, str]]:
    """Reads patterns from a 3-column CSV into a list of tuples."""
    try:
        rows = aie_csv.read_csv(file_path, expect_headers=False)
        return [(row[0].strip(), row[1].strip(), row[2].strip()) for row in rows if len(row) >= 3]
    except FileNotFoundError:
        print(f"Warning: Pattern file not found at {file_path}. Skipping.")
        return []
    except Exception as e:
        print(f"Error reading pattern file {file_path}: {e}")
        return []


def get_adoption_level(manifest_row: dict, commit_metrics: dict) -> tuple[str, str]:
    """
    Applies the classification logic from the V4 model to determine adoption level.
    """
    # Extract metrics, ensuring type safety and providing defaults
    files_count = int(float(manifest_row.get('matched_files_count', 0)))
    files_lines = int(float(manifest_row.get('matched_files_lines', 0)))
    files_mods = int(float(manifest_row.get('matched_files_mods', 0)))
    ai_commits = commit_metrics.get('ai_commit_count', 0)
    ai_ratio = commit_metrics.get('ai_commit_ratio', 0.0)

    # Level 0: No Adoption
    if files_count == 0 and ai_commits == 0:
        return "0", "No Adoption"

    # Level 1: Experimental
    if files_count == 0 and 0 < ai_commits < 5 and ai_ratio < 0.01:
        return "1", "Experimental"

    # Level 2: Superficial
    if files_count > 0 and files_mods == 0 and ai_commits == 0:
        if files_count == 1 and files_lines < 10:
            return "2a", "Superficial-Drive-by"
        else:
            return "2b", "Superficial-Latent"

    # Level 3: Actively Managed
    if files_mods > 0 and ai_commits == 0:
        return "3", "Actively Managed"

    # Level 4: Commit-Driven
    if files_count == 0 and (ai_commits >= 5 or ai_ratio >= 0.01):
        return "4", "Commit-Driven"

    # Level 5 & 6: Confirmed & Pervasive
    if files_count > 0 and ai_commits > 0:
        is_active = files_mods > 0
        is_pervasive = ai_ratio > 0.10

        if is_active and is_pervasive:
            return "6", "Pervasive"
        elif is_active:
            return "5b", "Confirmed-Active"
        else: # Not active
            return "5a", "Confirmed-Passive"

    # Fallback for any unhandled cases
    return "7", "Unclassified"


def analyze_repository_adoption(task: dict) -> dict:
    """
    Worker function to analyze a single repository's adoption level.
    """
    manifest_row = task['manifest_row']
    clone_path = manifest_row.get('clone_path')
    repo_name = os.path.basename(clone_path) if clone_path else 'Unknown'

    result = manifest_row.copy()
    result.update({
        'total_commits': 0,
        'ai_commit_count': 0,
        'ai_commit_ratio': 0.0,
        'ai_adoption_level_id': 'E',
        'ai_adoption_level_name': 'Analysis Error'
    })

    if not clone_path or not os.path.isdir(clone_path):
        result['ai_adoption_level_name'] = 'Analysis Error - Clone Path Not Found'
        return result

    try:
        # --- Commit Analysis ---
        repo = GitRepository(clone_path)
        all_commits = repo.get_commit_info(all_branches=True, include_merges=False)
        total_commits = len(all_commits)

        if total_commits == 0:
            commit_metrics = {'total_commits': 0, 'ai_commit_count': 0, 'ai_commit_ratio': 0.0}
        else:
            classifications = classify_repository_commits(
                repo_path=clone_path,
                ai_patterns_data=task['ai_patterns'],
                bot_patterns_data=task['bot_patterns'],
                main_branch_only=False, # Analyze all branches
                max_workers=1 # Already parallelized at repo level
            )
            ai_commit_count = sum(1 for c in classifications if c['type'] == 'ai')
            commit_metrics = {
                'total_commits': total_commits,
                'ai_commit_count': ai_commit_count,
                'ai_commit_ratio': ai_commit_count / total_commits if total_commits > 0 else 0.0
            }

        # --- Classification ---
        level_id, level_name = get_adoption_level(manifest_row, commit_metrics)

        result.update({
            'total_commits': commit_metrics['total_commits'],
            'ai_commit_count': commit_metrics['ai_commit_count'],
            'ai_commit_ratio': commit_metrics['ai_commit_ratio'],
            'ai_adoption_level_id': level_id,
            'ai_adoption_level_name': level_name
        })
        print(f"✅ Successfully classified {repo_name} as: {level_id}-{level_name}")
        return result

    except Exception as e:
        print(f"❌ Error analyzing {repo_name}: {e}")
        result['ai_adoption_level_name'] = f"Analysis Error - {e}"
        return result


def main():
    parser = argparse.ArgumentParser(description="Analyze and classify AI adoption levels for a set of cloned repositories.")
    parser.add_argument("input_cloned_manifest_csv", help="Path to the manifest CSV from the cloning step.")
    parser.add_argument("output_csv", help="Path for the final, classified output CSV file.")
    parser.add_argument("--ai-patterns", required=True, help="CSV file with AI author patterns.")
    parser.add_argument("--bot-patterns", required=True, help="CSV file with Bot author patterns.")
    parser.add_argument('--max-workers', type=int, default=os.cpu_count(), help="Number of repositories to process in parallel.")
    args = parser.parse_args()

    # --- Load Inputs ---
    try:
        cloned_manifest = aie_csv.read_csv(args.input_cloned_manifest_csv, expect_headers=True)
    except FileNotFoundError:
        print(f"Error: Input manifest not found at '{args.input_cloned_manifest_csv}'")
        exit(1)

    ai_patterns = read_patterns_from_csv(args.ai_patterns)
    bot_patterns = read_patterns_from_csv(args.bot_patterns)

    # --- Prepare Tasks ---
    tasks = [{
        'manifest_row': row,
        'ai_patterns': ai_patterns,
        'bot_patterns': bot_patterns
    } for row in cloned_manifest]

    if not tasks:
        print("No repositories to analyze from the input manifest.")
        # Create an empty output file
        open(args.output_csv, 'w').close()
        exit(0)

    # --- Parallel Execution ---
    print(f"Starting adoption classification for {len(tasks)} repositories with {args.max_workers} workers...")
    results = run_parallel(
        analyze_repository_adoption,
        tasks,
        max_workers=args.max_workers,
        executor_type='process',
        description="Classifying Repositories"
    )

    # --- Aggregate and Write Output ---
    if results:
        # The worker returns the full, enriched dictionary.
        # aie_csv.write_csv will dynamically create the header from all keys.
        aie_csv.write_csv(args.output_csv, results)
        print(f"\n✅ Successfully wrote {len(results)} classified repositories to {args.output_csv}")
    else:
        print("\nNo results were generated from the analysis.")


if __name__ == "__main__":
    main()
