# code/aie/git/repository.py
import os
import re
import subprocess
from datetime import datetime
from typing import List, Dict, Set, Optional

class GitRepository:
    """A wrapper for a local Git repository."""

    def __init__(self, repo_path: str):
        if not os.path.isdir(os.path.join(repo_path, '.git')):
            raise ValueError(f"{repo_path} is not a valid Git repository.")
        self.repo_path = repo_path

    def run_command(self, command: List[str], check: bool = True) -> str:
        """Runs a Git command and returns its stdout."""
        try:
            result = subprocess.run(
                ['git'] + command,
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                check=check,
                encoding='utf-8',
                errors='ignore'
            )
            return result.stdout.strip()
        except subprocess.CalledProcessError as e:
            # Don't print for verify commands, they are expected to fail sometimes
            if '--verify' not in command and check:
                print(f"Error running git command {' '.join(command)} in {self.repo_path}: {e.stderr.strip()}")
            return ""

    def get_main_branch_name(self) -> str:
        """Determines the main branch name (e.g., main, master)."""
        remote_head = self.run_command(['symbolic-ref', 'refs/remotes/origin/HEAD'])
        if remote_head:
            return remote_head.split('/')[-1].strip()
        
        for branch in ['main', 'master', 'develop']:
            # Check for local branch
            verify_local_cmd = ['show-ref', '--verify', '--quiet', f'refs/heads/{branch}']
            if self.run_command(verify_local_cmd) != "":
                return branch
            # Check for remote branch
            verify_remote_cmd = ['show-ref', '--verify', '--quiet', f'refs/remotes/origin/{branch}']
            if self.run_command(verify_remote_cmd) != "":
                return branch
        return 'main'

    def get_branch_commits(self, branch_name: str) -> Set[str]:
        """Gets all commit hashes for a given branch."""
        # Try local then remote ref
        for ref in [branch_name, f'origin/{branch_name}']:
            commits_output = self.run_command(['rev-list', ref, '--'])
            if commits_output:
                return set(commits_output.strip().split('\n'))
        return set()

    def get_commit_info(self, include_merges: bool = False) -> List[Dict]:
        """Gets commit information from all branches."""
        main_branch = self.get_main_branch_name()
        main_commits = self.get_branch_commits(main_branch)

        log_command = ['log', '--all', '--pretty=format:%H|%an|%ae|%ad|%B', '--date=iso']
        if not include_merges:
            log_command.append('--no-merges')
        
        log_output = self.run_command(log_command)
        if not log_output:
            return []

        commits = []
        current_commit = None
        seen_hashes: Set[str] = set()

        for line in log_output.split('\n'):
            if '|' in line and len(line.split('|')) >= 4:
                if current_commit and current_commit['hash'] not in seen_hashes:
                    commits.append(current_commit)
                    seen_hashes.add(current_commit['hash'])

                parts = line.split('|', 4)
                commit_hash = parts[0].strip()

                if not re.match(r'^[a-f0-9]{40}$', commit_hash) or commit_hash in seen_hashes:
                    current_commit = None
                    continue

                try:
                    date_obj = datetime.fromisoformat(parts[3].replace(' ', 'T', 1))
                except ValueError:
                    current_commit = None
                    continue

                current_commit = {
                    'hash': commit_hash,
                    'author': parts[1],
                    'email': parts[2],
                    'date': date_obj,
                    'message': parts[4] if len(parts) > 4 else '',
                    'in_main_branch': commit_hash in main_commits
                }
            elif current_commit:
                current_commit['message'] += '\n' + line

        if current_commit and current_commit['hash'] not in seen_hashes:
            commits.append(current_commit)
            
        return commits

    def get_github_url(self) -> str:
        """Gets the GitHub URL of the repository."""
        remote_url = self.run_command(['remote', 'get-url', 'origin'])
        if not remote_url:
            return ""
        
        if remote_url.startswith('git@github.com:'):
            repo_part = remote_url.replace('git@github.com:', '').replace('.git', '')
            return f"https://github.com/{repo_part}"
        
        if 'github.com' in remote_url:
            url = remote_url.replace('.git', '')
            if '@github.com' in url:
                parts = url.split('@github.com')
                if len(parts) == 2:
                    return f"https://github.com{parts[1]}"
            return url
        return ""

    def checkout_file(self, file_path: str):
        """Checks out a specific file from the index."""
        self.run_command(['checkout', '--', file_path])

    def populate_index(self):
        """Populates the index with HEAD for file operations."""
        self.run_command(['read-tree', 'HEAD'])

    def get_file_add_timestamp(self, file_path: str) -> Optional[int]:
        """Gets the Unix timestamp of the first commit where the file was added."""
        # --diff-filter=A shows only added files
        # We get the last line in case the file was deleted and re-added
        output = self.run_command(
            ['log', '--diff-filter=A', '--format=%ct', '--', file_path],
            check=False # This can fail if the file is not in git history
        )
        if output:
            return int(output.splitlines()[-1])
        return None

    def get_file_modification_count(self, file_path: str) -> int:
        """Counts the number of commits that have modified a file."""
        # We subtract 1 because the first commit is the addition
        output = self.run_command(
            ['log', '--format=%H', '--', file_path],
            check=False # This can fail if the file is not in git history
        )
        if output:
            return max(0, len(output.splitlines()) - 1)
        return 0

    def set_remote_url(self, remote_name: str, url: str):
        """Sets the URL for a given remote."""
        self.run_command(['remote', 'set-url', remote_name, url])

    def fetch(self, remote_name: str = 'origin', prune: bool = True):
        """Fetches from a remote."""
        command = ['fetch', remote_name]
        if prune:
            command.append('--prune')
        self.run_command(command)

    def pull(self, remote_name: str = 'origin', branch_name: str = None):
        """Pulls changes from a remote."""
        if not branch_name:
            branch_name = self.get_main_branch_name()
        self.run_command(['pull', remote_name, branch_name])