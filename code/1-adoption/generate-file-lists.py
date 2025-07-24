#!/usr/bin/env python3
"""
Generates file lists for GitHub repositories from a CSV file.

This script uses an "API-first, clone-as-fallback" strategy:
1. It first attempts to get the file list using the GitHub API, which is very fast.
2. If the API fails because the repository is too large, it automatically
   falls back to performing a temporary shallow clone to generate the file list.
"""
import argparse
import os
import sys
import time
import random
from urllib.parse import urlparse
from datetime import datetime

from aie.api.github import GitHubAPI, RepositoryTooLargeError
from aie.io import csv
from aie.utils import cloning, parallel

# --- CONFIGURATION ---
# Add your GitHub Personal Access Tokens here. Using multiple tokens
# helps to distribute the API load and avoid rate limiting.
GITHUB_TOKENS = [
    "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",
    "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",
    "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"
    # Add more tokens if you have them
]


def parse_github_url(url: str):
    """Extracts owner and repo from a GitHub URL."""
    parsed = urlparse(url)
    if "github.com" not in parsed.netloc:
        return None, None

    path_parts = parsed.path.strip('/').split('/')
    if len(path_parts) < 2:
        return None, None

    owner = path_parts[0]
    repo = path_parts[1].replace('.git', '')
    return owner, repo


def write_file_list(output_dir: str, owner: str, repo: str, file_list: list) -> str:
    """Writes the list of files to a text file."""
    file_name = f"{owner}-{repo}_files.txt"
    file_path = os.path.join(output_dir, file_name)
    try:
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(file_list))
        return file_path
    except IOError as e:
        print(
            f"Error writing file list for {owner}/{repo}: {e}", file=sys.stderr)
        return None


def get_file_list_worker(task: dict):
    """
    Worker function to get a file list for a single repository.
    Implements the API-first, clone-as-fallback strategy.
    """
    repo_url = task.get("url")
    api_client = task.get("api_client")
    output_dir = task.get("output_dir")
    force = task.get("force", False)

    owner, repo = parse_github_url(repo_url)
    if not owner or not repo:
        return {"url": repo_url, "status": "Failed", "reason": "Invalid GitHub URL", "file_count": 0, "file_path": ""}

    # Check if file list already exists
    file_name = f"{owner}-{repo}_files.txt"
    file_path = os.path.join(output_dir, file_name)
    if not force and os.path.exists(file_path):
        return {"url": repo_url, "status": "Skipped", "reason": "File list already exists", "file_count": 0, "file_path": file_path}

    # Default result for failures
    result = {"url": repo_url, "file_count": 0, "file_path": ""}

    try:
        # 1. Attempt to get file list via API
        file_list = api_client.get_file_list_by_api(owner, repo)
        saved_path = write_file_list(output_dir, owner, repo, file_list)

        print(
            f"✅ Successfully retrieved file list for {owner}/{repo} via API.")
        result.update({"status": "Success (API)", "reason": "",
                      "file_count": len(file_list), "file_path": saved_path})
        time.sleep(random.uniform(0.1, 0.3))  # Proactive delay

    except RepositoryTooLargeError as e:
        # 2. If repo is too large, fall back to shallow clone
        print(f"⚠️  {e}. Falling back to shallow clone...")
        clone_token = api_client.token_pool.tokens[0]
        file_list = cloning.get_file_list_by_clone(repo_url, token=clone_token)

        if file_list is not None:
            saved_path = write_file_list(output_dir, owner, repo, file_list)
            result.update({"status": "Success (Clone Fallback)", "reason": "Repo too large for API",
                          "file_count": len(file_list), "file_path": saved_path})
        else:
            result.update({"status": "Failed (Clone)",
                          "reason": "Fallback clone also failed"})

    except TimeoutError:
        print(f"❌ Timeout processing {owner}/{repo}", file=sys.stderr)
        result.update({"status": "Failed (Timeout)",
                      "reason": "Task timed out"})

    except Exception as e:
        # 3. Handle other errors
        print(
            f"❌ Failed to get file list for {owner}/{repo}: {e}", file=sys.stderr)
        result.update({"status": "Failed", "reason": str(e)})

    return result


def print_rate_limit_status(api_client: GitHubAPI):
    """Prints the current rate limit status for all tokens in the pool."""
    print("\n📊 Rate Limit Status:")
    for token, limits in api_client.token_pool.rate_limits.items():
        token_short = f"{token[:8]}...{token[-4:]}"
        remaining = limits.get('remaining', 'N/A')
        reset_time = datetime.fromtimestamp(limits.get('reset_time', 0))
        print(
            f"  - Token {token_short}: {remaining} requests remaining (resets at {reset_time.strftime('%H:%M:%S')})")
    print("")


def main():
    parser = argparse.ArgumentParser(
        description="Generate file lists for GitHub repositories using an API-first, clone-fallback strategy.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "csv_file", help="Path to a CSV file with repository URLs.")
    parser.add_argument("-d", "--output_dir", default="file_lists",
                        help="Directory to save the file list .txt files (default: file_lists).")
    parser.add_argument("-c", "--url_column", default="url",
                        help="Name of the column with repo URLs.")
    parser.add_argument("-o", "--output_csv", default="file_list_results.csv",
                        help="Path to write the summary CSV file.")
    parser.add_argument("-w", "--max-workers", type=int,
                        default=20, help="Number of parallel threads.")
    parser.add_argument("--force", action='store_true',
                        help="Force regeneration of file lists that already exist.")
    parser.add_argument("--task-timeout", type=int, default=600,
                        help="Timeout in seconds for a single repository task (default: 600).")

    args = parser.parse_args()

    # --- Validate Tokens & Create Output Dir ---
    if not GITHUB_TOKENS or all("ghp_" not in token for token in GITHUB_TOKENS):
        print("Error: Please add your GitHub Personal Access Tokens to the GITHUB_TOKENS list in this script.", file=sys.stderr)
        sys.exit(1)

    os.makedirs(args.output_dir, exist_ok=True)
    print(
        f"Using {len(GITHUB_TOKENS)} GitHub tokens. File lists will be saved in '{args.output_dir}'.")

    # --- Initialize API Client ---
    api_client = GitHubAPI(tokens=GITHUB_TOKENS)
    print_rate_limit_status(api_client)

    # --- Read URLs ---
    try:
        repo_urls = csv.read_csv_column_named(args.csv_file, args.url_column)
    except FileNotFoundError:
        print(
            f"Error: The file '{args.csv_file}' was not found.", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        print(f"Error reading CSV: {e}", file=sys.stderr)
        sys.exit(1)

    # --- Prepare Tasks ---
    tasks = [
        {"url": url, "api_client": api_client,
            "output_dir": args.output_dir, "force": args.force}
        for url in repo_urls if url and url.startswith("http")
    ]

    if not tasks:
        print("No valid repository URLs found to process.")
        return

    # --- Execute in Parallel ---
    print(
        f"Found {len(tasks)} repositories. Starting file list generation with {args.max_workers} workers (timeout: {args.task_timeout}s per task)...")
    results = parallel.run_parallel(
        get_file_list_worker, tasks, max_workers=args.max_workers, timeout=args.task_timeout)

    # --- Write Results & Final Status ---
    if results:
        print("\nSorting results...")
        results = sorted(results, key=lambda x: x['file_count'], reverse=True)
        print(f"\nWriting summary to {args.output_csv}...")
        headers = ["url", "status", "reason", "file_count", "file_path"]
        csv.write_csv(args.output_csv, results, headers=headers)
        print("Done.")

    print_rate_limit_status(api_client)


if __name__ == "__main__":
    main()
