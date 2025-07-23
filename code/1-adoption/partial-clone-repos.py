#!/usr/bin/env python3
"""
Script to partial clone GitHub repositories from a CSV file.
Usage: python partial-clone-repos.py <input_csv> <output_dir> <output_csv>

This script leverages the central cloning utility in `aie.utils.cloning`.
It can filter repositories based on tool adoption data from a previous step.
"""

import argparse
import os
import sys
from urllib.parse import urlparse

from aie.io import csv as aie_csv
from aie.utils import cloning, parallel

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

def clone_worker(task: dict):
    """Worker function for parallel cloning."""
    url = task.get("url")
    output_dir = task.get("output_dir")
    token = task.get("token")
    
    repo_name = get_repo_name_from_url(url)
    if not repo_name:
        return {"url": url, "clone_status": "Failed", "clone_message": "Could not determine repo name", "clone_path": ""}

    clone_path = os.path.join(output_dir, repo_name)

    # Use the centralized cloning function
    success = cloning.clone_repo(
        url,
        clone_path,
        token=token,
        partial=True,
        no_checkout=True
    )
    
    status = "Success" if success else "Failed"
    message = ""
    if success:
        # The function returns True if the repo already exists.
        message = f"Repository exists or was cloned to {clone_path}"
    else:
        message = "Cloning process failed"

    return {"url": url, "clone_status": status, "clone_message": message, "clone_path": clone_path if success else ""}


def main():
    parser = argparse.ArgumentParser(
        description="Partial clone GitHub repositories from an enriched CSV file."
    )
    parser.add_argument('input_csv', help='Input CSV from find-tools.py')
    parser.add_argument('output_dir', help='Directory where repositories will be cloned')
    parser.add_argument('output_csv', help='Path for the output CSV with added clone status columns')
    
    parser.add_argument('--only-adopters', action='store_true', help='Only clone repositories that use at least one identified tool.')
    
    parser.add_argument('--workers', '-j', type=int, default=10, help='Number of parallel workers (default: 10)')
    parser.add_argument('--token', default=os.getenv("GITHUB_TOKEN"), help="GitHub PAT (or GITHUB_TOKEN env var).")
    parser.add_argument('--url_column', default="url", help="Name of the column with repo URLs (default: 'url').")
    parser.add_argument('--adopter_column', default="uses_any_tool", help="Name of the column indicating tool adoption (default: 'uses_any_tool').")

    args = parser.parse_args()
    
    # --- Pre-run Checks ---
    if not args.token:
        print("⚠️  Warning: No GitHub token provided via --token or GITHUB_TOKEN env var.", file=sys.stderr)
        print("Cloning may fail for private repos or due to rate limiting.", file=sys.stderr)

    try:
        os.makedirs(args.output_dir, exist_ok=True)
    except Exception as e:
        print(f"❌ Cannot create output directory '{args.output_dir}': {str(e)}", file=sys.stderr)
        sys.exit(1)
    
    # --- Task Preparation ---
    try:
        input_data = aie_csv.read_csv(args.input_csv)
    except FileNotFoundError:
        print(f"❌ Input CSV file '{args.input_csv}' not found", file=sys.stderr)
        sys.exit(1)

    repos_to_clone = []
    if args.only_adopters:
        print(f"Filtering repositories based on column '{args.adopter_column}'...")
        for row in input_data:
            # CSV values are strings. 'True' or 'true'.
            if str(row.get(args.adopter_column, 'False')).lower() == 'true':
                repos_to_clone.append(row)
        print(f"Found {len(repos_to_clone)} repositories that are tool adopters.")
    else:
        repos_to_clone = input_data
        print("Processing all repositories from input CSV.")

    tasks = [
        {"url": row[args.url_column], "output_dir": args.output_dir, "token": args.token}
        for row in repos_to_clone if row.get(args.url_column) and row[args.url_column].startswith("http")
    ]

    if not tasks:
        print("❌ No valid GitHub URLs found to process.")
        # Still write the output file, but with no new clone information
        aie_csv.write_csv(args.output_csv, input_data)
        sys.exit(0)
    
    print(f"📋 Found {len(tasks)} repository URLs to clone.")
    
    # --- Execution ---
    print(f"\n🚀 Starting parallel cloning with {args.workers} workers...")
    results = parallel.run_parallel(clone_worker, tasks, max_workers=args.workers)
    
    # --- Aggregate and Enrich Results ---
    print("Aggregating results and enriching input CSV...")
    results_map = {res['url']: res for res in results}
    
    output_data = []
    new_headers = []
    if input_data:
        new_headers = list(input_data[0].keys())
    
    # Add new headers if they don't exist
    new_clone_headers = ["clone_status", "clone_message", "clone_path"]
    for header in new_clone_headers:
        if header not in new_headers:
            new_headers.append(header)

    for row in input_data:
        repo_url = row.get(args.url_column)
        if repo_url in results_map:

            row.update(results_map[repo_url])
        output_data.append(row)

    # --- Write Enriched CSV ---
    if output_data:
        aie_csv.write_csv(args.output_csv, output_data, headers=new_headers)
        print(f"Enriched manifest written to: {args.output_csv}")

    # --- Summary ---
    success_count = sum(1 for r in results if r['clone_status'] == "Success")
    failed_urls = [r['url'] for r in results if r['clone_status'] == "Failed"]

    print(f"\n{'='*50}")
    print(f"📊 CLONING SUMMARY")
    print(f"{'='*50}")
    print(f"✅ Successfully processed: {success_count}/{len(tasks)} repositories")
    
    if failed_urls:
        print(f"❌ Failed to clone: {len(failed_urls)} repositories")
        for repo_url in failed_urls:
            print(f"  - {repo_url}")

if __name__ == "__main__":
    main()
