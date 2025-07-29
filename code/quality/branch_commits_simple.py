import csv
import sys
from pathlib import Path

from git import Repo as GitRepo
from pydriller import Repository

AGENT_NAME = 'codex'
ANALYZED_HASHES = set()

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
    attemps = 0
    for commit in Repository(repo_path, only_in_branch=branch_name, order='reverse').traverse_commits():
        # Check if the commit is unique to the branch
        if len(commit.branches) == 1 and '' in commit.branches:
            # If the commit has not been analyzed yet. The same commit can be in multiple branches.
            if commit.hash not in ANALYZED_HASHES:
                has_agent_name = AGENT_NAME in branch_name
                commit_date = commit.author_date.strftime("%Y-%m")
                metrics = commit_metrics(commit)
                if metrics is None:
                    print(f"Skipping commit {commit.hash} in branch {branch_name} due to missing metrics.")
                    continue
                commit_data = commit.project_name, branch_name, has_agent_name, commit.hash, commit_date, *metrics
                branch_data.append(commit_data)
                print(commit_data)
            ANALYZED_HASHES.add(commit.hash)
        else:
            # Skip commits that are not unique to the branch. Make execution much faster.
            attemps += 1
            if attemps == 10:
                break
    return branch_data

def commit_metrics(commit) -> tuple:
    try:
        return commit.files, commit.lines, commit.insertions, commit.deletions, \
            commit.dmm_unit_size, commit.dmm_unit_complexity, commit.dmm_unit_interfacing
    except:
        return None

def analyze_branch(repo_path, branch_names) -> list[list]:
    repo_data = []
    header = ['project_name', 'branch_name', 'has_agent_name', 'commit_hash', 'commit_date', 
              'files', 'lines', 'insertions', 'deletions',
              'dmm_unit_size', 'dmm_unit_complexity', 'dmm_unit_interfacing']
    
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

def main():
    
    if len(sys.argv) != 2:
        print("Usage: python branch_commit_metrics.py <path_to_git_repositories>")
        sys.exit(1)

    paths = repository_paths()
    print(f"Found {len(paths)} repositories to analyze.")
    for repo_path in paths:
        branch_names = remote_branches(repo_path)
        ANALYZED_HASHES.clear()
        repo_data = analyze_branch(repo_path, branch_names)
        export_to_csv(repo_data)

main()




