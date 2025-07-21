#!/usr/bin/env python3
"""
Git Repository Tool Configuration Analyzer

This script analyzes git repository file lists to detect which repositories
use various development tools based on their configuration files.

Usage:
    python git_config_analyzer.py <repo_lists_dir> <patterns_csv> <output_dir>

Arguments:
    repo_lists_dir: Directory containing .txt files with git repository file lists
    patterns_csv: CSV file with columns 'tool_name' and 'file_pattern'
    output_dir: Directory where output CSV files will be created
"""

import os
import sys
import csv
import re
import argparse
from pathlib import Path
from collections import defaultdict
from typing import Dict, List, Set, Tuple


def load_patterns(patterns_csv: str) -> Dict[str, List[str]]:
    """
    Load tool patterns from CSV file.

    Returns:
        Dictionary mapping tool names to lists of file patterns
    """
    patterns = defaultdict(list)

    try:
        with open(patterns_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                tool_name = row['tool_name'].strip()
                pattern = row['file_pattern'].strip()
                # Auto-escape dots and add path boundary to all patterns
                if '.' in pattern and '\\.' not in pattern:
                    pattern = pattern.replace('.', '\\.')
                if not pattern.startswith('(^|/)') and not pattern.startswith('^'):
                    pattern = '(^|/)' + pattern
                patterns[tool_name].append(pattern)
    except FileNotFoundError:
        print(f"Error: Pattern file '{patterns_csv}' not found.")
        sys.exit(1)
    except KeyError as e:
        print(f"Error: Missing column {e} in patterns CSV file.")
        sys.exit(1)

    return dict(patterns)


def search_patterns_in_file(file_path: str, patterns: List[str]) -> Dict[str, int]:
    """
    Search for patterns in a file and count matches.

    Returns:
        Dictionary mapping patterns to their match counts
    """
    pattern_counts = {pattern: 0 for pattern in patterns}

    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                line = line.strip()
                if line:  # Skip empty lines
                    for pattern in patterns:
                        # Use regex pattern matching
                        if re.search(pattern, line):
                            pattern_counts[pattern] += 1
    except Exception as e:
        print(f"Warning: Could not read file {file_path}: {e}")

    return pattern_counts


def fast_search_patterns_in_file(file_path: str, patterns: List[str]) -> Dict[str, int]:
    """
    Search for patterns in a file and count matches using a single combined regex.

    Returns:
        Dictionary mapping patterns to their match counts
    """
    pattern_counts = {pattern: 0 for pattern in patterns}

    if not patterns:
        return pattern_counts

    # Combine all patterns into a single regex with named groups
    combined_parts = []
    for i, pattern in enumerate(patterns):
        # Use group names like P0, P1, P2... to avoid issues with special characters
        combined_parts.append(f"(?P<P{i}>{pattern})")

    combined_regex = '|'.join(combined_parts)
    compiled_regex = re.compile(combined_regex)

    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                line = line.strip()
                if line:  # Skip empty lines
                    match = compiled_regex.search(line)
                    if match:
                        # Find which pattern matched
                        for i, pattern in enumerate(patterns):
                            if match.group(f'P{i}'):
                                pattern_counts[pattern] += 1
                                break  # Only count first match per line
    except Exception as e:
        print(f"Warning: Could not read file {file_path}: {e}")

    return pattern_counts


def analyze_repositories(repo_lists_dir: str, tool_patterns: Dict[str, List[str]]) -> Tuple[Dict[str, Dict[str, int]], Dict[str, Dict[str, Dict[str, int]]]]:
    """
    Analyze all repository file lists for tool usage.

    Returns:
        Tuple of (tool_summary, detailed_results)
        - tool_summary: {repo_name: {tool_name: total_matches}}
        - detailed_results: {repo_name: {tool_name: {pattern: count}}}
    """
    tool_summary = {}
    detailed_results = {}

    repo_files = list(Path(repo_lists_dir).glob('*.txt'))

    if not repo_files:
        print(f"Warning: No .txt files found in {repo_lists_dir}")
        return tool_summary, detailed_results

    print(f"Analyzing {len(repo_files)} repository file lists...")
    i = 0
    for repo_file in repo_files:
        if i % 100 == 0:
            print("#####")
            print(i)
        i = i + 1

        repo_name = repo_file.stem
        print(f"  Processing {repo_name}...")

        repo_tool_summary = {}
        repo_detailed_results = {}

        for tool_name, patterns in tool_patterns.items():
            # Search for all patterns of this tool
            pattern_counts = fast_search_patterns_in_file(
                str(repo_file), patterns)

            # Calculate total matches for this tool
            total_matches = sum(pattern_counts.values())

            if total_matches > 0:
                repo_tool_summary[tool_name] = total_matches
                repo_detailed_results[tool_name] = pattern_counts

        # Only include repos that use at least one tool
        if repo_tool_summary:
            tool_summary[repo_name] = repo_tool_summary
            detailed_results[repo_name] = repo_detailed_results

    return tool_summary, detailed_results


def write_main_summary(output_dir: str, tool_summary: Dict[str, Dict[str, int]], all_tools: List[str]):
    """Write the main summary CSV file."""
    output_file = Path(output_dir) / 'tool_usage_summary.csv'

    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)

        # Write header
        header = ['repo_name'] + all_tools
        writer.writerow(header)

        # Write data
        for repo_name in sorted(tool_summary.keys()):
            row = [repo_name]
            for tool_name in all_tools:
                count = tool_summary[repo_name].get(tool_name, 0)
                row.append(count)
            writer.writerow(row)

    print(f"Main summary written to: {output_file}")


def write_tool_details(output_dir: str, tool_name: str, detailed_results: Dict[str, Dict[str, Dict[str, int]]], patterns: List[str]):
    """Write detailed CSV file for a specific tool."""
    output_file = Path(output_dir) / f'{tool_name}_details.csv'

    # Filter repos that use this tool
    tool_repos = {repo_name: details for repo_name, details in detailed_results.items()
                  if tool_name in details}

    if not tool_repos:
        return

    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)

        # Write header
        header = ['repo_name'] + patterns
        writer.writerow(header)

        # Write data
        for repo_name in sorted(tool_repos.keys()):
            row = [repo_name]
            for pattern in patterns:
                count = tool_repos[repo_name][tool_name].get(pattern, 0)
                row.append(count)
            writer.writerow(row)

    print(f"Tool details written to: {output_file}")


def write_adoption_statistics(output_dir: str, tool_summary: Dict[str, Dict[str, int]], all_tools: List[str], total_repos: int):
    """Write adoption statistics CSV file."""
    output_file = Path(output_dir) / 'adoption_statistics.csv'

    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)

        # Write header
        writer.writerow(['metric', 'value', 'percentage'])

        # Calculate total repos using any tool
        repos_using_any_tool = len(tool_summary)
        any_tool_percentage = (repos_using_any_tool /
                               total_repos) * 100 if total_repos > 0 else 0

        # Write summary statistics
        writer.writerow(['total_repositories', total_repos, '100.0%'])
        writer.writerow(
            ['repos_using_any_tool', repos_using_any_tool, f'{any_tool_percentage:.1f}%'])
        writer.writerow(['repos_using_no_tools', total_repos -
                        repos_using_any_tool, f'{100 - any_tool_percentage:.1f}%'])
        writer.writerow([''])  # Empty row for separation

        # Write per-tool statistics
        for tool_name in all_tools:
            repos_using_tool = sum(
                1 for repo_tools in tool_summary.values() if tool_name in repo_tools)
            tool_percentage = (repos_using_tool / total_repos) * \
                100 if total_repos > 0 else 0
            writer.writerow(
                [f'{tool_name}_adoption', repos_using_tool, f'{tool_percentage:.1f}%'])

    print(f"Adoption statistics written to: {output_file}")


def main():
    parser = argparse.ArgumentParser(
        description='Analyze git repository file lists for tool configuration files.')
    parser.add_argument(
        'repo_lists_dir', help='Directory containing .txt files with git repository file lists')
    parser.add_argument(
        'patterns_csv', help='CSV file with tool_name and file_pattern columns')
    parser.add_argument(
        'output_dir', help='Directory where output CSV files will be created')

    args = parser.parse_args()

    # Validate input directory
    if not os.path.isdir(args.repo_lists_dir):
        print(
            f"Error: Repository lists directory '{args.repo_lists_dir}' does not exist.")
        sys.exit(1)

    # Load patterns
    print("Loading tool patterns...")
    tool_patterns = load_patterns(args.patterns_csv)

    if not tool_patterns:
        print("Error: No patterns loaded from CSV file.")
        sys.exit(1)

    print(f"Loaded patterns for {len(tool_patterns)} tools:")
    for tool_name, patterns in tool_patterns.items():
        print(f"  - {tool_name}: {len(patterns)} patterns")

    # Create output directory
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"Output directory: {output_dir}")

    # Count total repositories
    total_repos = len(list(Path(args.repo_lists_dir).glob('*.txt')))
    print(f"Total repositories to analyze: {total_repos}")

    # Analyze repositories
    tool_summary, detailed_results = analyze_repositories(
        args.repo_lists_dir, tool_patterns)

    if not tool_summary:
        print("No repositories found that use any of the specified tools.")
        # Still write adoption statistics showing 0% adoption
        all_tools = sorted(tool_patterns.keys())
        write_adoption_statistics(args.output_dir, {}, all_tools, total_repos)
        return

    print(f"\nFound {len(tool_summary)} repositories using at least one tool.")

    # Write main summary
    all_tools = sorted(tool_patterns.keys())
    write_main_summary(args.output_dir, tool_summary, all_tools)

    # Write detailed files for each tool
    print("\nWriting detailed files for each tool...")
    for tool_name, patterns in tool_patterns.items():
        write_tool_details(args.output_dir, tool_name,
                           detailed_results, patterns)

    # Write adoption statistics
    print("\nWriting adoption statistics...")
    write_adoption_statistics(
        args.output_dir, tool_summary, all_tools, total_repos)

    print("\nAnalysis complete!")


if __name__ == '__main__':
    main()
