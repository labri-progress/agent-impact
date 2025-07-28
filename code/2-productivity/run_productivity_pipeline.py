#!/usr/bin/env python3
"""
Productivity Analysis Pipeline

Orchestrates the end-to-end productivity analysis for a list of Git repositories.
The pipeline performs the following steps for each repository:
1. Clones the repository from its GitHub URL.
2. Classifies all relevant commits as 'ai', 'bot', or 'human' based on author patterns.
3. Analyzes the commit history to compute productivity metrics (lines added, deleted, churn).
4. Saves the classification and productivity metrics to separate CSV files.
"""
import os
import argparse
import datetime
import pytz
from typing import List, Dict, Tuple

from aie.utils.cloning import clone_repo
from aie.utils.parallel import run_parallel
from aie.git.repository import GitRepository
from aie.analysis.classification import classify_repository_commits
from aie.analysis.productivity.analyzer import GitProductivityAnalyzer
from aie.analysis.attribution.analyzer import FileAttributionAnalyzer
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
    repo_url = task['repo_url']
    repo_name = repo_url.split('/')[-1]
    print(f"--- Starting pipeline for {repo_name} ---")

    try:
        # --- Step 1: Clone Repository ---
        print(f"Step 1: Cloning {repo_name}...")
        clone_successful = clone_repo(repo_url, task['clone_path'])
        if not clone_successful:
            raise RuntimeError(f"Failed to clone {repo_url}")
        print(f"Step 1 complete: Repository cloned to {task['clone_path']}")

        # --- Step 2: Classify Commits ---
        print(f"Step 2: Classifying commits for {repo_name}...")
        classification_results = classify_repository_commits(
            repo_path=task['clone_path'],
            ai_patterns_data=task['ai_patterns'],
            bot_patterns_data=task['bot_patterns'],
            main_branch_only=task['main_branch_only'],
            max_workers=task['max_workers']
        )
        if not classification_results:
            print(f"Step 2 skipped: No commits to classify for {repo_name}.")
            return
        
        headers = ["commit", "type", "details"]
        csv_utils.write_csv(task['classification_output_path'], classification_results, headers=headers)
        print(f"Step 2 complete: Classification saved to {task['classification_output_path']}")

        # --- Step 3: Analyze Productivity ---
        print(f"Step 3: Analyzing productivity for {repo_name}...")
        repo = GitRepository(task['clone_path'])
        
        # Parse dates, providing a default 10-year window if not specified
        end_date = datetime.datetime.strptime(task['end_date'], "%Y-%m-%d").replace(tzinfo=pytz.UTC) if task.get('end_date') else datetime.datetime.now(pytz.UTC)
        start_date = datetime.datetime.strptime(task['start_date'], "%Y-%m-%d").replace(tzinfo=pytz.UTC) if task.get('start_date') else end_date - datetime.timedelta(days=365*10)

        analyzer = GitProductivityAnalyzer(
            repo,
            categories_csv=task['classification_output_path'],
            churn_thresholds_days=task['churn_periods']
        )
        metrics = analyzer.analyze_repository(start_date, end_date, task['main_branch_only'])
        
        if metrics:
            metrics_data = [m.to_dict() for m in metrics]
            csv_utils.write_csv(task['productivity_output_path'], metrics_data)
            print(f"Step 3 complete: Productivity metrics saved to {task['productivity_output_path']}")
        else:
            print(f"Step 3 skipped: No productivity metrics generated for {repo_name}.")

        # --- Step 4: (Optional) File Attribution Analysis ---
        if task.get('run_file_attribution'):
            print(f"Step 4: Analyzing file attribution for {repo_name}...")
            attribution_analyzer = FileAttributionAnalyzer(repo, categories_csv=task['classification_output_path'])
            attribution_metrics = attribution_analyzer.analyze_repository_files(start_date, end_date, task['main_branch_only'])
            
            if attribution_metrics:
                csv_utils.write_csv(task['attribution_output_path'], attribution_metrics)
                print(f"Step 4 complete: File attribution metrics saved to {task['attribution_output_path']}")
            else:
                print(f"Step 4 skipped: No file attribution metrics generated for {repo_name}.")

        print(f"--- ✅ Successfully finished pipeline for {repo_name} ---")

    except Exception as e:
        print(f"--- ❌ Pipeline failed for {repo_name}: {e} ---")


def main():
    parser = argparse.ArgumentParser(description="Run the productivity analysis pipeline for a list of repositories.")
    parser.add_argument("input_repos_csv", help="Path to a CSV file with a 'github_url' column.")
    parser.add_argument("output_dir", help="The base directory where all results will be stored.")
    parser.add_argument("--ai-patterns", required=True, help="CSV file with AI patterns.")
    parser.add_argument("--bot-patterns", required=True, help="CSV file with Bot patterns.")
    parser.add_argument('--main-branch-only', action='store_true', help="Analyze only the main branch.")
    parser.add_argument('--max-workers', type=int, default=4, help="Number of repositories to process in parallel.")
    parser.add_argument('--churn-periods', type=int, nargs='+', default=[7, 14, 28], help="List of churn survival periods in days (e.g., 7 14 28).")
    parser.add_argument('--file-attribution', action='store_true', help="Enable file-level attribution analysis.")
    parser.add_argument('--start-date', help="Start date for analysis (YYYY-MM-DD).")
    parser.add_argument('--end-date', help="End date for analysis (YYYY-MM-DD).")
    
    args = parser.parse_args()

    # --- Setup Output Directories ---
    repos_dir = os.path.join(args.output_dir, "repos")
    classifications_dir = os.path.join(args.output_dir, "commit_classifications")
    metrics_dir = os.path.join(args.output_dir, "productivity_metrics")
    attribution_dir = os.path.join(args.output_dir, "file_attribution")
    os.makedirs(repos_dir, exist_ok=True)
    os.makedirs(classifications_dir, exist_ok=True)
    os.makedirs(metrics_dir, exist_ok=True)
    if args.file_attribution:
        os.makedirs(attribution_dir, exist_ok=True)

    # --- Load Inputs ---
    repo_urls = csv_utils.read_csv_column_named(args.input_repos_csv, "github_url")
    ai_patterns = read_patterns_from_csv(args.ai_patterns)
    bot_patterns = read_patterns_from_csv(args.bot_patterns)

    # --- Prepare Tasks for Parallel Execution ---
    tasks = []
    for url in repo_urls:
        repo_name = f"{url.split('/')[-2]}_{url.split('/')[-1]}"
        task = {
            'repo_url': url,
            'clone_path': os.path.join(repos_dir, repo_name),
            'classification_output_path': os.path.join(classifications_dir, f"{repo_name}_classifications.csv"),
            'productivity_output_path': os.path.join(metrics_dir, f"{repo_name}_productivity.csv"),
            'ai_patterns': ai_patterns,
            'bot_patterns': bot_patterns,
            'main_branch_only': args.main_branch_only,
            'churn_periods': args.churn_periods,
            'run_file_attribution': args.file_attribution,
            'start_date': args.start_date,
            'end_date': args.end_date,
            'max_workers': args.max_workers,
        }
        if args.file_attribution:
            task['attribution_output_path'] = os.path.join(attribution_dir, f"{repo_name}_file_attribution.csv")
        tasks.append(task)

    # --- Run Pipeline in Parallel ---
    print(f"Starting productivity pipeline for {len(tasks)} repositories with {args.max_workers} workers...")
    run_parallel(
        pipeline_worker,
        tasks,
        max_workers=args.max_workers,
        executor_type='process',
        description="Processing Repositories"
    )
    print("\nPipeline execution complete.")


if __name__ == "__main__":
    main()
