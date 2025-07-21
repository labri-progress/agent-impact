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
    remote_head = run_git_command(
        repo_path, ['symbolic-ref', 'refs/remotes/origin/HEAD'])
    if remote_head:
        # Extract branch name from refs/remotes/origin/branch_name
        branch_name = remote_head.split('/')[-1].strip()
        if branch_name:
            return branch_name

    # Fallback: check if common main branch names exist
    for branch_name in ['main', 'master', 'develop']:
        # Check if branch exists locally
        result = run_git_command(
            repo_path, ['show-ref', '--verify', '--quiet', f'refs/heads/{branch_name}'])
        if result is not None:  # Command succeeded
            return branch_name

        # Check if branch exists remotely
        result = run_git_command(repo_path, [
                                 'show-ref', '--verify', '--quiet', f'refs/remotes/origin/{branch_name}'])
        if result is not None:  # Command succeeded
            return branch_name

    # Final fallback: use 'main'
    return 'main'


def get_main_branch_commits(repo_path: str, main_branch: str) -> Set[str]:
    """Get all commit hashes that exist in the main branch."""
    # Try local branch first, then remote
    for branch_ref in [main_branch, f'origin/{main_branch}']:
        commits_output = run_git_command(
            repo_path, ['rev-list', branch_ref, '--'])
        if commits_output:
            return set(commits_output.strip().split('\n'))

    print(f"Warning: Could not get commits for main branch '{main_branch}'")
    return set()


def get_commit_info(repo_path: str) -> List[Dict]:
    """Get commit information from all branches in a git repository."""
    # Get the main branch name and its commits
    main_branch = get_main_branch_name(repo_path)
    main_branch_commits = get_main_branch_commits(repo_path, main_branch)

    print(
        f"Main branch detected: '{main_branch}' with {len(main_branch_commits)} commits")

    # First, get all commits from all branches using --all flag
    # Use --no-merges if you want to exclude merge commits, remove it if you want all commits
    log_output = run_git_command(
        repo_path,
        ['log', '--all', '--pretty=format:%H|%an|%ae|%ad|%B',
            '--no-merges', '--date=iso']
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
                date_obj = datetime.fromisoformat(
                    parts[3].replace(' ', 'T', 1))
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
    main_branch_count = sum(
        1 for commit in commits if commit['in_main_branch'])

    print(f"Found {len(commits)} unique commits across all branches")
    print(f"Found {main_branch_count} commits in main branch '{main_branch}'")

    return commits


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
        repo_part = remote_url.replace(
            'git@github.com:', '').replace('.git', '')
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
