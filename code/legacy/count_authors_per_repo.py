#!/usr/bin/env python3
"""
Git Repository Author Analysis Script (Optimized)

This script analyzes all Git repositories in a directory and generates a CSV report
showing how many repositories each author has contributed to, along with their top 5 repos.
Optimized for performance with minimal Git operations and parallel processing.
"""

import os
import csv
import subprocess
import sys
from collections import defaultdict, Counter
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

# Thread-local storage for current working directory management
thread_local = threading.local()

def is_git_repo(path):
    """Check if a directory is a Git repository."""
    return os.path.isdir(os.path.join(path, '.git'))

def analyze_single_repository(repo_path):
    """Analyze a single repository and return all author contributions."""
    try:
        # Use git log with custom format to get all needed info in one call
        # Format: author_name|author_email|commit_hash
        cmd = [
            'git', 'log', '--all', 
            '--format=%an|%ae|%H', 
            '--no-merges'
        ]
        
        result = subprocess.run(
            cmd, 
            cwd=repo_path, 
            capture_output=True, 
            text=True, 
            check=True,
            timeout=300  # 5 minute timeout per repo
        )
        
        # Parse the output and count commits per author
        author_commits = defaultdict(int)
        
        for line in result.stdout.strip().split('\n'):
            if line.strip():
                parts = line.split('|', 2)
                if len(parts) >= 2:
                    author_name = parts[0].strip()
                    author_email = parts[1].strip()
                    author_key = (author_name, author_email)
                    author_commits[author_key] += 1
        
        return repo_path.name, author_commits
        
    except subprocess.TimeoutExpired:
        print(f"Warning: Repository {repo_path.name} timed out after 5 minutes", file=sys.stderr)
        return repo_path.name, {}
    except subprocess.CalledProcessError as e:
        print(f"Error processing repository {repo_path.name}: {e}", file=sys.stderr)
        return repo_path.name, {}
    except Exception as e:
        print(f"Unexpected error in repository {repo_path.name}: {e}", file=sys.stderr)
        return repo_path.name, {}

def analyze_repositories_parallel(directory_path, max_workers=None):
    """Analyze all Git repositories in parallel."""
    directory_path = Path(directory_path).resolve()
    
    if not directory_path.exists():
        raise ValueError(f"Directory does not exist: {directory_path}")
    
    # Find all Git repositories
    git_repos = []
    for item in directory_path.iterdir():
        if item.is_dir() and is_git_repo(item):
            git_repos.append(item)
    
    if not git_repos:
        print("No Git repositories found in the directory.")
        return {}, []
    
    print(f"Found {len(git_repos)} Git repositories")
    
    # Determine optimal number of workers
    if max_workers is None:
        max_workers = min(len(git_repos), os.cpu_count() or 1, 8)  # Cap at 8 to avoid overwhelming
    
    print(f"Using {max_workers} parallel workers")
    
    # Dictionary to store author information
    # Structure: {(author_name, author_email): {repo_name: commit_count}}
    author_contributions = defaultdict(lambda: defaultdict(int))
    
    # Process repositories in parallel
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all repository analysis tasks
        future_to_repo = {
            executor.submit(analyze_single_repository, repo_path): repo_path.name 
            for repo_path in git_repos
        }
        
        completed = 0
        for future in as_completed(future_to_repo):
            repo_name = future_to_repo[future]
            try:
                repo_name_result, repo_author_commits = future.result()
                
                # Merge results into main dictionary
                for author_key, commit_count in repo_author_commits.items():
                    author_contributions[author_key][repo_name_result] = commit_count
                
                completed += 1
                print(f"Completed {completed}/{len(git_repos)}: {repo_name_result} ({len(repo_author_commits)} authors)")
                
            except Exception as e:
                print(f"Error processing {repo_name}: {e}", file=sys.stderr)
    
    return author_contributions, [repo.name for repo in git_repos]

def analyze_repositories_sequential(directory_path):
    """Analyze repositories sequentially (fallback option)."""
    directory_path = Path(directory_path).resolve()
    
    if not directory_path.exists():
        raise ValueError(f"Directory does not exist: {directory_path}")
    
    git_repos = []
    for item in directory_path.iterdir():
        if item.is_dir() and is_git_repo(item):
            git_repos.append(item)
    
    if not git_repos:
        print("No Git repositories found in the directory.")
        return {}, []
    
    print(f"Found {len(git_repos)} Git repositories (processing sequentially)")
    
    author_contributions = defaultdict(lambda: defaultdict(int))
    
    for i, repo_path in enumerate(git_repos, 1):
        print(f"Processing {i}/{len(git_repos)}: {repo_path.name}")
        repo_name, repo_author_commits = analyze_single_repository(repo_path)
        
        for author_key, commit_count in repo_author_commits.items():
            author_contributions[author_key][repo_name] = commit_count
    
    return author_contributions, [repo.name for repo in git_repos]

def generate_csv_report(author_contributions, output_file='git_author_analysis.csv'):
    """Generate CSV report from the analysis results."""
    
    if not author_contributions:
        print("No author contributions to report.")
        return
    
    # Prepare data for CSV
    csv_data = []
    
    for (author_name, author_email), repo_contributions in author_contributions.items():
        # Number of repositories contributed to
        num_repos = len(repo_contributions)
        
        # Total number of commits across all repositories
        total_commits = sum(repo_contributions.values())
        
        # Get top 5 repositories by commit count
        top_repos = sorted(repo_contributions.items(), key=lambda x: x[1], reverse=True)[:5]
        
        # Prepare row data
        row = [
            author_name,
            author_email,
            num_repos,
            total_commits
        ]
        
        # Add top 5 repositories (pad with empty strings if less than 5)
        for i in range(5):
            if i < len(top_repos):
                row.append(f"{top_repos[i][0]} ({top_repos[i][1]} commits)")
            else:
                row.append('')
        
        csv_data.append(row)
    
    # Sort by total commits (descending), then by number of repositories, then by author name
    csv_data.sort(key=lambda x: (-x[3], -x[2], x[0]))
    
    # Write CSV file
    with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        
        # Write header
        header = [
            'Author Name',
            'Author Email',
            'Number of Repositories',
            'Total Commits',
            'Top Repo 1',
            'Top Repo 2',
            'Top Repo 3',
            'Top Repo 4',
            'Top Repo 5'
        ]
        writer.writerow(header)
        
        # Write data rows
        writer.writerows(csv_data)
    
    print(f"\nCSV report generated: {output_file}")
    print(f"Total unique authors: {len(csv_data)}")
    
    # Print some summary statistics
    total_repos_analyzed = len(set(repo for author_repos in author_contributions.values() for repo in author_repos.keys()))
    total_contributions = sum(len(repos) for repos in author_contributions.values())
    
    print(f"Total repositories analyzed: {total_repos_analyzed}")
    print(f"Total author-repository combinations: {total_contributions}")
    
    if csv_data:
        max_repos = max(row[2] for row in csv_data)
        max_commits = max(row[3] for row in csv_data)
        print(f"Most prolific author contributed to {max_repos} repositories with {max_commits} total commits")

def main():
    if len(sys.argv) < 2 or len(sys.argv) > 4:
        print("Usage: python git_author_analysis.py <directory_path> [--sequential] [--workers N]")
        print("Example: python git_author_analysis.py /path/to/git/repos")
        print("Example: python git_author_analysis.py /path/to/git/repos --workers 4")
        print("Example: python git_author_analysis.py /path/to/git/repos --sequential")
        sys.exit(1)
    
    directory_path = sys.argv[1]
    use_parallel = True
    max_workers = None
    
    # Parse additional arguments
    for i in range(2, len(sys.argv)):
        if sys.argv[i] == '--sequential':
            use_parallel = False
        elif sys.argv[i] == '--workers' and i + 1 < len(sys.argv):
            try:
                max_workers = int(sys.argv[i + 1])
                if max_workers <= 0:
                    raise ValueError("Number of workers must be positive")
            except ValueError as e:
                print(f"Error: Invalid number of workers: {e}", file=sys.stderr)
                sys.exit(1)
    
    try:
        print(f"Analyzing Git repositories in: {directory_path}")
        
        if use_parallel:
            author_contributions, repo_names = analyze_repositories_parallel(directory_path, max_workers)
        else:
            author_contributions, repo_names = analyze_repositories_sequential(directory_path)
        
        if not author_contributions:
            print("No author contributions found.")
            return
        
        generate_csv_report(author_contributions)
        
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()