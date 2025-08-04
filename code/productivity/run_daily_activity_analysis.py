#!/usr/bin/env python3
"""
Daily Developer Activity Analysis Pipeline

Orchestrates an analysis of daily lines added and removed for a list of Git repositories
from an enriched CSV file. It places all outputs in category-specific directories.
"""
import os
import argparse
import datetime
import pytz
from typing import List, Dict, Tuple

from aie.utils.parallel import run_parallel
from aie.git.repository import GitRepository
from aie.analysis.classification import classify_repository_commits
from aie.analysis.productivity.daily_analyzer import DailyActivityAnalyzer
from aie.io import csv as csv_utils


def read_patterns_from_csv(file_path: str) -> List[Tuple[str, str, str]]:
    """Reads patterns from a 3-column CSV into a list of tuples."""
    try:
        rows = csv_utils.read_csv(file_path, expect_headers=False)
        return [(row[0].strip(), row[1].strip(), row[2].strip()) for row in rows if len(row) == 3]
    except FileNotFoundError:
        print(f"Warning: Pattern file not found at {file_path}. Skipping.")
        return []
    except Exception as e:
        print(f"Error reading pattern file {file_path}: {e}")
        return []


def pipeline_worker(task: Dict):
    """
    The core worker function that processes a single repository through the entire pipeline.
    """
    repo_path = task['repo_path']
    repo_name = os.path.basename(repo_path)
    category = task['category']
    
    # --- DEBUG ---
    print(f"\n--- [DEBUG] Processing task for {repo_name} ---")
    print(f"  - Repo Path: {task['repo_path']}")
    print(f"  - Category: {task['category']}")
    print(f"  - Main Branch Only: {task['main_branch_only']}")
    print(f"  - Start Date: {task['start_date']}")
    print(f"  - End Date: {task['end_date']}")
    print(f"  - Comparison Date: {task['comparison_date']}")
    print(f"  - AI Patterns Loaded: {len(task['ai_patterns'])}")
    print(f"  - Bot Patterns Loaded: {len(task['bot_patterns'])}")
    # --- END DEBUG ---

    if not os.path.isdir(repo_path):
        print(f"--- ❌ Skipping analysis for {repo_name}: Cloned repository not found at {repo_path} ---")
        return

    print(f"--- Starting daily analysis for {repo_name} in category '{category}' ---")

    try:
        # --- Step 1: Classify Commits ---
        print(f"Step 1: Classifying commits for {repo_name}...")
        classification_results = classify_repository_commits(
            repo_path=repo_path,
            ai_patterns_data=task['ai_patterns'],
            bot_patterns_data=task['bot_patterns'],
            main_branch_only=task['main_branch_only'],
            max_workers=1 # Already parallelized at the repo level
        )
        if not classification_results:
            print(f"Step 1 skipped: No commits to classify for {repo_name}.")
            return
        
        headers = ["commit", "type", "details"]
        csv_utils.write_csv(task['classification_output_path'], classification_results, headers=headers)
        print(f"Step 1 complete: Classification saved to {task['classification_output_path']}")

        # --- Step 2: Analyze Daily Activity ---
        print(f"Step 2: Analyzing daily activity for {repo_name}...")
        repo = GitRepository(repo_path)
        
        analyzer = DailyActivityAnalyzer(
            repo,
            categories_csv=task['classification_output_path']
        )
        metrics = analyzer.analyze_repository(
            task['start_date'],
            task['end_date'],
            task['main_branch_only']
        )
        
        if metrics:
            # Handle comparison date logic, which is now per-repo
            comparison_date = task.get('comparison_date')
            if comparison_date:
                for metric in metrics:
                    metric_date = datetime.datetime.strptime(metric['date'], "%Y-%m-%d").replace(tzinfo=pytz.UTC)
                    metric['period'] = 'after' if metric_date >= comparison_date else 'before'

            csv_utils.write_csv(task['activity_output_path'], metrics)
            print(f"Step 2 complete: Daily activity metrics saved to {task['activity_output_path']}")
        else:
            print(f"Step 2 skipped: No daily activity metrics generated for {repo_name}.")

        print(f"--- ✅ Successfully finished daily analysis for {repo_name} ---")

    except Exception as e:
        print(f"--- ❌ Pipeline failed for {repo_name}: {e} ---")


def main():
    parser = argparse.ArgumentParser(description="Run the daily activity analysis pipeline using an enriched CSV of repositories.")
    parser.add_argument("input_selected_repos_csv", help="Path to the enriched CSV file from the selection step.")
    parser.add_argument("output_dir", help="The base directory where all categorized results will be stored.")
    parser.add_argument("--ai-patterns", required=True, help="CSV file with AI patterns.")
    parser.add_argument("--bot-patterns", required=True, help="CSV file with Bot patterns.")
    parser.add_argument('--main-branch-only', action='store_true', help="Analyze only the main branch.")
    parser.add_argument('--max-workers', type=int, default=os.cpu_count(), help="Number of repositories to process in parallel.")
    parser.add_argument('--start-date', default="2024-01-01", help="Start date for analysis (YYYY-MM-DD).")
    parser.add_argument('--end-date', default="2025-12-31", help="End date for analysis (YYYY-MM-DD).")
    
    args = parser.parse_args()

    # --- Load Inputs & Prepare Dates ---
    try:
        projects = csv_utils.read_csv(args.input_selected_repos_csv, expect_headers=True)
    except FileNotFoundError:
        print(f"Error: Input CSV not found at {args.input_selected_repos_csv}")
        exit(1)

    ai_patterns = read_patterns_from_csv(args.ai_patterns)
    bot_patterns = read_patterns_from_csv(args.bot_patterns)
    
    start_date = datetime.datetime.strptime(args.start_date, "%Y-%m-%d").replace(tzinfo=pytz.UTC)
    end_date = datetime.datetime.strptime(args.end_date, "%Y-%m-%d").replace(tzinfo=pytz.UTC)

    # --- Prepare Tasks for Parallel Execution ---
    tasks = []
    for project in projects:
        repo_url = project.get('github_url')
        category = project.get('category', 'uncategorized')
        if not repo_url:
            continue
        
        repo_name = f"{repo_url.split('/')[-2]}_{repo_url.split('/')[-1]}"
        
        # Define categorized output paths
        repo_clone_path = os.path.join(args.output_dir, 'repos', category, repo_name)
        classifications_dir = os.path.join(args.output_dir, 'commit_classifications', category)
        activity_dir = os.path.join(args.output_dir, 'daily_activity', category)
        
        # Ensure output directories exist for this specific project's category
        os.makedirs(classifications_dir, exist_ok=True)
        os.makedirs(activity_dir, exist_ok=True)

        # Determine the comparison date from the adoption timestamp
        comparison_date = None
        adoption_ts = project.get('adoption_date')
        if adoption_ts and adoption_ts.isdigit():
            comparison_date = datetime.datetime.fromtimestamp(int(adoption_ts), tz=pytz.UTC)

        task = {
            'repo_path': repo_clone_path,
            'category': category,
            'classification_output_path': os.path.join(classifications_dir, f"{repo_name}_classifications.csv"),
            'activity_output_path': os.path.join(activity_dir, f"{repo_name}_daily_activity.csv"),
            'ai_patterns': ai_patterns,
            'bot_patterns': bot_patterns,
            'main_branch_only': args.main_branch_only,
            'start_date': start_date,
            'end_date': end_date,
            'comparison_date': comparison_date, # This is now dynamic per-project
        }
        tasks.append(task)

    # --- Run Pipeline in Parallel ---
    print(f"Starting daily activity pipeline for {len(tasks)} repositories with {args.max_workers} workers...")
    run_parallel(
        pipeline_worker,
        tasks,
        max_workers=args.max_workers,
        executor_type='process',
        description="Processing Repositories for Daily Activity"
    )
    print("\nPipeline execution complete.")


if __name__ == "__main__":
    main()
