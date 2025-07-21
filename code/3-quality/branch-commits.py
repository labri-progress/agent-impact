import csv
import sys
from pathlib import Path
from git import Repo as GitRepo
from pydriller import Repository
from collections import defaultdict

AGENT_NAME = 'codex'
ANALYZED_HASHES = set()
# Track which branches each commit appears in
COMMIT_BRANCH_MAP = defaultdict(set)

def repository_paths() -> list[str]:
    path = Path(sys.argv[1]).resolve()
    return [str(p) for p in path.iterdir() if p.is_dir()]

def remote_branches(repo_path) -> list[str]:
    repo = GitRepo(repo_path)
    branches = [branch.name for branch in repo.remotes.origin.refs]
    repo.close()
    return branches

def branch_metrics(repo_path, branch_name) -> list[tuple]:
    branch_data = []
    
    for commit in Repository(repo_path, only_in_branch=branch_name, order='reverse').traverse_commits():
        # Track which branches this commit appears in
        COMMIT_BRANCH_MAP[commit.hash].add(branch_name)
        
        # Only process each commit once (first time we encounter it)
        if commit.hash not in ANALYZED_HASHES:
            has_agent_name = AGENT_NAME in branch_name
            commit_date = commit.author_date.strftime("%Y-%m")
            metrics = commit_metrics(commit)
            
            if metrics is None:
                print(f"Skipping commit {commit.hash} in branch {branch_name} due to missing metrics.")
                continue
            
            # Get all branches this commit appears in (from PyDriller's perspective)
            pydriller_branches = list(commit.branches) if commit.branches else []
            num_branches_pydriller = len(pydriller_branches)
            
            # Our tracked branches (more reliable as we build it ourselves)
            our_tracked_branches = list(COMMIT_BRANCH_MAP[commit.hash])
            num_branches_tracked = len(our_tracked_branches)
            
            # Create branch lists as strings for CSV storage
            pydriller_branches_str = "|".join(pydriller_branches)
            our_tracked_branches_str = "|".join(our_tracked_branches)
            
            # Flag if commit appears in multiple branches
            is_multi_branch = num_branches_tracked > 1
            
            commit_data = (
                commit.project_name, 
                branch_name, 
                has_agent_name, 
                commit.hash, 
                commit_date, 
                *metrics,
                is_multi_branch,
                num_branches_tracked,
                our_tracked_branches_str,
                num_branches_pydriller,
                pydriller_branches_str
            )
            branch_data.append(commit_data)
            print(f"Commit {commit.hash[:8]} in {branch_name} - Multi-branch: {is_multi_branch}")
            ANALYZED_HASHES.add(commit.hash)
        else:
            # Commit already processed, but still track the branch relationship
            print(f"Commit {commit.hash[:8]} already processed, but found in {branch_name}")
    
    return branch_data

def commit_metrics(commit) -> tuple:
    try:
        return commit.files, commit.lines, commit.insertions, commit.deletions, \
               commit.dmm_unit_size, commit.dmm_unit_complexity, commit.dmm_unit_interfacing
    except:
        return None

def analyze_branch(repo_path, branch_names) -> list[list]:
    repo_data = []
    header = [
        'project_name', 'branch_name', 'has_agent_name', 'commit_hash', 'commit_date',
        'files', 'lines', 'insertions', 'deletions',
        'dmm_unit_size', 'dmm_unit_complexity', 'dmm_unit_interfacing',
        'is_multi_branch', 'num_branches_tracked', 'tracked_branches',
        'num_branches_pydriller', 'pydriller_branches'
    ]
    repo_data.append(header)
    
    for branch_name in branch_names:
        branch_data = branch_metrics(repo_path, branch_name)
        repo_data.extend(branch_data)
    
    return repo_data

def export_to_csv(repo_data):
    if len(repo_data) == 1:
        print("No data to export")
        return
    
    repo_name = repo_data[1][0]
    filename = f"{repo_name}.csv"
    
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerows(repo_data)
    
    print(f"Exported {len(repo_data)-1} commits to {filename}")

def export_multi_branch_summary(repo_name):
    """Export a summary of commits that appear in multiple branches"""
    multi_branch_commits = {k: v for k, v in COMMIT_BRANCH_MAP.items() if len(v) > 1}
    
    if not multi_branch_commits:
        print("No multi-branch commits found")
        return
    
    summary_filename = f"{repo_name}_multi_branch_summary.csv"
    with open(summary_filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(['commit_hash', 'num_branches', 'branches'])
        
        for commit_hash, branches in multi_branch_commits.items():
            writer.writerow([commit_hash, len(branches), "|".join(sorted(branches))])
    
    print(f"Multi-branch summary exported to {summary_filename}")
    print(f"Found {len(multi_branch_commits)} commits appearing in multiple branches")

def main():
    if len(sys.argv) != 2:
        print("Usage: python branch_commit_metrics.py <path_to_git_repositories>")
        sys.exit(1)
    
    paths = repository_paths()
    print(f"Found {len(paths)} repositories to analyze.")
    
    for repo_path in paths:
        branch_names = remote_branches(repo_path)
        
        # Clear global state for each repository
        ANALYZED_HASHES.clear()
        COMMIT_BRANCH_MAP.clear()
        
        repo_data = analyze_branch(repo_path, branch_names)
        export_to_csv(repo_data)
        
        # Export multi-branch summary
        if repo_data and len(repo_data) > 1:
            repo_name = repo_data[1][0]
            export_multi_branch_summary(repo_name)

if __name__ == "__main__":
    main()
