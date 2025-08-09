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
    # print(f"[DEBUG] Reading patterns from: {file_path}")
    try:
        rows = aie_csv.read_csv(file_path, expect_headers=False)
        patterns = [(row[0].strip(), row[1].strip(), row[2].strip()) for row in rows if len(row) >= 3]
        # print(f"[DEBUG] Found {len(patterns)} patterns in {file_path}.")
        # if len(patterns) < 5:
            # print(f"[DEBUG] Patterns sample: {patterns}")
        return patterns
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
    # Handle cases where metric columns are missing or are empty strings
    files_count = int(float(manifest_row.get('matched_files_count') or 0))
    files_lines = int(float(manifest_row.get('matched_files_lines') or 0))
    files_mods = int(float(manifest_row.get('matched_files_mods') or 0))
    ai_commits = commit_metrics.get('ai_commit_count', 0)
    ai_ratio = commit_metrics.get('ai_commit_ratio', 0.0)

    # print(f"[DEBUG] get_adoption_level: files_count={files_count}, files_lines={files_lines}, files_mods={files_mods}, ai_commits={ai_commits}, ai_ratio={ai_ratio:.4f}")

    # Level 0: No Adoption
    if files_count == 0 and ai_commits == 0:
        level = ("0", "No Adoption")
        # print(f"[DEBUG] get_adoption_level -> {level}")
        return level

    # Level 1: Experimental
    if files_count == 0 and 0 < ai_commits < 5 and ai_ratio < 0.01:
        level = ("1", "Experimental")
        # print(f"[DEBUG] get_adoption_level -> {level}")
        return level

    # Level 2: Superficial
    if files_count > 0 and files_mods == 0 and ai_commits == 0:
        if files_count == 1 and files_lines < 10:
            level = ("2a", "Superficial-Drive-by")
        else:
            level = ("2b", "Superficial-Latent")
        # print(f"[DEBUG] get_adoption_level -> {level}")
        return level

    # Level 3: Actively Managed
    if files_mods > 0 and ai_commits == 0:
        level = ("3", "Actively Managed")
        # print(f"[DEBUG] get_adoption_level -> {level}")
        return level

    # Level 4: Commit-Driven
    if files_count == 0 and (ai_commits >= 5 or ai_ratio >= 0.01):
        level = ("4", "Commit-Driven")
        # print(f"[DEBUG] get_adoption_level -> {level}")
        return level

    # Level 5 & 6: Confirmed & Pervasive
    if files_count > 0 and ai_commits > 0:
        is_active = files_mods > 0
        is_pervasive = ai_ratio > 0.10

        # print(f"[DEBUG] get_adoption_level: is_active={is_active}, is_pervasive={is_pervasive}")

        if is_active and is_pervasive:
            level = ("6", "Pervasive")
        elif is_active:
            level = ("5b", "Confirmed-Active")
        else: # Not active
            level = ("5a", "Confirmed-Passive")
        # print(f"[DEBUG] get_adoption_level -> {level}")
        return level

    # Fallback for any unhandled cases
    level = ("7", "Unclassified")
    # print(f"[DEBUG] get_adoption_level -> Fallback: {level}")
    return level


def analyze_repository_adoption(task: dict) -> dict:
    """
    Worker function to analyze a single repository's adoption level.
    """
    manifest_row = task['manifest_row']
    clone_path = manifest_row.get('clone_path')
    repo_name = os.path.basename(clone_path) if clone_path else 'Unknown'
    # print(f"\n[DEBUG] Starting analysis for repository: {repo_name}")
    # print(f"[DEBUG] Manifest row data: {manifest_row}")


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
        # print(f"[DEBUG] ❌ Error for {repo_name}: Clone path not found or not a directory at '{clone_path}'")
        return result

    try:
        # --- Commit Analysis ---
        # print(f"[DEBUG] {repo_name}: Initializing GitRepository at {clone_path}")
        repo = GitRepository(clone_path)
        # print(f"[DEBUG] {repo_name}: Fetching commit info (all_branches=True, include_merges=False)")
        all_commits = repo.get_commit_info(all_branches=True, include_merges=False)
        total_commits = len(all_commits)
        # print(f"[DEBUG] {repo_name}: Found {total_commits} total commits.")

        if total_commits == 0:
            commit_metrics = {'total_commits': 0, 'ai_commit_count': 0, 'ai_commit_ratio': 0.0}
            # print(f"[DEBUG] {repo_name}: No commits found. Skipping classification.")
        else:
            # print(f"[DEBUG] {repo_name}: Starting commit classification...")
            # print(f"[DEBUG] {repo_name}: AI patterns count: {len(task['ai_patterns'])}")
            # print(f"[DEBUG] {repo_name}: Bot patterns count: {len(task['bot_patterns'])}")
            classifications = classify_repository_commits(
                repo_path=clone_path,
                ai_patterns_data=task['ai_patterns'],
                bot_patterns_data=task['bot_patterns'],
                main_branch_only=False, # Analyze all branches
                max_workers=1 # Already parallelized at repo level
            )
            # print(f"[DEBUG] {repo_name}: Classification complete. Received {len(classifications)} classification results.")

            ai_commits_found = [c for c in classifications if c['type'].lower() == 'ai']
            ai_commit_count = len(ai_commits_found)
            # print(f"[DEBUG] {repo_name}: Found {ai_commit_count} AI commits.")
            # if ai_commit_count > 0:
                # print(f"[DEBUG] {repo_name}: AI commits details: {ai_commits_found}")

            commit_metrics = {
                'total_commits': total_commits,
                'ai_commit_count': ai_commit_count,
                'ai_commit_ratio': ai_commit_count / total_commits if total_commits > 0 else 0.0
            }
            # print(f"[DEBUG] {repo_name}: Calculated commit metrics: {commit_metrics}")

        # --- Classification ---
        # print(f"[DEBUG] {repo_name}: Determining adoption level...")
        level_id, level_name = get_adoption_level(manifest_row, commit_metrics)
        # print(f"[DEBUG] {repo_name}: Adoption level result: id={level_id}, name='{level_name}'")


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
        import traceback
        traceback.print_exc()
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

    # print("[DEBUG] --- Starting AI Adoption Classification ---")
    # print(f"[DEBUG] Input Manifest: {args.input_cloned_manifest_csv}")
    # print(f"[DEBUG] Output CSV: {args.output_csv}")
    # print(f"[DEBUG] AI Patterns: {args.ai_patterns}")
    # print(f"[DEBUG] Bot Patterns: {args.bot_patterns}")
    # print(f"[DEBUG] Max Workers: {args.max_workers}")


    # --- Load Inputs ---
    try:
        # print("[DEBUG] Loading cloned manifest CSV...")
        cloned_manifest = aie_csv.read_csv(args.input_cloned_manifest_csv, expect_headers=True)
        # print(f"[DEBUG] Loaded {len(cloned_manifest)} rows from manifest.")
    except FileNotFoundError:
        print(f"Error: Input manifest not found at '{args.input_cloned_manifest_csv}'")
        exit(1)

    # print("[DEBUG] Loading AI and Bot patterns...")
    ai_patterns = read_patterns_from_csv(args.ai_patterns)
    bot_patterns = read_patterns_from_csv(args.bot_patterns)

    # --- Prepare Tasks ---
    # print("[DEBUG] Preparing tasks for parallel processing...")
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

    # print(f"[DEBUG] Created {len(tasks)} tasks.")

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
        # print(f"[DEBUG] Aggregating {len(results)} results...")
        # The worker returns the full, enriched dictionary.
        # aie_csv.write_csv will dynamically create the header from all keys.
        aie_csv.write_csv(args.output_csv, results)
        print(f"\n✅ Successfully wrote {len(results)} classified repositories to {args.output_csv}")
    else:
        print("\nNo results were generated from the analysis.")

    # print("[DEBUG] --- Script Finished ---")


if __name__ == "__main__":
    main()
