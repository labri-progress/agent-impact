#!/usr/bin/env python3
"""
Git Branch Analysis Script

Analyzes a git repository to extract branch information, relationships, and metadata.
Outputs a CSV with branch details including creation dates, status, and commit information.
"""

import git
import csv
import re
import argparse
from datetime import datetime, timedelta
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Dict, List, Set, Optional, Tuple
import os
import sys

@dataclass
class BranchInfo:
    git_name: str
    extracted_name: Optional[str] = None
    parent_branch: Optional[str] = None
    creation_date: Optional[datetime] = None
    creation_commit: Optional[str] = None
    status: str = "unknown"
    first_commit: Optional[str] = None
    last_commit: Optional[str] = None
    commits: List[str] = None
    merge_commit: Optional[str] = None
    
    def __post_init__(self):
        if self.commits is None:
            self.commits = []

class GitBranchAnalyzer:
    def __init__(self, repo_path: str, stale_days: int = 30, commit_threshold: int = 5):
        self.repo_path = repo_path
        self.stale_days = stale_days
        self.commit_threshold = commit_threshold
        self.repo = git.Repo(repo_path)
        self.branches: Dict[str, BranchInfo] = {}
        self.commit_to_branches: Dict[str, Set[str]] = defaultdict(set)
        self.commit_graph: Dict[str, List[str]] = defaultdict(list)  # commit -> children
        self.commit_parents: Dict[str, List[str]] = defaultdict(list)  # commit -> parents
        self.commit_dates: Dict[str, datetime] = {}
        self.github_repo_url: Optional[str] = None
        self.merge_patterns = [
            r'Merge pull request #\d+ from .+/(.+)',
            r'Merge branch [\'"](.+)[\'"] into .+',
            r'Merge remote-tracking branch [\'"]origin/(.+)[\'"]',
            r'Merge (.+) into .+',
            r'Pull request #\d+: (.+)',
            r'Merge branch (.+)',
            r'Merged in (.+) \(pull request',
        ]
    
    def extract_github_repo_info(self):
        """Extract GitHub repository information from git remotes"""
        print("Extracting GitHub repository information...")
        
        # Try to find GitHub remote URL
        github_patterns = [
            r'https://github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$',
            r'git@github\.com:([^/]+)/([^/]+?)(?:\.git)?/?$',
            r'ssh://git@github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$'
        ]
        
        for remote in self.repo.remotes:
            for url in remote.urls:
                for pattern in github_patterns:
                    match = re.match(pattern, url)
                    if match:
                        owner, repo_name = match.groups()
                        self.github_repo_url = f"https://github.com/{owner}/{repo_name}"
                        print(f"Found GitHub repository: {self.github_repo_url}")
                        return
        
        print("No GitHub remote found")
    
    def get_github_branch_url(self, branch_name: str) -> str:
        """Generate GitHub branch URL"""
        if not self.github_repo_url:
            return ""
        
        # URL encode branch name for safety
        import urllib.parse
        encoded_branch = urllib.parse.quote(branch_name, safe='')
        
        return f"{self.github_repo_url}/tree/{encoded_branch}"
    
    def normalize_branch_name(self, branch_name: str) -> str:
        """Normalize branch names by removing origin/ prefix and cleaning up"""
        if branch_name.startswith('origin/'):
            branch_name = branch_name[7:]
        return branch_name.strip()
    
    def extract_branch_name_from_commit(self, commit_msg: str) -> Optional[str]:
        """Extract branch name from merge commit message"""
        for pattern in self.merge_patterns:
            match = re.search(pattern, commit_msg, re.IGNORECASE)
            if match:
                return self.normalize_branch_name(match.group(1))
        return None
    
    def build_commit_graph(self):
        """Build the commit graph and collect commit metadata"""
        print("Building commit graph...")
        
        for commit in self.repo.iter_commits('--all'):
            commit_hash = commit.hexsha
            self.commit_dates[commit_hash] = commit.committed_datetime
            
            # Build parent-child relationships
            for parent in commit.parents:
                parent_hash = parent.hexsha
                self.commit_graph[parent_hash].append(commit_hash)
                self.commit_parents[commit_hash].append(parent_hash)
    
    def collect_branches(self):
        """Collect all branches (local and remote)"""
        print("Collecting branches...")
        
        # Get all branch references
        all_refs = []
        
        # Local branches
        for branch in self.repo.branches:
            all_refs.append(('local', branch.name, branch.commit.hexsha))
        
        # Remote branches
        for remote in self.repo.remotes:
            for ref in remote.refs:
                if not ref.name.endswith('/HEAD'):
                    branch_name = ref.name.split('/', 1)[1] if '/' in ref.name else ref.name
                    all_refs.append(('remote', branch_name, ref.commit.hexsha))
        
        # Normalize and deduplicate branches
        branch_commits = {}
        for ref_type, branch_name, commit_hash in all_refs:
            normalized_name = self.normalize_branch_name(branch_name)
            if normalized_name not in branch_commits:
                branch_commits[normalized_name] = commit_hash
                self.branches[normalized_name] = BranchInfo(git_name=normalized_name)
        
        # Set last commit for each branch
        for branch_name, commit_hash in branch_commits.items():
            self.branches[branch_name].last_commit = commit_hash
    
    def find_branch_commits(self):
        """Find all commits belonging to each branch"""
        print("Finding branch commits...")
        
        for branch_name, branch_info in self.branches.items():
            if not branch_info.last_commit:
                continue
            
            # Traverse from branch head backwards
            visited = set()
            queue = deque([branch_info.last_commit])
            branch_commits = []
            
            while queue:
                commit_hash = queue.popleft()
                if commit_hash in visited:
                    continue
                    
                visited.add(commit_hash)
                branch_commits.append(commit_hash)
                self.commit_to_branches[commit_hash].add(branch_name)
                
                # Add parents to queue
                for parent in self.commit_parents[commit_hash]:
                    if parent not in visited:
                        queue.append(parent)
            
            # Sort commits by date (newest first)
            branch_commits.sort(key=lambda x: self.commit_dates.get(x, datetime.min), reverse=True)
            branch_info.commits = branch_commits
            
            if branch_commits:
                branch_info.first_commit = branch_commits[-1]  # Oldest commit
                branch_info.last_commit = branch_commits[0]   # Newest commit
    
    def assign_commits_to_youngest_branch(self):
        """Assign commits to their youngest (most recently created) branch"""
        print("Assigning commits to youngest branches...")
        
        # First, we need to determine branch creation order
        # For now, use a simple heuristic: branch with fewer total commits is likely younger
        branch_ages = {}
        for branch_name, branch_info in self.branches.items():
            branch_ages[branch_name] = len(branch_info.commits)
        
        # Reassign commits to youngest branch
        for commit_hash, branch_names in self.commit_to_branches.items():
            if len(branch_names) > 1:
                # Find the youngest branch (with fewer commits, indicating it's newer)
                youngest_branch = min(branch_names, key=lambda x: branch_ages.get(x, float('inf')))
                
                # Remove commit from other branches
                for branch_name in branch_names:
                    if branch_name != youngest_branch:
                        if commit_hash in self.branches[branch_name].commits:
                            self.branches[branch_name].commits.remove(commit_hash)
                
                # Keep it only in youngest branch
                self.commit_to_branches[commit_hash] = {youngest_branch}
    
    def find_branch_creation_points(self):
        """Find when branches were created and their parent branches"""
        print("Finding branch creation points...")
        
        for branch_name, branch_info in self.branches.items():
            if not branch_info.commits:
                continue
            
            # Find the point where this branch diverged from its parent
            branch_commits_set = set(branch_info.commits)
            
            # Look for the first commit that has a parent not in this branch
            # Start from oldest commit (end of the list)
            for commit_hash in reversed(branch_info.commits):
                parents = self.commit_parents[commit_hash]
                
                for parent_hash in parents:
                    if parent_hash not in branch_commits_set:
                        # Found divergence point - this is where the branch was created
                        branch_info.creation_commit = commit_hash
                        branch_info.creation_date = self.commit_dates.get(commit_hash)
                        # This is also the first commit of the branch (where it diverged)
                        branch_info.first_commit = commit_hash
                        
                        # Find parent branch
                        parent_branches = self.commit_to_branches.get(parent_hash, set())
                        if parent_branches:
                            # Choose the parent branch (prefer main branches)
                            main_branches = {'main', 'master', 'develop'}
                            parent_candidates = list(parent_branches)
                            
                            for main_branch in main_branches:
                                if main_branch in parent_candidates:
                                    branch_info.parent_branch = main_branch
                                    break
                            else:
                                branch_info.parent_branch = parent_candidates[0]
                        
                        break
                
                if branch_info.creation_commit:
                    break
            
            # If we didn't find a divergence point, use the oldest commit in the branch
            if not branch_info.first_commit and branch_info.commits:
                branch_info.first_commit = branch_info.commits[-1]
    
    def extract_branch_names_from_merges(self):
        """Extract branch names from merge commit messages"""
        print("Extracting branch names from merge commits...")
        
        for branch_name, branch_info in self.branches.items():
            # Look for merge commits in this branch
            for commit_hash in branch_info.commits:
                try:
                    commit = self.repo.commit(commit_hash)
                    if len(commit.parents) > 1:  # Merge commit
                        extracted_name = self.extract_branch_name_from_commit(commit.message)
                        if extracted_name and extracted_name != branch_name:
                            # This might be the branch that was merged
                            # Try to find if we have a branch with this extracted name
                            for other_branch_name, other_branch_info in self.branches.items():
                                if (other_branch_name == extracted_name or 
                                    other_branch_info.extracted_name == extracted_name):
                                    other_branch_info.extracted_name = extracted_name
                                    other_branch_info.merge_commit = commit_hash
                                    break
                            else:
                                # Create extracted name for current branch if it matches
                                if extracted_name:
                                    branch_info.extracted_name = extracted_name
                except:
                    continue
    
    def determine_main_branch(self) -> str:
        """Auto-detect the main branch"""
        candidates = ['main', 'master', 'develop', 'trunk']
        
        for candidate in candidates:
            if candidate in self.branches:
                return candidate
        
        # Fallback: branch with most commits
        if self.branches:
            return max(self.branches.keys(), key=lambda x: len(self.branches[x].commits))
        
        return 'main'
    
    def determine_branch_status(self):
        """Determine the status of each branch"""
        print("Determining branch status...")
        
        main_branch = self.determine_main_branch()
        # Use timezone-aware datetime to match git commit timestamps
        current_time = datetime.now().astimezone()
        stale_threshold = current_time - timedelta(days=self.stale_days)
        
        for branch_name, branch_info in self.branches.items():
            if branch_name == main_branch:
                branch_info.status = 'main'
            elif branch_info.merge_commit:
                # Check if branch still exists
                try:
                    # Try to find if branch head still exists
                    branch_exists = False
                    for branch in self.repo.branches:
                        if self.normalize_branch_name(branch.name) == branch_name:
                            branch_exists = True
                            break
                    
                    if not branch_exists:
                        # Check remote branches
                        for remote in self.repo.remotes:
                            for ref in remote.refs:
                                if not ref.name.endswith('/HEAD'):
                                    remote_branch = ref.name.split('/', 1)[1] if '/' in ref.name else ref.name
                                    if self.normalize_branch_name(remote_branch) == branch_name:
                                        branch_exists = True
                                        break
                    
                    if branch_exists:
                        branch_info.status = 'merged'
                    else:
                        branch_info.status = 'abandoned'
                except:
                    branch_info.status = 'merged'
            else:
                # Check if stale
                if branch_info.last_commit:
                    last_commit_date = self.commit_dates.get(branch_info.last_commit)
                    if last_commit_date:
                        # Ensure both datetimes have timezone info for comparison
                        if last_commit_date.tzinfo is None:
                            last_commit_date = last_commit_date.replace(tzinfo=current_time.tzinfo)
                        if last_commit_date < stale_threshold:
                            branch_info.status = 'stale'
                        else:
                            branch_info.status = 'active'
                    else:
                        branch_info.status = 'active'
                else:
                    branch_info.status = 'unknown'
    
    def generate_csv(self, output_file: str):
        """Generate CSV output"""
        print(f"Generating CSV output to {output_file}...")
        
        with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = [
                'git_name', 'extracted_name', 'parent_branch', 'creation_date', 
                'status', 'first_commit', 'last_commit', 'commit_count', 'github_url', 'all_commits_list'
            ]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for branch_name, branch_info in sorted(self.branches.items()):
                # Prepare commit list
                commit_list = ""
                if (self.commit_threshold < 0 or 
                    len(branch_info.commits) <= self.commit_threshold):
                    commit_list = ";".join(branch_info.commits[:50])  # Limit to avoid huge fields
                
                writer.writerow({
                    'git_name': branch_info.git_name,
                    'extracted_name': branch_info.extracted_name or '',
                    'parent_branch': branch_info.parent_branch or '',
                    'creation_date': branch_info.creation_date.isoformat() if branch_info.creation_date else '',
                    'status': branch_info.status,
                    'first_commit': branch_info.first_commit or '',
                    'last_commit': branch_info.last_commit or '',
                    'commit_count': len(branch_info.commits),
                    'github_url': self.get_github_branch_url(branch_name),
                    'all_commits_list': commit_list
                })
    
    def analyze(self, output_file: str):
        """Run the complete analysis"""
        print("Starting git branch analysis...")
        
        self.extract_github_repo_info()
        self.build_commit_graph()
        self.collect_branches()
        self.find_branch_commits()
        self.assign_commits_to_youngest_branch()
        self.find_branch_creation_points()
        self.extract_branch_names_from_merges()
        self.determine_branch_status()
        self.generate_csv(output_file)
        
        print(f"Analysis complete! Found {len(self.branches)} branches.")
        print(f"Results saved to {output_file}")

def main():
    parser = argparse.ArgumentParser(description='Analyze git repository branches and generate CSV report')
    parser.add_argument('repo_path', help='Path to the git repository')
    parser.add_argument('-o', '--output', default='branches.csv', help='Output CSV file (default: branches.csv)')
    parser.add_argument('-s', '--stale-days', type=int, default=30, help='Days to consider a branch stale (default: 30)')
    parser.add_argument('-t', '--commit-threshold', type=int, default=5, help='Commit threshold for listing all commits (default: 5, -1 for all)')
    
    args = parser.parse_args()
    
    if not os.path.exists(args.repo_path):
        print(f"Error: Repository path '{args.repo_path}' does not exist")
        sys.exit(1)
    
    try:
        analyzer = GitBranchAnalyzer(args.repo_path, args.stale_days, args.commit_threshold)
        analyzer.analyze(args.output)
    except git.exc.InvalidGitRepositoryError:
        print(f"Error: '{args.repo_path}' is not a valid git repository")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

if __name__ == '__main__':
    main()