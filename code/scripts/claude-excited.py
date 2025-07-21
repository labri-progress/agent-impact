#!/usr/bin/env python3
"""
GitHub Commit Analyzer

Scans GitHub repositories for commits that:
1. Have at least X words in all caps
2. Are co-authored by a specific person

Usage:
    python commit_analyzer.py <directory> [--min-caps-words N] [--coauthor NAME]
"""

import os
import re
import csv
import argparse
import subprocess
from pathlib import Path
from urllib.parse import urlparse
import sys
import unicodedata


def is_git_repo(path):
    """Check if a directory is a Git repository."""
    return os.path.isdir(os.path.join(path, '.git'))


def get_remote_url(repo_path):
    """Get the GitHub remote URL for a repository."""
    try:
        result = subprocess.run(
            ['git', 'remote', 'get-url', 'origin'],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=10
        )
        if result.returncode == 0:
            url = result.stdout.strip()
            # Convert SSH URLs to HTTPS
            if url.startswith('git@github.com:'):
                url = url.replace('git@github.com:', 'https://github.com/')
            if url.endswith('.git'):
                url = url[:-4]
            return url
    except subprocess.TimeoutExpired:
        print(f"Warning: Timeout getting remote URL for {repo_path}")
    except Exception as e:
        print(f"Warning: Error getting remote URL for {repo_path}: {e}")
    return None


def count_caps_words(text):
    """Count words that are entirely in uppercase (at least 2 characters)."""
    words = re.findall(r'\b[A-Z]{2,}\b', text)
    return len(words)


def has_emoji(text):
    """Check if text contains at least one Unicode emoji."""
    for char in text:
        # Check if character is an emoji using Unicode categories
        if unicodedata.category(char) == 'So':  # Symbol, other
            return True
        # Also check for some common emoji ranges
        code_point = ord(char)
        if (0x1F600 <= code_point <= 0x1F64F or  # Emoticons
            0x1F300 <= code_point <= 0x1F5FF or  # Misc Symbols and Pictographs
            0x1F680 <= code_point <= 0x1F6FF or  # Transport and Map
            0x1F700 <= code_point <= 0x1F77F or  # Alchemical Symbols
            0x1F780 <= code_point <= 0x1F7FF or  # Geometric Shapes Extended
            0x1F800 <= code_point <= 0x1F8FF or  # Supplemental Arrows-C
            0x1F900 <= code_point <= 0x1F9FF or  # Supplemental Symbols and Pictographs
            0x1FA00 <= code_point <= 0x1FA6F or  # Chess Symbols
            0x1FA70 <= code_point <= 0x1FAFF or  # Symbols and Pictographs Extended-A
            0x2600 <= code_point <= 0x26FF or   # Miscellaneous Symbols
            0x2700 <= code_point <= 0x27BF):    # Dingbats
            return True
    return False


def has_coauthor(commit_message, coauthor_name):
    """Check if commit message has the specified co-author."""
    # Look for Co-authored-by: lines (more flexible pattern)
    coauthor_patterns = [
        r'Co-authored-by:\s*([^<\n]+)',
        r'Co-Authored-By:\s*([^<\n]+)',
        r'co-authored-by:\s*([^<\n]+)',
    ]
    
    for pattern in coauthor_patterns:
        matches = re.findall(pattern, commit_message, re.MULTILINE)
        for match in matches:
            if coauthor_name.lower() in match.lower().strip():
                return True
    
    # Also check for the co-author name anywhere in the commit message as fallback
    # This catches cases where the format might be slightly different
    if f"co-authored" in commit_message.lower() and coauthor_name.lower() in commit_message.lower():
        return True
        
    return False


def get_debug_commits(repo_path, limit=5):
    """Get a few commits for debugging purposes."""
    commits = []
    try:
        result = subprocess.run([
            'git', 'log', f'-{limit}', '--pretty=format:%H%n%B%n---COMMIT-END---'
        ], cwd=repo_path, capture_output=True, text=True, timeout=30)
        
        if result.returncode == 0:
            blocks = result.stdout.split('---COMMIT-END---')
            for block in blocks:
                block = block.strip()
                if not block:
                    continue
                lines = block.split('\n')
                if len(lines) >= 2:
                    commits.append({
                        'hash': lines[0].strip(),
                        'message': '\n'.join(lines[1:]).strip()
                    })
    except Exception as e:
        print(f"Debug error: {e}")
    return commits


def get_commits(repo_path, min_caps_words=1, coauthor="Claude", require_emoji=False):
    """Get commits from a repository that match the criteria."""
    commits = []
    
    try:
        # Get ALL commits with full message (remove grep filter to catch everything)
        result = subprocess.run([
            'git', 'log', '--pretty=format:%H%n%B%n---COMMIT-END---',
            '--all'
        ], cwd=repo_path, capture_output=True, text=True, timeout=60)
        
        if result.returncode != 0:
            print(f"Warning: Failed to get commits from {repo_path}")
            return commits
        
        # Split by our delimiter
        commit_blocks = result.stdout.split('---COMMIT-END---')
        
        for block in commit_blocks:
            block = block.strip()
            if not block:
                continue
            
            lines = block.split('\n')
            if len(lines) < 2:
                continue
            
            commit_hash = lines[0].strip()
            # Everything after the hash is the commit message
            full_message = '\n'.join(lines[1:]).strip()
            
            if not commit_hash or not full_message:
                continue
            
            # Get the first line (subject) for caps word counting and emoji check
            subject_line = full_message.split('\n')[0].strip()
            
            # Check criteria
            caps_count = count_caps_words(subject_line)  # Only count caps in subject
            has_coauth = has_coauthor(full_message, coauthor)  # Check co-author in full message
            has_emoji_check = has_emoji(subject_line) if require_emoji else True  # Check emoji in subject if required
            
            if caps_count >= min_caps_words and has_coauth and has_emoji_check:
                commits.append({
                    'hash': commit_hash,
                    'message': full_message,
                    'caps_words': caps_count,
                    'has_emoji': has_emoji(subject_line)
                })
                
    except subprocess.TimeoutExpired:
        print(f"Warning: Timeout getting commits from {repo_path}")
    except Exception as e:
        print(f"Warning: Error getting commits from {repo_path}: {e}")
    
    return commits


def find_git_repos(directory):
    """Find all Git repositories in the given directory."""
    repos = []
    
    for root, dirs, files in os.walk(directory):
        if '.git' in dirs:
            repos.append(root)
            # Don't recurse into subdirectories of git repos
            dirs.clear()
    
    return repos


def main():
    parser = argparse.ArgumentParser(description='Analyze GitHub commits for caps words and co-authors')
    parser.add_argument('directory', help='Directory containing GitHub repositories')
    parser.add_argument('--min-caps-words', type=int, default=1, 
                       help='Minimum number of all-caps words required (default: 1)')
    parser.add_argument('--coauthor', default='Claude',
                       help='Co-author name to search for (default: Claude)')
    parser.add_argument('--require-emoji', action='store_true',
                       help='Require at least one emoji in the commit subject line')
    parser.add_argument('--output', '-o', default='commits.csv',
                       help='Output CSV file name (default: commits.csv)')
    parser.add_argument('--debug', action='store_true',
                       help='Enable debug mode to see all commits processed')
    
    args = parser.parse_args()
    
    if not os.path.isdir(args.directory):
        print(f"Error: Directory '{args.directory}' does not exist")
        sys.exit(1)
    
    print(f"Scanning directory: {args.directory}")
    print(f"Looking for commits with at least {args.min_caps_words} caps words")
    print(f"Co-authored by: {args.coauthor}")
    if args.require_emoji:
        print("Requiring emoji in commit subject")
    print("-" * 50)
    
    # Find all Git repositories
    repos = find_git_repos(args.directory)
    
    if not repos:
        print("No Git repositories found in the specified directory")
        sys.exit(1)
    
    print(f"Found {len(repos)} Git repositories")
    
    # Collect all matching commits
    all_commits = []
    
    for repo_path in repos:
        repo_name = os.path.basename(repo_path)
        print(f"Processing: {repo_name}")
        
        # Get remote URL
        remote_url = get_remote_url(repo_path)
        
        # Get matching commits
        commits = get_commits(repo_path, args.min_caps_words, args.coauthor, args.require_emoji)
        
        if args.debug:
            # In debug mode, show some sample commits to verify parsing
            debug_commits = get_debug_commits(repo_path, limit=5)
            print(f"  DEBUG - Sample commits from {repo_name}:")
            for i, commit in enumerate(debug_commits[:3]):
                subject_line = commit['message'].split('\n')[0].strip()
                print(f"    Commit {i+1}: {commit['hash'][:8]}")
                print(f"    Subject: {subject_line}")
                print(f"    Has co-author '{args.coauthor}': {has_coauthor(commit['message'], args.coauthor)}")
                print(f"    Caps words in subject: {count_caps_words(subject_line)}")
                print(f"    Has emoji in subject: {has_emoji(subject_line)}")
                print("    ---")
        
        for commit in commits:
            # Create GitHub URL
            github_url = ""
            if remote_url:
                github_url = f"{remote_url}/commit/{commit['hash']}"
            
            all_commits.append({
                'repository': repo_name,
                'commit_hash': commit['hash'],
                'commit_message': commit['message'],
                'github_url': github_url,
                'caps_words_count': commit['caps_words'],
                'has_emoji': commit['has_emoji']
            })
        
        print(f"  Found {len(commits)} matching commits")
    
    # Write to CSV
    if all_commits:
        with open(args.output, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['repository', 'commit_hash', 'commit_message', 'github_url', 'caps_words_count', 'has_emoji']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            
            writer.writeheader()
            for commit in all_commits:
                writer.writerow(commit)
        
        print(f"\nResults written to {args.output}")
        print(f"Total matching commits: {len(all_commits)}")
    else:
        print("\nNo commits found matching the criteria")


if __name__ == '__main__':
    main()