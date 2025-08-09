#!/usr/bin/env python3
"""
Analyzes the results of a 'big_task.py' run to identify failed repositories
that can be retried.

This script scans a directory of JSON result files, classifies failures as
recoverable or unrecoverable, and generates a new CSV file containing the URLs
of the repositories that should be processed again.

For recoverable failures, it also deletes the failed JSON state file, allowing
the main pipeline to re-process it cleanly.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from aie.io import csv as aie_csv
from aie.api.github import get_repo_name_from_url

# --- Configuration ---

# Substrings that indicate a failure is permanent and should not be retried.
# This is case-insensitive.
UNRECOVERABLE_ERROR_SUBSTRINGS = [
    "invalid github url",
    "repository not found",
    "not found",
    "disabled",
    "empty repository"
]


def main():
    parser = argparse.ArgumentParser(
        description="Analyze failed pipeline runs and generate a list of repositories to retry."
    )
    parser.add_argument("input_csv", help="The original input CSV file that was fed to the main pipeline.")
    parser.add_argument("results_dir", help="The directory containing the JSON result files from the pipeline run (e.g., output/big_task/repo_results).")
    parser.add_argument("output_csv", help="Path to write the new CSV file containing URLs to be retried.")
    parser.add_argument("--url-column", default="github_url", help="Name of the column with repo URLs in the input CSV.")
    args = parser.parse_args()

    results_dir = Path(args.results_dir)
    if not results_dir.is_dir():
        print(f"Error: Results directory not found at '{args.results_dir}'", file=sys.stderr)
        sys.exit(1)

    try:
        all_urls = aie_csv.read_csv_column_named(args.input_csv, args.url_column)
    except FileNotFoundError:
        print(f"Error: Input CSV not found at '{args.input_csv}'", file=sys.stderr)
        sys.exit(1)

    print(f"Analyzing {len(all_urls)} total repositories from '{args.input_csv}'...")

    recoverable_urls = []
    unrecoverable_count = 0
    success_count = 0

    for url in all_urls:
        repo_name = get_repo_name_from_url(url)
        if not repo_name:
            print(f"Warning: Could not derive a valid name from URL, skipping: {url}")
            continue

        result_file = results_dir / f"{repo_name}.json"

        if not result_file.exists():
            # If the result file doesn't even exist, it's a recoverable failure.
            print(f"  [RECOVERABLE] No result file for {url}. Adding to retry list.")
            recoverable_urls.append(url)
            continue

        try:
            with open(result_file, 'r', encoding='utf-8') as f:
                result_data = json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            print(f"  [RECOVERABLE] Corrupted result file for {url}: {e}. Deleting and adding to retry list.")
            os.remove(result_file)
            recoverable_urls.append(url)
            continue

        status = result_data.get("status", "Failed")

        if status.startswith("Success"):
            success_count += 1
            continue

        # If we reach here, the status is a failure.
        error_message = result_data.get("data", {}).get("error", "").lower()

        is_unrecoverable = any(sub in error_message for sub in UNRECOVERABLE_ERROR_SUBSTRINGS)

        if is_unrecoverable:
            print(f"  [UNRECOVERABLE] Skipping {url}. Reason: {error_message[:100]}")
            unrecoverable_count += 1
        else:
            print(f"  [RECOVERABLE] Failure for {url}. Deleting state and adding to retry list. Reason: {error_message[:100]}")
            try:
                os.remove(result_file)
                recoverable_urls.append(url)
            except OSError as e:
                print(f"    - Warning: Could not delete state file {result_file}: {e}", file=sys.stderr)

    print("\n--- Analysis Complete ---")
    print(f"  - Succeeded: {success_count}")
    print(f"  - Unrecoverable Failures: {unrecoverable_count}")
    print(f"  - Recoverable Failures: {len(recoverable_urls)}")

    if recoverable_urls:
        output_data = [{"github_url": url} for url in recoverable_urls]
        aie_csv.write_csv(args.output_csv, output_data, headers=["github_url"])
        print(f"\n✅ Wrote {len(recoverable_urls)} URLs to retry to '{args.output_csv}'")
    else:
        print("\n✅ No recoverable failures found. No retry file generated.")
        # Create an empty file to signal to the pipeline that no retries are needed.
        Path(args.output_csv).touch()


if __name__ == "__main__":
    main()
