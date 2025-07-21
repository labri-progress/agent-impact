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
import subprocess
import argparse
from pathlib import Path
from typing import List, Dict, Tuple, Set
from collections import defaultdict
import git
from datetime import datetime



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


def get_main_branch_name(repo_path: str) -> str:
    """Determine the main branch name (main, master, etc.)."""
    # Try to get the default branch from remote
    remote_head = run_git_command(repo_path, ['symbolic-ref', 'refs/remotes/origin/HEAD'])
    if remote_head:
        # Extract branch name from refs/remotes/origin/branch_name
        branch_name = remote_head.split('/')[-1].strip()
        if branch_name:
            return branch_name
    
    # Fallback: check if common main branch names exist
    for branch_name in ['main', 'master', 'develop']:
        # Check if branch exists locally
        result = run_git_command(repo_path, ['show-ref', '--verify', '--quiet', f'refs/heads/{branch_name}'])
        if result is not None:  # Command succeeded
            return branch_name
        
        # Check if branch exists remotely
        result = run_git_command(repo_path, ['show-ref', '--verify', '--quiet', f'refs/remotes/origin/{branch_name}'])
        if result is not None:  # Command succeeded
            return branch_name
    
    # Final fallback: use 'main'
    return 'main'

def get_main_branch_commits(repo_path: str, main_branch: str) -> Set[str]:
    """Get all commit hashes that exist in the main branch."""
    # Try local branch first, then remote
    for branch_ref in [main_branch, f'origin/{main_branch}']:
        commits_output = run_git_command(repo_path, ['rev-list', branch_ref, '--'])
        if commits_output:
            return set(commits_output.strip().split('\n'))
    
    print(f"Warning: Could not get commits for main branch '{main_branch}'")
    return set()

def get_commit_info(repo_path: str) -> List[Dict]:
    """Get commit information from all branches in a git repository."""
    # Get the main branch name and its commits
    main_branch = get_main_branch_name(repo_path)
    main_branch_commits = get_main_branch_commits(repo_path, main_branch)
    
    print(f"Main branch detected: '{main_branch}' with {len(main_branch_commits)} commits")
    
    # First, get all commits from all branches using --all flag
    # Use --no-merges if you want to exclude merge commits, remove it if you want all commits
    log_output = run_git_command(
        repo_path,
        ['log', '--all', '--pretty=format:%H|%an|%ae|%ad|%B', '--no-merges', '--date=iso']
    )
    
    if not log_output:
        return []
    
    commits = []
    current_commit = None
    seen_hashes: Set[str] = set()  # Track commit hashes to avoid duplicates
    
    for line in log_output.split('\n'):
        if '|' in line and len(line.split('|')) >= 4:
            # New commit entry
            if current_commit and current_commit['hash'] not in seen_hashes:
                commits.append(current_commit)
                seen_hashes.add(current_commit['hash'])
            
            parts = line.split('|', 4)
            commit_hash = parts[0].strip()
            
            if not re.match(r'^[a-f0-9]{40}$', commit_hash):
                current_commit = None
                continue
            
            # Skip if we've already seen this commit
            if commit_hash in seen_hashes:
                current_commit = None
                continue
            
            # Parse the ISO date string into a datetime object
            try:
                date_obj = datetime.fromisoformat(parts[3].replace(' ', 'T', 1))
            except ValueError:
                # Fallback to string if parsing fails
                print(f'error parsing {parts[3]}, skipping commit')
                current_commit = None
                continue
            
            current_commit = {
                'hash': commit_hash,
                'author': parts[1],
                'email': parts[2],
                'date': date_obj,
                'message': parts[4] if len(parts) > 4 else '',
                'in_main_branch': commit_hash in main_branch_commits
            }
        elif current_commit:
            # Continuation of commit message
            current_commit['message'] += '\n' + line
    
    # Add the last commit if it's not a duplicate
    if current_commit and current_commit['hash'] not in seen_hashes:
        commits.append(current_commit)
    
    # Count commits in main branch
    main_branch_count = sum(1 for commit in commits if commit['in_main_branch'])
    
    print(f"Found {len(commits)} unique commits across all branches")
    print(f"Found {main_branch_count} commits in main branch '{main_branch}'")
    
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

def get_github_url(repo_path: str) -> str:
    """Get the GitHub URL for the repository, removing any access tokens."""
    # Get the remote origin URL
    remote_url = run_git_command(repo_path, ['remote', 'get-url', 'origin'])
    if not remote_url:
        return ""
    
    # Convert various Git URL formats to GitHub URL
    github_url = ""
    
    # Handle SSH format: git@github.com:user/repo.git
    if remote_url.startswith('git@github.com:'):
        repo_part = remote_url.replace('git@github.com:', '').replace('.git', '')
        github_url = f"https://github.com/{repo_part}"
    
    # Handle HTTPS format: https://github.com/user/repo.git or https://token@github.com/user/repo.git
    elif 'github.com' in remote_url:
        github_url = remote_url.replace('.git', '')
        
        # Remove access token if present (format: https://token@github.com/...)
        if '@github.com' in github_url:
            # Split on '@github.com' and reconstruct without the token
            parts = github_url.split('@github.com')
            if len(parts) == 2:
                github_url = f"https://github.com{parts[1]}"
        
        # Ensure HTTPS
        if not github_url.startswith('https://'):
            github_url = github_url.replace('http://', 'https://')
    
    return github_url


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
    commits = get_commit_info(repo_path)
    github_url = get_github_url(repo_path)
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
        if os.path.isdir(item_path) and is_git_repo(item_path):
            repos.append(item_path)
    
    return sorted(repos)


def write_csv_report(stats_list: List[Dict], output_file: str, author_patterns: List[str], branch_patterns: List[str]):
    """Write the statistics to a CSV file."""
    if not stats_list:
        print("No statistics to write.")
        return
    
    # Define CSV headers
    headers = ['repo_name', 'repo_path', 'github_url', 'authors','total_commits', 'recent_commits', 'recent_main_commits','total_ai_commits']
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
    #parser.add_argument(
    #    'patterns', 
    #    nargs='+',
    #    help='Author name/email patterns to search for (supports regex)'
    #)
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
    
    patterns = ["aider", "Claude", "Copilot", "openhands", "devin-ai-integration", "google-labs-jules", "copilot-swe-agent", "cline", "junie", "gru-agent", "cursor","gemini-code-assist", "sweep-ai", "coderabbit", "sourcery-ai","deepsource", "gpt-engineer","codegen","hello@sketch.dev","windsurf-bot","dev@fly.io", "gemini-cli", "chatgpt@chatgpt.com","chatgpt@openai.com", "chatGPT@no-reply.com"]
    branch_patterns = ["codex", "copilot", "jetbrains_junie", "cursor", "openhands","devin","gru/","claudecode","jules", "sweep", "coderabbit", "sourcery-ai", "windsurf-bot", "/ccdx/"]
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
        stats = analyze_repository(repo_path, patterns, branch_patterns)
        all_stats.append(stats)

    
    # Write results to CSV
    write_csv_report(all_stats, args.output, patterns, branch_patterns)
    
    # Print summary
    print(f"\nSummary:")
    print(f"  Repositories analyzed: {len(repos)}")
    print(f"  Author patterns: {len(patterns)}")
    print(f"  Output file: {args.output}")


if __name__ == '__main__':
    main()
