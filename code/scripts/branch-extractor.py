#!/usr/bin/env python3
"""
Git Branch Pattern Matcher

This script analyzes Git repositories to match commits to branches based on patterns.
It processes merge commits to identify branch associations and generates CSV reports.

Usage:
    python git_branch_matcher.py <repos_directory> <patterns_csv> [--output-dir <output_dir>]

Requirements:
    - GitPython: pip install GitPython
    - pandas: pip install pandas
"""

import os
import sys
import csv
import re
import argparse
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Tuple, Set, Optional
from dataclasses import dataclass, asdict
from urllib.parse import urljoin

try:
    import git
    from git import Repo, InvalidGitRepositoryError
except ImportError:
    print("Error: GitPython is required. Install with: pip install GitPython")
    sys.exit(1)

try:
    import pandas as pd
except ImportError:
    print("Error: pandas is required. Install with: pip install pandas")
    sys.exit(1)


@dataclass
class PatternConfig:
    """Configuration for a branch pattern"""
    pattern: str
    pattern_name: str
    compiled_regex: re.Pattern = None
    
    def __post_init__(self):
        try:
            self.compiled_regex = re.compile(self.pattern)
        except re.error as e:
            print(f"Warning: Invalid regex pattern '{self.pattern}': {e}")
            self.compiled_regex = None


@dataclass
class CommitMatch:
    """Represents a matched commit"""
    repository: str
    commit_hash: str
    actual_branch_name: str
    matched_pattern: str
    pattern_name: str
    merge_date: str
    github_commit_url: str
    status: str  # "merged" or "no_commits" or "not_merged"


@dataclass
class UnmatchedBranch:
    """Represents a branch that matches pattern but has no commits or isn't merged"""
    repository: str
    actual_branch_name: str
    matched_pattern: str
    pattern_name: str
    status: str  # "no_commits" or "not_merged"


class GitBranchPatternMatcher:
    def __init__(self, repos_directory: str, patterns_csv: str, output_dir: str = None):
        self.repos_directory = Path(repos_directory)
        self.patterns_csv = patterns_csv
        self.output_dir = Path(output_dir) if output_dir else Path(".")
        self.patterns: List[PatternConfig] = []
        self.all_results: List[Dict] = []  # Combined results
        
    def load_patterns(self) -> None:
        """Load branch patterns from CSV file"""
        try:
            with open(self.patterns_csv, 'r', newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                expected_headers = {'pattern', 'pattern_name'}
                
                if not expected_headers.issubset(set(reader.fieldnames or [])):
                    print(f"Error: CSV must contain headers: {', '.join(expected_headers)}")
                    print(f"Found headers: {', '.join(reader.fieldnames or [])}")
                    sys.exit(1)
                
                for row in reader:
                    pattern = row['pattern'].strip()
                    pattern_name = row['pattern_name'].strip()
                    
                    if pattern and pattern_name:
                        self.patterns.append(PatternConfig(pattern, pattern_name))
                        
        except FileNotFoundError:
            print(f"Error: Patterns CSV file not found: {self.patterns_csv}")
            sys.exit(1)
        except Exception as e:
            print(f"Error reading patterns CSV: {e}")
            sys.exit(1)
            
        print(f"Loaded {len(self.patterns)} patterns")
    
    def get_github_url(self, repo: Repo, commit_hash: str) -> str:
        """Generate GitHub commit URL from repository remote"""
        try:
            # Try to get the origin remote URL
            origin = repo.remote('origin')
            url = origin.url
            
            # Convert SSH URL to HTTPS if needed
            if url.startswith('git@github.com:'):
                url = url.replace('git@github.com:', 'https://github.com/')
            
            # Remove .git suffix if present
            if url.endswith('.git'):
                url = url[:-4]
                
            # Construct commit URL
            return f"{url}/commit/{commit_hash}"
            
        except Exception:
            # Fallback - try to construct from repo name
            repo_name = repo.working_dir.split('/')[-1]
            return f"https://github.com/unknown/{repo_name}/commit/{commit_hash}"
    
    def find_merge_commits(self, repo: Repo) -> List[git.Commit]:
        """Find all merge commits in the repository"""
        merge_commits = []
        
        try:
            # Get all commits from all branches
            for commit in repo.iter_commits('--all', max_count=10000):
                if len(commit.parents) > 1:  # Merge commit has multiple parents
                    merge_commits.append(commit)
                    
        except Exception as e:
            print(f"Warning: Error iterating commits in {repo.working_dir}: {e}")
            
        return merge_commits
    
    def parse_merge_message(self, message: str) -> Optional[Tuple[str, str, str]]:
        """
        Parse merge commit message to extract PR info
        Expected format: "Merge pull request #123 from repo/branch-name"
        Returns: (pr_number, repo_name, branch_name) or None
        """
        patterns = [
            r"Merge pull request #(\d+) from ([^/]+)/(.+)",
            r"Merge pull request #(\d+) from (.+)",
            r"Merged PR (\d+): .* from ([^/]+)/(.+)",
            r"Merge branch '([^']+)' into",
            r"Merge remote-tracking branch '([^']+)'"
        ]
        if "cursor" in message:
            print("==================================================")
            print(message)
        for pattern in patterns:
            match = re.search(pattern, message, re.IGNORECASE)
            if match:
                groups = match.groups()
                if len(groups) >= 3:
                    return groups[0], groups[1], groups[2]
                elif len(groups) == 2:
                    return groups[0], "unknown", groups[1]
                elif len(groups) == 1:
                    return "unknown", "unknown", groups[0]
                    
        return None
    
    def match_branch_pattern(self, branch_name: str) -> Optional[PatternConfig]:
        """Check if branch name matches any pattern"""
        for pattern_config in self.patterns:
            if pattern_config.compiled_regex and pattern_config.compiled_regex.search(branch_name):
                return pattern_config
        return None
    
    def get_merged_commits(self, repo: Repo, merge_commit: git.Commit, source_branch: str) -> List[git.Commit]:
        """Get commits that were merged from source branch"""
        merged_commits = []
        
        try:
            # Get the merge base (common ancestor)
            if len(merge_commit.parents) >= 2:
                main_parent = merge_commit.parents[0]  # Usually main/master branch
                feature_parent = merge_commit.parents[1]  # Feature branch
                
                # Get commits that are in feature branch but not in main branch
                commits_range = f"{main_parent.hexsha}..{feature_parent.hexsha}"
                for commit in repo.iter_commits(commits_range):
                    merged_commits.append(commit)
                    
        except Exception as e:
            print(f"Warning: Error getting merged commits: {e}")
            
        return merged_commits
    
    def get_branch_commits_with_details(self, repo: Repo, branch_name: str, base_branch: str = 'main', pattern: str = "unknown") -> List[dict]:
        """
        Get commit details for commits that belong to a specific branch (not yet merged).
        
        Args:
            repo_path (str): Path to the git repository
            branch_name (str): Name of the branch to get commits from
            base_branch (str): Base branch to compare against (default: 'main')
        
        Returns:
            List[dict]: List of dictionaries with commit details (hash, message, author, date)
        """
        commits = list(repo.iter_commits(f'{base_branch}..{branch_name}'))
        
        for commit in commits:
            self.all_results.append({
                        'repository': os.path.basename(repo.working_dir),
                        'commit_hash': commit.hexsha,
                        'actual_branch_name': branch_name,
                        'matched_pattern': pattern,
                        'pattern_name': pattern,
                        'merge_date': '',
                        'github_commit_url': self.get_github_url(repo, commit.hexsha),
                        'status': 'not merged'
                    })
        
    def get_main_branch(self, repo: git.Repo) -> str:
        """
        Get the main branch name using common heuristics.
        
        Args:
            repo: GitPython Repo object
            
        Returns:
            str: Name of the main branch
        """
        try:
            # Try to get the default branch from remote HEAD
            if repo.remotes:
                remote_refs = repo.remotes[0].refs
                for ref in remote_refs:
                    if ref.name.endswith('/HEAD'):
                        return ref.ref.name.split('/')[-1]
        except:
            pass
        
        # Fallback: check common main branch names
        common_names = ['main', 'master', 'develop', 'dev', 'trunk']
        
        for name in common_names:
            try:
                repo.heads[name]
                return name
            except IndexError:
                continue
        
        # Last resort: return the first branch
        if repo.heads:
            return repo.heads[0].name
        
        return 'main'  # Default fallback
    
    def process_repository(self, repo_path: Path) -> None:
        """Process a single Git repository"""
        try:
            repo = Repo(repo_path)
            repo_name = repo_path.name
            print(f"Processing repository: {repo_name}")
            
            # Find all merge commits
            merge_commits = self.find_merge_commits(repo)
            print(f"  Found {len(merge_commits)} merge commits")
            main_branch = self.get_main_branch(repo)
            
            processed_branches = set()
            
            for merge_commit in merge_commits:
                # Parse merge commit message
                merge_info = self.parse_merge_message(merge_commit.message)
                if not merge_info:
                    continue
                    
                _, source_repo, source_branch = merge_info
                
                # Check if source branch matches any pattern
                pattern_match = self.match_branch_pattern(source_branch)
                if not pattern_match:
                    continue
                    
                processed_branches.add(source_branch)
                
                # Get commits that were merged
                merged_commits = self.get_merged_commits(repo, merge_commit, source_branch)
                
                if not merged_commits:
                    # Branch matches pattern but has no commits
                    self.all_results.append({
                        'repository': repo_name,
                        'commit_hash': '',
                        'actual_branch_name': source_branch,
                        'matched_pattern': pattern_match.pattern,
                        'pattern_name': pattern_match.pattern_name,
                        'merge_date': '',
                        'github_commit_url': '',
                        'status': 'no_commits'
                    })
                    continue
                
                # Process each merged commit
                for commit in merged_commits:
                    self.all_results.append({
                        'repository': repo_name,
                        'commit_hash': commit.hexsha,
                        'actual_branch_name': source_branch,
                        'matched_pattern': pattern_match.pattern,
                        'pattern_name': pattern_match.pattern_name,
                        'merge_date': datetime.fromtimestamp(merge_commit.committed_date).isoformat(),
                        'github_commit_url': self.get_github_url(repo, commit.hexsha),
                        'status': 'merged'
                    })
            
            # Check for branches that match patterns but weren't processed (not merged)
            try:
                all_branches = [ref.name.split('/')[-1] for ref in repo.refs if 'origin/' in ref.name]
                all_branches = [ref.name for ref in repo.refs]
                for branch_name in all_branches:
                    if branch_name not in processed_branches:
                        if "cursor" in branch_name:
                            print(f"branch: {branch_name}")
                        pattern_match = self.match_branch_pattern(branch_name)
                        if pattern_match:
                            self.get_branch_commits_with_details(repo, branch_name, main_branch, pattern_match.pattern_name)
                            #self.all_results.append({
                            #    'repository': repo_name,
                            #    'commit_hash': '',
                            #    'actual_branch_name': branch_name,
                            #    'matched_pattern': pattern_match.pattern,
                            #    'pattern_name': pattern_match.pattern_name,
                            #    'merge_date': '',
                            #    'github_commit_url': '',
                            #    'status': 'not_merged'
                            #})
            except Exception as e:
                print(f"Warning: Error checking unmerged branches: {e}")
                
        except InvalidGitRepositoryError:
            print(f"Warning: {repo_path} is not a valid Git repository")
        except Exception as e:
            print(f"Error processing repository {repo_path}: {e}")
    
    def process_all_repositories(self) -> None:
        """Process all repositories in the directory"""
        if not self.repos_directory.exists():
            print(f"Error: Repository directory not found: {self.repos_directory}")
            sys.exit(1)
            
        repo_dirs = [d for d in self.repos_directory.iterdir() 
                    if d.is_dir() and (d / '.git').exists()]
        
        if not repo_dirs:
            print(f"No Git repositories found in {self.repos_directory}")
            return
            
        print(f"Found {len(repo_dirs)} repositories")
        
        for repo_dir in repo_dirs:
            self.process_repository(repo_dir)
    
    def save_results(self) -> None:
        """Save results to a single CSV file"""
        output_file = self.output_dir / "git_branch_analysis.csv"
        
        if self.all_results:
            df = pd.DataFrame(self.all_results)
            # Sort by repository, then by status (merged first), then by branch name
            df = df.sort_values(['repository', 'status', 'actual_branch_name'])
            df.to_csv(output_file, index=False)
            
            # Print summary
            merged_count = len(df[df['status'] == 'merged'])
            no_commits_count = len(df[df['status'] == 'no_commits'])
            not_merged_count = len(df[df['status'] == 'not_merged'])
            
            print(f"Saved {len(self.all_results)} total results to {output_file}")
            print(f"  - {merged_count} merged commits")
            print(f"  - {no_commits_count} branches with no commits")
            print(f"  - {not_merged_count} unmerged branches")
        else:
            # Create empty CSV with headers
            columns = ['repository', 'commit_hash', 'actual_branch_name', 
                      'matched_pattern', 'pattern_name', 'merge_date', 
                      'github_commit_url', 'status']
            pd.DataFrame(columns=columns).to_csv(output_file, index=False)
            print(f"No results found. Created empty file: {output_file}")
    
    def run(self) -> None:
        """Main execution method"""
        print("Git Branch Pattern Matcher")
        print("=" * 50)
        
        self.load_patterns()
        self.process_all_repositories()
        self.save_results()
        
        print("\nSummary:")
        merged_results = [r for r in self.all_results if r['status'] == 'merged']
        no_commits_results = [r for r in self.all_results if r['status'] == 'no_commits']
        not_merged_results = [r for r in self.all_results if r['status'] == 'not_merged']
        
        print(f"  Total merged commits: {len(merged_results)}")
        print(f"  Branches with no commits: {len(no_commits_results)}")
        print(f"  Unmerged matching branches: {len(not_merged_results)}")
        print(f"  Total results: {len(self.all_results)}")


def main():
    parser = argparse.ArgumentParser(
        description="Analyze Git repositories to match commits to branches based on patterns"
    )
    parser.add_argument("repos_directory", help="Directory containing Git repositories")
    parser.add_argument("patterns_csv", help="CSV file with patterns and branch names")
    parser.add_argument("--output-dir", "-o", default=".", 
                       help="Output directory for CSV files (default: current directory)")
    
    args = parser.parse_args()
    
    # Create output directory if it doesn't exist
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Run the matcher
    matcher = GitBranchPatternMatcher(args.repos_directory, args.patterns_csv, args.output_dir)
    matcher.run()


if __name__ == "__main__":
    main()