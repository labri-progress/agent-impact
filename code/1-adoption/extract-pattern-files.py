#!/usr/bin/env python3

import argparse
import csv
import os
import re
import subprocess
import sys
from pathlib import Path
from shutil import copy2


def parse_patterns(patterns_csv_path):
    """Read the CSV and return a dict: tool_name -> list of compiled regexes"""
    patterns = {}
    with open(patterns_csv_path, newline='', encoding='utf-8') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            tool = row['tool_name']
            pat = row['file_pattern']
            try:
                regex = re.compile(pat)
            except re.error as e:
                print(
                    f"Error compiling regex for tool {tool}: {pat}: {e}", file=sys.stderr)
                continue
            patterns.setdefault(tool, []).append(regex)
    return patterns


def encode_path(path):
    """
    Make a file-system-safe encoding of a relative path.
    Example: "src/foo/bar.txt" -> "src_foo_bar.txt"
    """
    return re.sub(r'[^A-Za-z0-9._-]', '_', path)


def checkout_file(repo_path, relative_file):
    """Run git checkout -- <file> in repo_path"""
    try:
        subprocess.run(['git', '-C', repo_path, 'checkout', '--', relative_file],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as e:
        print(
            f"Error checking out {relative_file} in {repo_path}: {e.stderr.decode()}", file=sys.stderr)


def populate_index(repo_path):
    """Make sure the index knows about HEAD so we can checkout paths."""
    try:
        subprocess.run(['git', '-C', repo_path, 'read-tree', 'HEAD'],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as e:
        print(
            f"Error populating index in {repo_path}: {e.stderr.decode()}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(
        description="Extract matching files from partial Git clones.")
    parser.add_argument("-r", "--repos-dir", required=True,
                        help="Directory with --no-checkout git clones")
    parser.add_argument("-l", "--filelists-dir", required=True,
                        help="Directory with *_files.txt lists")
    parser.add_argument("-p", "--patterns-csv", required=True,
                        help="CSV with columns: tool_name,file_pattern")
    parser.add_argument("-o", "--output-dir", required=True,
                        help="Output base directory for extracted files")

    args = parser.parse_args()

    repos_dir = Path(args.repos_dir)
    filelists_dir = Path(args.filelists_dir)
    output_dir = Path(args.output_dir)
    patterns_csv = Path(args.patterns_csv)

    patterns = parse_patterns(patterns_csv)

    if not patterns:
        print("No valid patterns found in CSV. Exiting.", file=sys.stderr)
        sys.exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)

    # Make per-tool output directories
    tool_output_dirs = {}
    for tool in patterns.keys():
        tool_dir = output_dir / tool
        tool_dir.mkdir(parents=True, exist_ok=True)
        tool_output_dirs[tool] = tool_dir

    i = 0
    # Iterate over repos
    for repo_dir in repos_dir.iterdir():
        if (i % 100) == 0:
            print(f"======= {i} ==========")
        i = i + 1
        print(repo_dir)
        if not repo_dir.is_dir():
            continue
        repo_name = repo_dir.name
        filelist_path = filelists_dir / f"{repo_name}_files.txt"
        if not filelist_path.exists():
            print(
                f"Warning: No file list found for {repo_name}", file=sys.stderr)
            continue
        # NEW: make sure index knows about HEAD
        populate_index(repo_dir)

        with filelist_path.open(encoding='utf-8') as f:
            for line in f:
                relative_file = line.strip()
                if not relative_file:
                    continue

                matched_tools = []
                for tool, regex_list in patterns.items():
                    for regex in regex_list:
                        if regex.search(relative_file):
                            matched_tools.append(tool)
                            break  # Stop at first match for this tool

                if not matched_tools:
                    continue

                # Checkout the file in place
                checkout_file(repo_dir, relative_file)

                # Source path
                abs_src_file = repo_dir / relative_file
                if not abs_src_file.is_file():
                    print(
                        f"Warning: Could not checkout or find file {relative_file} in {repo_name}", file=sys.stderr)
                    continue

                # Copy to each matched tool's output dir
                for tool in matched_tools:
                    encoded_name = f"{repo_name}__{encode_path(relative_file)}"
                    dest_file = tool_output_dirs[tool] / encoded_name
                    dest_file.parent.mkdir(parents=True, exist_ok=True)
                    copy2(abs_src_file, dest_file)


if __name__ == "__main__":
    main()
