import os
import subprocess
import sys

def is_git_repo(path):
    return os.path.isdir(os.path.join(path, '.git'))

def update_repo(repo_path):
    print(f"\nChecking repository: {repo_path}")
    try:
        # Fetch latest metadata (branches, commits, etc.)
        subprocess.run(['git', 'fetch'], cwd=repo_path, check=True)

        # Optionally pull the latest changes to update local branch
        subprocess.run(['git', 'pull'], cwd=repo_path, check=True)

        # Optional: show latest commit
        result = subprocess.run(['git', 'log', '-1', '--oneline'], cwd=repo_path, capture_output=True, text=True)
        print(f"Latest commit: {result.stdout.strip()}")

    except subprocess.CalledProcessError as e:
        print(f"Error updating repo at {repo_path}: {e}")

def update_all_repositories_in_directory(parent_directory):
    for entry in os.scandir(parent_directory):
        if entry.is_dir():
            repo_path = entry.path
            if is_git_repo(repo_path):
                update_repo(repo_path)
            else:
                print(f"Skipping non-repo: {repo_path}")

if __name__ == '__main__':
    # Replace this with the path to your directory containing the repos
    base_directory = sys.argv[1]
    update_all_repositories_in_directory(base_directory)

