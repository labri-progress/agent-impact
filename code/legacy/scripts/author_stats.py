#!/usr/bin/env python3
"""
Git Repository Statistics Analyzer

This script analyzes git repositories to compute commit statistics by author patterns.
It counts commits where authors match specified patterns, distinguishing between
primary authors and co-authors.
"""

import os
import re
import csv
import subprocess
import argparse
from pathlib import Path
from typing import List, Dict, Tuple
from collections import defaultdict


def run_git_command(repo_path: str, command: List[str]) -> str:
    """Run a git command in the specified repository."""
    try:
        result = subprocess.run(
            ['git'] + command,
            cwd=repo_path,
            capture_output=True,
            text=True,
            check=True
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        print(f"Error running git command in {repo_path}: {e}")
        return ""


def is_git_repo(path: str) -> bool:
    """Check if a directory is a git repository."""
    return os.path.isdir(os.path.join(path, '.git'))


def get_commit_info(repo_path: str) -> List[Dict]:
    """Get commit information from a git repository."""
    # Get commit log with author and message
    log_output = run_git_command(
        repo_path, 
        ['log', '--pretty=format:%H|%an|%ae|%B', '--no-merges']
    )
    
    if not log_output:
        return []
    
    commits = []
    current_commit = None
    
    for line in log_output.split('\n'):
        if '|' in line and len(line.split('|')) >= 3:
            # New commit entry
            if current_commit:
                commits.append(current_commit)
            
            parts = line.split('|', 3)
            current_commit = {
                'hash': parts[0],
                'author': parts[1],
                'email': parts[2],
                'message': parts[3] if len(parts) > 3 else ''
            }
        elif current_commit:
            # Continuation of commit message
            current_commit['message'] += '\n' + line
    
    # Add the last commit
    if current_commit:
        commits.append(current_commit)
    
    return commits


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


def analyze_repository(repo_path: str, author_patterns: List[str]) -> Dict:
    """Analyze a single repository for commit statistics."""
    repo_name = os.path.basename(repo_path)
    commits = get_commit_info(repo_path)
    
    stats = {
        'repo_name': repo_name,
        'repo_path': repo_path,
        'total_commits': len(commits)
    }
    
    # Initialize counters for each pattern
    for pattern in author_patterns:
        stats[f'{pattern}_total_count'] = 0
    
    # Analyze each commit
    for commit in commits:
        author_name = commit['author']
        author_email = commit['email']
        coauthors = extract_coauthors(commit['message'])
        
        # Check if primary author matches any pattern
        for pattern in author_patterns:
            if (matches_pattern(author_name, pattern) or 
                matches_pattern(author_email, pattern)):
                stats[f'{pattern}_total_count'] += 1
        
        # Check if any co-author matches any pattern
        for coauthor_name, coauthor_email in coauthors:
            for pattern in author_patterns:
                if (matches_pattern(coauthor_name, pattern) or 
                    matches_pattern(coauthor_email, pattern)):
                    stats[f'{pattern}_total_count'] += 1
    
    return stats


def find_git_repositories(directory: str) -> List[str]:
    """Find all git repositories in the given directory."""
    repos = []
    
    for item in os.listdir(directory):
        item_path = os.path.join(directory, item)
        if os.path.isdir(item_path) and is_git_repo(item_path):
            repos.append(item_path)
    
    return sorted(repos)


def write_csv_report(stats_list: List[Dict], output_file: str, author_patterns: List[str]):
    """Write the statistics to a CSV file."""
    if not stats_list:
        print("No statistics to write.")
        return
    
    # Define CSV headers
    headers = ['repo_name', 'repo_path', 'total_commits']
    for pattern in author_patterns:
        headers.extend([
            f'{pattern}_author_count',
            f'{pattern}_coauthor_count', 
            f'{pattern}_total_count'
        ])
    
    with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=headers)
        writer.writeheader()
        writer.writerows(stats_list)
    
    print(f"Statistics written to: {output_file}")


def main():
    parser = argparse.ArgumentParser(
        description='Analyze git repositories for commit statistics by author patterns'
    )
    parser.add_argument(
        'directory', 
        help='Directory containing git repositories'
    )
    parser.add_argument(
        'patterns', 
        nargs='+',
        help='Author name/email patterns to search for (supports regex)'
    )
    parser.add_argument(
        '-o', '--output', 
        default='git_stats.csv',
        help='Output CSV file (default: git_stats.csv)'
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
    
    # Analyze repositories
    print(f"\nAnalyzing repositories with patterns: {args.patterns}")
    all_stats = []
    
    for repo_path in repos:
        print(f"Processing: {os.path.basename(repo_path)}...")
        stats = analyze_repository(repo_path, args.patterns)
        all_stats.append(stats)
    
    # Write results to CSV
    write_csv_report(all_stats, args.output, args.patterns)
    
    # Print summary
    print(f"\nSummary:")
    print(f"  Repositories analyzed: {len(repos)}")
    print(f"  Author patterns: {len(args.patterns)}")
    print(f"  Output file: {args.output}")


if __name__ == '__main__':
    main()
