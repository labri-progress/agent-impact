#!/usr/bin/env python3
"""
Script to partial clone GitHub repositories from a CSV file.
Usage: python partial-clone-repos.py <csv_file> <output_directory>

This script leverages the central cloning utility in `aie.utils.cloning`.
"""

import argparse
import os
import sys
from urllib.parse import urlparse

from aie.io import csv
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
        return {"url": url, "status": "Failed", "message": "Could not determine repo name"}

    clone_path = os.path.join(output_dir, repo_name)

    # Use the centralized cloning function
    success = cloning.clone_repo(
        url,
        clone_path,
        token=token,
        partial=True,      # Specify partial clone
        no_checkout=True   # Specify no checkout
    )
    
    status = "Success" if success else "Failed"
    message = ""
    if success:
        # The function returns True if the repo already exists, check for that.
        if os.path.exists(clone_path):
             message = f"Repository already exists at {clone_path}"
        else:
             message = f"Cloned to {clone_path}"
    else:
        message = "Cloning process failed"


    return {"url": url, "status": status, "message": message}


def main():
    parser = argparse.ArgumentParser(
        description="Partial clone GitHub repositories from a CSV file (metadata only)"
    )
    parser.add_argument('csv_file', help='Path to CSV file containing GitHub URLs')
    parser.add_argument('output_dir', help='Directory where repositories will be cloned')
    parser.add_argument('--workers', '-j', type=int, default=10, help='Number of parallel workers (default: 10)')
    parser.add_argument('--token', default=os.getenv("GITHUB_TOKEN"), help="GitHub PAT (or GITHUB_TOKEN env var).")
    parser.add_argument('--url_column', default="url", help="Name of the column with repo URLs.")
    parser.add_argument('--dry-run', action='store_true', help='Show what would be cloned without actually cloning')
    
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
        urls = csv.read_csv_column_named(args.csv_file, args.url_column)
    except FileNotFoundError:
        print(f"❌ CSV file '{args.csv_file}' not found", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        print(f"❌ Error reading CSV: {e}", file=sys.stderr)
        sys.exit(1)

    tasks = [
        {"url": url, "output_dir": args.output_dir, "token": args.token}
        for url in urls if url and url.startswith("http")
    ]

    if not tasks:
        print("❌ No valid GitHub URLs found in the CSV file")
        sys.exit(1)
    
    print(f"📋 Found {len(tasks)} repository URLs to process.")
    
    if args.dry_run:
        print("\n🔍 DRY RUN - Would attempt to clone:")
        for task in tasks:
            repo_name = get_repo_name_from_url(task['url'])
            print(f"  - {repo_name} from {task['url']}")
        return
    
    # --- Execution ---
    print(f"\n🚀 Starting parallel cloning with {args.workers} workers...")
    results = parallel.run_parallel(clone_worker, tasks, max_workers=args.workers)
    
    # --- Summary ---
    success_count = sum(1 for r in results if r['status'] == "Success")
    failed_repos = [r['url'] for r in results if r['status'] == "Failed"]

    print(f"\n{'='*50}")
    print(f"📊 SUMMARY")
    print(f"{'='*50}")
    print(f"✅ Successfully processed: {success_count}/{len(tasks)} repositories")
    
    if failed_repos:
        print(f"❌ Failed to clone: {len(failed_repos)} repositories")
        for repo_url in failed_repos:
            print(f"  - {repo_url}")

if __name__ == "__main__":
    main()
