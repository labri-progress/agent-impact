#!/usr/bin/env python3

import argparse
import csv
import re
import subprocess
import sys
from pathlib import Path
from datetime import datetime

def parse_args():
    parser = argparse.ArgumentParser(
        description="Check out matching files and collect Git metrics."
    )
    parser.add_argument('-r', '--repos-dir', required=True, help='Directory containing cloned repos with --no-checkout')
    parser.add_argument('-l', '--filelists-dir', required=True, help='Directory containing *_files.txt lists')
    parser.add_argument('-p', '--patterns', required=True, help='CSV with tool_name and file_pattern columns')
    parser.add_argument('-o', '--output-dir', required=True, help='Directory for all output CSVs')
    return parser.parse_args()

def load_patterns(pattern_file):
    tool_patterns = {}
    with open(pattern_file, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            tool = row['tool_name']
            pattern = row['file_pattern']
            tool_patterns.setdefault(tool, []).append(re.compile(pattern))
    return tool_patterns

def populate_index(repo_path):
    subprocess.run(['git', '-C', repo_path, 'read-tree', 'HEAD'], check=True)

def checkout_file(repo_path, relative_path):
    subprocess.run(['git', '-C', repo_path, 'checkout', '--', relative_path], check=True)

def get_added_timestamp(repo_path, relative_file):
    try:
        result = subprocess.run(
            ['git', '-C', repo_path, 'log', '--diff-filter=A', '--format=%ct', '--', relative_file],
            check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        output = result.stdout.decode().strip()
        if output:
            return int(output.splitlines()[-1])
    except subprocess.CalledProcessError:
        pass
    return None

def count_modifications(repo_path, relative_file):
    try:
        result = subprocess.run(
            ['git', '-C', repo_path, 'log', '--format=%H', '--', relative_file],
            check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        commits = result.stdout.decode().splitlines()
        return max(0, len(commits) - 1)
    except subprocess.CalledProcessError:
        return 0

def count_lines(file_path):
    try:
        with open(file_path, encoding='utf-8', errors='ignore') as f:
            return sum(1 for _ in f)
    except Exception:
        return 0

def timestamp_to_str(ts):
    if ts is None:
        return ""
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")

def main():
    args = parse_args()
    repos_dir = Path(args.repos_dir)
    filelists_dir = Path(args.filelists_dir)
    patterns_file = Path(args.patterns)
    output_dir = Path(args.output_dir)

    projects_dir = output_dir / "projects"
    tools_dir = output_dir / "tools"

    projects_dir.mkdir(parents=True, exist_ok=True)
    tools_dir.mkdir(parents=True, exist_ok=True)

    tool_patterns = load_patterns(patterns_file)

    global_summary_rows = []

    # For tool-level adoption CSVs
    tool_adoption_map = {tool: {} for tool in tool_patterns.keys()}
    i = 0
    for repo_dir in sorted(repos_dir.iterdir()):
        if not repo_dir.is_dir() or not (repo_dir / '.git').exists():
            continue

        repo_name = repo_dir.name
        filelist_path = filelists_dir / f"{repo_name}_files.txt"
        if not filelist_path.exists():
            print(f"Warning: No file list found for {repo_name}", file=sys.stderr)
            continue
        if (i % 100) == 0:
            print(f'===== {i} =========')
        i = i + 1
        print(f"Processing repo: {repo_name}")

        try:
            populate_index(repo_dir)
        except subprocess.CalledProcessError as e:
            print(f"Error populating index for {repo_name}: {e}", file=sys.stderr)
            continue

        # Load file list
        with open(filelist_path, encoding='utf-8') as f:
            all_files = [line.strip() for line in f if line.strip()]

        # Identify matches
        matches = []
        for rel_path in all_files:
            for tool, patterns in tool_patterns.items():
                for pat in patterns:
                    if pat.search(rel_path):
                        matches.append( (tool, rel_path) )
                        break  # Stop at first match for this tool

        if not matches:
            print(f"No matches in {repo_name}")
            continue

        # Prepare output for per-repo CSV
        per_repo_csv_path = projects_dir / f"{repo_name}_metrics.csv"
        with open(per_repo_csv_path, 'w', newline='', encoding='utf-8') as outcsv:
            writer = csv.writer(outcsv)
            writer.writerow(['tool_name', 'file_path', 'added_timestamp', 'lines', 'modifications'])

            repo_file_count = 0
            repo_total_lines = 0
            repo_total_mods = 0
            repo_earliest_added = None

            # For tracking earliest per-tool adoption in this repo
            per_tool_earliest = {}

            for tool, rel_path in matches:
                try:
                    checkout_file(repo_dir, rel_path)
                except subprocess.CalledProcessError as e:
                    print(f"Error checking out {rel_path} in {repo_name}: {e}", file=sys.stderr)
                    continue

                abs_path = repo_dir / rel_path
                if not abs_path.exists():
                    print(f"Checked out file missing on disk: {abs_path}", file=sys.stderr)
                    continue

                added_ts = get_added_timestamp(repo_dir, rel_path)
                n_mods = count_modifications(repo_dir, rel_path)
                n_lines = count_lines(abs_path)

                writer.writerow([tool, rel_path, timestamp_to_str(added_ts), n_lines, n_mods])

                repo_file_count += 1
                repo_total_lines += n_lines
                repo_total_mods += n_mods

                if added_ts is not None:
                    if repo_earliest_added is None or added_ts < repo_earliest_added:
                        repo_earliest_added = added_ts
                    if tool not in per_tool_earliest or added_ts < per_tool_earliest[tool]:
                        per_tool_earliest[tool] = added_ts

            # Record per-tool earliest adoption for this repo
            for tool, ts in per_tool_earliest.items():
                tool_adoption_map[tool][repo_name] = ts

        # Append to global summary
        global_summary_rows.append( [
            repo_name,
            timestamp_to_str(repo_earliest_added),
            repo_file_count,
            repo_total_lines,
            repo_total_mods
        ])

    # Write global summary CSV
    global_csv_path = output_dir / "global_summary.csv"
    with open(global_csv_path, 'w', newline='', encoding='utf-8') as globalcsv:
        writer = csv.writer(globalcsv)
        writer.writerow(['repo', 'first_file_added_timestamp', 'total_files', 'total_lines', 'total_modifications'])
        for row in global_summary_rows:
            writer.writerow(row)

    # Write per-tool adoption CSVs
    for tool, repo_map in tool_adoption_map.items():
        if not repo_map:
            continue
        tool_csv_path = tools_dir / f"{tool}_adoption.csv"
        with open(tool_csv_path, 'w', newline='', encoding='utf-8') as toolcsv:
            writer = csv.writer(toolcsv)
            writer.writerow(['repo', 'first_adoption_timestamp'])
            for repo_name, ts in sorted(repo_map.items()):
                writer.writerow([repo_name, timestamp_to_str(ts)])

    print(f"All CSVs written to {output_dir}")

if __name__ == '__main__':
    main()
