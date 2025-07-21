#!/usr/bin/env python3
"""
Git Repository Tool Configuration Analyzer (Parallel Version)

This script analyzes git repository file lists to detect which repositories
use various development tools based on their configuration files.

Supports parallel processing with optional --workers argument.
"""

import os
import sys
import csv
import re
import argparse
from pathlib import Path
from collections import defaultdict
from typing import Dict, List, Set, Tuple
from concurrent.futures import ProcessPoolExecutor, as_completed


def load_patterns(patterns_csv: str) -> Dict[str, List[str]]:
    patterns = defaultdict(list)
    try:
        with open(patterns_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                tool_name = row['tool_name'].strip()
                pattern = row['file_pattern'].strip()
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


def compile_tool_patterns(tool_patterns: Dict[str, List[str]]) -> Dict[str, Tuple[re.Pattern, List[str]]]:
    compiled = {}
    for tool_name, patterns in tool_patterns.items():
        parts = [f"(?P<P{i}>{p})" for i, p in enumerate(patterns)]
        combined_regex = re.compile("|".join(parts))
        compiled[tool_name] = (combined_regex, patterns)
    return compiled


def fast_search_patterns_in_file(file_path: str, compiled_regex: re.Pattern, patterns: List[str], use_finditer: bool = False) -> Dict[str, int]:
    pattern_counts = {pattern: 0 for pattern in patterns}
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if use_finditer:
                    for match in compiled_regex.finditer(line):
                        for i, pattern in enumerate(patterns):
                            if match.group(f'P{i}'):
                                pattern_counts[pattern] += 1
                else:
                    match = compiled_regex.search(line)
                    if match:
                        for i, pattern in enumerate(patterns):
                            if match.group(f'P{i}'):
                                pattern_counts[pattern] += 1
                                break
    except Exception as e:
        print(f"Warning: Could not read file {file_path}: {e}")
    return pattern_counts


def analyze_single_repo(repo_file: Path, compiled_tool_patterns: Dict[str, Tuple[re.Pattern, List[str]]], use_finditer: bool):
    repo_name = repo_file.stem
    repo_tool_summary = {}
    repo_detailed_results = {}
    for tool_name, (compiled_regex, patterns) in compiled_tool_patterns.items():
        pattern_counts = fast_search_patterns_in_file(
            str(repo_file), compiled_regex, patterns, use_finditer)
        total_matches = sum(pattern_counts.values())
        if total_matches > 0:
            repo_tool_summary[tool_name] = total_matches
            repo_detailed_results[tool_name] = pattern_counts
    if repo_tool_summary:
        return repo_name, repo_tool_summary, repo_detailed_results
    else:
        return None


def analyze_repositories(repo_lists_dir: str, compiled_tool_patterns: Dict[str, Tuple[re.Pattern, List[str]]], use_finditer: bool, max_workers: int = None) -> Tuple[Dict[str, Dict[str, int]], Dict[str, Dict[str, Dict[str, int]]]]:
    tool_summary = {}
    detailed_results = {}
    repo_files = list(Path(repo_lists_dir).glob('*.txt'))
    if not repo_files:
        print(f"Warning: No .txt files found in {repo_lists_dir}")
        return tool_summary, detailed_results
    print(
        f"Analyzing {len(repo_files)} repositories using parallel processing...")
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(analyze_single_repo, repo_file, compiled_tool_patterns, use_finditer): repo_file
            for repo_file in repo_files
        }
        for i, future in enumerate(as_completed(futures)):
            result = future.result()
            if result:
                repo_name, repo_tool_summary, repo_detailed_results = result
                tool_summary[repo_name] = repo_tool_summary
                detailed_results[repo_name] = repo_detailed_results
            if i % 100 == 0:
                print(f"Processed {i} repositories...")
    return tool_summary, detailed_results


def write_main_summary(output_dir: str, tool_summary: Dict[str, Dict[str, int]], all_tools: List[str]):
    output_file = Path(output_dir) / 'tool_usage_summary.csv'
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        header = ['repo_name'] + all_tools
        writer.writerow(header)
        for repo_name in sorted(tool_summary.keys()):
            row = [repo_name] + \
                [tool_summary[repo_name].get(tool, 0) for tool in all_tools]
            writer.writerow(row)
    print(f"Main summary written to: {output_file}")


def write_tool_details(output_dir: str, tool_name: str, detailed_results: Dict[str, Dict[str, Dict[str, int]]], patterns: List[str]):
    output_file = Path(output_dir) / 'tools' / f'{tool_name}_details.csv'
    tool_repos = {repo: details for repo,
                  details in detailed_results.items() if tool_name in details}
    if not tool_repos:
        return
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        header = ['repo_name'] + patterns
        writer.writerow(header)
        for repo_name in sorted(tool_repos.keys()):
            row = [repo_name] + [tool_repos[repo_name]
                                 [tool_name].get(pattern, 0) for pattern in patterns]
            writer.writerow(row)
    print(f"Tool details written to: {output_file}")


def write_adoption_statistics(output_dir: str, tool_summary: Dict[str, Dict[str, int]], all_tools: List[str], total_repos: int):
    output_file = Path(output_dir) / 'adoption_statistics.csv'
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['metric', 'value', 'percentage'])
        repos_using_any_tool = len(tool_summary)
        any_tool_pct = (repos_using_any_tool / total_repos *
                        100) if total_repos else 0
        writer.writerow(['total_repositories', total_repos, '100.0%'])
        writer.writerow(
            ['repos_using_any_tool', repos_using_any_tool, f'{any_tool_pct:.1f}%'])
        writer.writerow(['repos_using_no_tools', total_repos -
                        repos_using_any_tool, f'{100 - any_tool_pct:.1f}%'])
        writer.writerow([])
        for tool_name in all_tools:
            count = sum(1 for repo in tool_summary.values()
                        if tool_name in repo)
            pct = (count / total_repos * 100) if total_repos else 0
            writer.writerow([f'{tool_name}_adoption', count, f'{pct:.1f}%'])
    print(f"Adoption statistics written to: {output_file}")


def main():
    parser = argparse.ArgumentParser(
        description='Analyze git repositories for tool config files.')
    parser.add_argument(
        'repo_lists_dir', help='Directory of .txt repo file lists')
    parser.add_argument(
        'patterns_csv', help='CSV with tool_name and file_pattern')
    parser.add_argument(
        'output_dir', help='Directory to store CSV output files')
    parser.add_argument('--use-finditer', action='store_true',
                        help='Use re.finditer (match multiple patterns per line)')
    parser.add_argument('--workers', type=int, default=10,
                        help='Number of parallel worker processes')
    args = parser.parse_args()

    if not os.path.isdir(args.repo_lists_dir):
        print(f"Error: Directory '{args.repo_lists_dir}' does not exist.")
        sys.exit(1)

    print("Loading tool patterns...")
    tool_patterns = load_patterns(args.patterns_csv)
    if not tool_patterns:
        print("No patterns loaded.")
        sys.exit(1)

    compiled_tool_patterns = compile_tool_patterns(tool_patterns)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    tool_dir = Path(args.output_dir) / 'tools'
    tool_dir.mkdir(parents=True, exist_ok=True)

    total_repos = len(list(Path(args.repo_lists_dir).glob('*.txt')))
    print(f"Total repositories to analyze: {total_repos}")

    tool_summary, detailed_results = analyze_repositories(
        args.repo_lists_dir,
        compiled_tool_patterns,
        use_finditer=args.use_finditer,
        max_workers=args.workers
    )

    if not tool_summary:
        print("No tools detected in any repositories.")
        write_adoption_statistics(output_dir, {}, list(
            tool_patterns.keys()), total_repos)
        return

    all_tools = sorted(tool_patterns.keys())
    write_main_summary(output_dir, tool_summary, all_tools)
    print("\nWriting detailed tool reports...")
    for tool_name, patterns in tool_patterns.items():
        write_tool_details(output_dir, tool_name, detailed_results, patterns)
    print("\nWriting adoption statistics...")
    write_adoption_statistics(output_dir, tool_summary, all_tools, total_repos)
    print("\nAnalysis complete!")


if __name__ == '__main__':
    main()
