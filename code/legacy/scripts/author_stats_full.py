#!/usr/bin/env python3
"""
Git Repository Statistics Analyzer

This script analyzes git repositories to compute commit statistics by author patterns.
It counts commits where authors match specified patterns, distinguishing between
primary authors and co-authors. Includes all commits from all branches.
"""

import os
import re
import csv
import argparse
from typing import List, Dict, Tuple
from collections import defaultdict
import git
from aie.git.repository import GitRepository


def extract_coauthors(commit_message: str) -> List[Tuple[str, str]]:
    """Extract co-authors from commit message."""
    coauthors = []
    # Look for "Co-authored-by: Name <email>" pattern
    coauthor_pattern = r'Co-authored-by:\s*([^<]+)<([^>]+)>'
    matches = re.finditer(coauthor_pattern, commit_message, re.IGNORECASE)

    for match in matches:
        name = match.group(1).strip()
        email = match.group(2).strip()
        coauthors.append((name, email))

    return coauthors


def matches_pattern(text: str, pattern: str) -> bool:
    """Check if text matches the given pattern (case-insensitive)."""
    try:
        return bool(re.search(pattern, text, re.IGNORECASE))
    except re.error:
        # If pattern is invalid regex, do simple substring match
        return pattern.lower() in text.lower()


def analyze_branches(repo_path, stats, branch_patterns):
    repo_name = os.path.basename(repo_path.rstrip('/'))
    print(f"\n🔍 Processing branches for repo: {repo_name}")

    try:
        repo = git.Repo(repo_path)
    except git.exc.InvalidGitRepositoryError:
        print(f"⚠️ Skipping: {repo_name} is not a valid Git repo.")
        return

    # Optional: fetch latest from remote
    try:
        repo.remotes.origin.fetch()
    except Exception:
        pass  # Ignore if no remote or offline

    # Gather all branches (local and remote)
    branches = []
    for ref in repo.references:
        if isinstance(ref, git.Head):
            branches.append(('local', ref.name))
        elif isinstance(ref, git.RemoteReference):
            branches.append(('remote', ref.name))
    stats['b_all'] = 0
    for pattern in branch_patterns:
        stats["b_" + pattern] = 0

    for branch_type, full_branch_name in branches:

        for pattern in branch_patterns:
            if pattern in full_branch_name:
                stats["b_" + pattern] += 1
                stats['b_all'] += 1

    print(f"✅ Finished: {repo_name}")
    return stats


def analyze_repository(repo_path: str, author_patterns: List[str], branch_patterns: List[str]) -> Dict:
    """Analyze a single repository for commit statistics."""
    repo_name = os.path.basename(repo_path)
    repo = GitRepository(repo_path)
    commits = repo.get_commit_info()
    github_url = repo.get_github_url()
    print(f"\n🔍 Processing commits for repo: {repo_name}")

    recent_commits = list(filter(lambda c: c['date'].year >= 2025, commits))
    main_recents = list(filter(lambda c: c['in_main_branch'], recent_commits))

    stats = {
        'repo_name': repo_name,
        'repo_path': repo_path,
        'github_url': github_url,
        'authors': len(set(commit['author'] for commit in commits)),
        'total_commits': len(commits),
        'recent_commits': len(recent_commits),
        'recent_main_commits': len(main_recents),
        'total_ai_commits': 0,
    }

    # Initialize counters for each pattern
    for pattern in author_patterns:
        stats[f'{pattern}_count'] = 0

    # Analyze each commit
    for commit in commits:
        author_name = commit['author']
        author_email = commit['email']
        coauthors = extract_coauthors(commit['message'])

        # Check if primary author matches any pattern
        for pattern in author_patterns:
            if (matches_pattern(author_name, pattern) or
                    matches_pattern(author_email, pattern)):
                stats[f'{pattern}_count'] += 1
                stats['total_ai_commits'] += 1

        # Check if any co-author matches any pattern
        for coauthor_name, coauthor_email in coauthors:
            for pattern in author_patterns:
                if (matches_pattern(coauthor_name, pattern) or
                        matches_pattern(coauthor_email, pattern)):
                    stats[f'{pattern}_count'] += 1
                    stats['total_ai_commits'] += 1
    stats = analyze_branches(repo_path, stats, branch_patterns)
    return stats


def find_git_repositories(directory: str) -> List[str]:
    """Find all git repositories in the given directory."""
    repos = []

    for item in os.listdir(directory):
        item_path = os.path.join(directory, item)
        if os.path.isdir(item_path) and os.path.isdir(os.path.join(item_path, '.git')):
            repos.append(item_path)

    return sorted(repos)


def write_csv_report(stats_list: List[Dict], output_file: str, author_patterns: List[str], branch_patterns: List[str]):
    """Write the statistics to a CSV file."""
    if not stats_list:
        print("No statistics to write.")
        return

    # Define CSV headers
    headers = ['repo_name', 'repo_path', 'github_url', 'authors', 'total_commits',
               'recent_commits', 'recent_main_commits', 'total_ai_commits']
    for pattern in author_patterns:
        headers.extend([
            f'{pattern}_count'
        ])
    headers.extend(['b_all'])
    for pattern in branch_patterns:
        headers.extend([
            f'b_{pattern}'
        ])

    with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=headers)
        writer.writeheader()
        writer.writerows(stats_list)

    print(f"Statistics written to: {output_file}")


def main():
    parser = argparse.ArgumentParser(
        description='Analyze git repositories for commit statistics by author patterns (includes all branches)'
    )
    parser.add_argument(
        'directory',
        help='Directory containing git repositories'
    )
    parser.add_argument(
        '-o', '--output',
        default='git_stats.csv',
        help='Output CSV file (default: git_stats.csv)'
    )
    parser.add_argument(
        '--include-merges',
        action='store_true',
        help='Include merge commits in analysis (default: exclude merge commits)'
    )

    args = parser.parse_args()

    # Validate directory
    if not os.path.isdir(args.directory):
        print(f"Error: Directory '{args.directory}' does not exist.")
        return

    # Find git repositories
    print(f"Searching for git repositories in: {args.directory}")
    repos = find_git_repositories(args.directory)

    if not repos:
        print("No git repositories found in the specified directory.")
        return

    print(f"Found {len(repos)} git repositories:")
    for repo in repos:
        print(f"  - {os.path.basename(repo)}")

    patterns = ["aider", "Claude", "Copilot", "openhands", "devin-ai-integration", "google-labs-jules", "copilot-swe-agent", "cline", "junie", "gru-agent", "cursor", "gemini-code-assist", "sweep-ai",
                "coderabbit", "sourcery-ai", "deepsource", "gpt-engineer", "codegen", "hello@sketch.dev", "windsurf-bot", "dev@fly.io", "gemini-cli", "chatgpt@chatgpt.com", "chatgpt@openai.com", "chatGPT@no-reply.com"]
    branch_patterns = ["codex", "copilot", "jetbrains_junie", "cursor", "openhands", "devin",
                       "gru/", "claudecode", "jules", "sweep", "coderabbit", "sourcery-ai", "windsurf-bot", "/ccdx/"]
    # Analyze repositories
    print(f"\nAnalyzing repositories with patterns: {patterns}")
    print(f"Including commits from all branches...")
    if args.include_merges:
        print("Including merge commits in analysis")
    else:
        print("Excluding merge commits from analysis")

    all_stats = []

    for repo_path in repos:
        print(f"Processing: {os.path.basename(repo_path)}...")
        try:
            stats = analyze_repository(repo_path, patterns, branch_patterns)
            all_stats.append(stats)
        except ValueError as e:
            print(f"Skipping {os.path.basename(repo_path)}: {e}")

    # Write results to CSV
    write_csv_report(all_stats, args.output, patterns, branch_patterns)

    # Print summary
    print(f"\nSummary:")
    print(f"  Repositories analyzed: {len(all_stats)}")
    print(f"  Author patterns: {len(patterns)}")
    print(f"  Output file: {args.output}")


if __name__ == '__main__':
    main()
