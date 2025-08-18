# code/aie/git/repository.py
import os
import subprocess
from datetime import datetime
from typing import List, Dict, Set, Optional

from .commit_hash import is_valid


class GitRepository:
    """A wrapper for a local Git repository."""

    def __init__(self, repo_path: str):
        if not os.path.isdir(os.path.join(repo_path, '.git')):
            raise ValueError(f"{repo_path} is not a valid Git repository.")
        self.repo_path = repo_path

    def run_command(self, command: List[str], check: bool = True) -> str:
        """Runs a Git command and returns its stdout."""
        # print(f"DEBUG: git {' '.join(command)}")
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
                print(
                    f"Error running git command {' '.join(command)} in {self.repo_path}: {e.stderr.strip()}")
            return ""

    def get_main_branch_name(self) -> str:
        """Determines the main branch name (e.g., main, master)."""
        remote_head = self.run_command(
            ['symbolic-ref', 'refs/remotes/origin/HEAD'], check=False)
        if remote_head:
            return remote_head.split('/')[-1].strip()

        for branch in ['main', 'master', 'develop']:
            # Check for local branch
            verify_local_cmd = ['show-ref', '--verify',
                                '--quiet', f'refs/heads/{branch}']
            if self.run_command(verify_local_cmd) != "":
                return branch
            # Check for remote branch
            verify_remote_cmd = ['show-ref', '--verify',
                                 '--quiet', f'refs/remotes/origin/{branch}']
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

    def get_commit_info(self, include_merges: bool = False, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None, all_branches: bool = True, filter_orphan_commits: bool = False) -> List[Dict]:
        """
        Gets commit information.
        By default, it gets information from all branches.
        If all_branches is False, it gets information from the current branch only.
        """
        repo_name = os.path.basename(self.repo_path)
        # print(f"  [DEBUG][{repo_name}] get_commit_info called with:")
        # print(f"  [DEBUG] path:{self.repo_path}]")
        # print(f"    - include_merges: {include_merges}")
        # print(f"    - start_date: {start_date}")
        # print(f"    - end_date: {end_date}")
        # print(f"    - all_branches: {all_branches}")
        # print(f"    - filter_orphan_commits: {filter_orphan_commits}")

        main_branch = self.get_main_branch_name()
        is_remote = len(self.run_command(["remote"]).strip()) > 0
        main_commits_output = self.run_command(['rev-list', f'origin/{main_branch}' if is_remote else main_branch, '--'])
        main_commits = set(main_commits_output.strip().split('\n')) if main_commits_output else set()

        log_command = [
            'log', '--pretty=format:%H|%P|%an|%ae|%ad|%B', '--date=iso'
        ]
        if all_branches:
            log_command.append('--all')
        
        if not include_merges:
            log_command.append('--no-merges')
        
        if start_date:
            log_command.append(f'--since={start_date.isoformat()}')
        if end_date:
            log_command.append(f'--until={end_date.isoformat()}')

        log_output = self.run_command(log_command)
        if not log_output:
            return []

        commits = []
        current_commit = None
        seen_hashes: Set[str] = set()

        for line in log_output.split('\n'):
            if '|' in line and len(line.split('|')) >= 5:
                if current_commit and current_commit['hash'] not in seen_hashes:
                    commits.append(current_commit)
                    # print("adding a new commit")
                    seen_hashes.add(current_commit['hash'])

                parts = line.split('|', 5)
                commit_hash = parts[0].strip()

                if not is_valid(commit_hash) or commit_hash in seen_hashes:
                    current_commit = None
                    # print("commit hash not valid")
                    continue

                parent_hashes = parts[1].strip().split()

                try:
                    date_obj = datetime.strptime(
                        parts[4].strip(), '%Y-%m-%d %H:%M:%S %z')
                except ValueError:
                    # print(f"VALUE ERROR!! on date: {parts[4]}")
                    current_commit = None
                    continue

                current_commit = {
                    'hash': commit_hash,
                    'parents': parent_hashes,
                    'author': parts[2],
                    'email': parts[3],
                    'date': date_obj,
                    'message': parts[5] if len(parts) > 5 else '',
                    'in_main_branch': commit_hash in main_commits
                }
            elif current_commit:
                current_commit['message'] += '\n' + line

        if current_commit and current_commit['hash'] not in seen_hashes:
            commits.append(current_commit)

        if filter_orphan_commits:
            commits = self._filter_orphan_commits(commits)
        # print("!!!!!!!!! final commit length: ", len(commits))
        return commits

    def get_commit_stats(self, include_merges: bool = False, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None, all_branches: bool = True, filter_orphan_commits: bool = False) -> List[Dict]:
        """
        Gets commit statistics, including lines added and removed.
        Does everything of get_commits_info but with added lines and removed.
        """
        log_command = [
            'log', '--pretty=format:"%H|%P|%an|%ae|%ad"', '--shortstat', '--date=iso']
        if all_branches:
            log_command.append('--all')
        if not include_merges:
            log_command.append('--no-merges')
        if start_date:
            log_command.append(f'--since={start_date.isoformat()}')
        if end_date:
            log_command.append(f'--until={end_date.isoformat()}')

        log_output = self.run_command(log_command)
        if not log_output:
            return []

        commits = []
        current_commit = None

        for line in log_output.split('\n'):
            if '|' in line and len(line.split('|')) >= 4:
                if current_commit:
                    commits.append(current_commit)

                parts = line.split('|', 4)
                commit_hash = parts[0].strip()

                if not is_valid(commit_hash):
                    current_commit = None
                    continue

                parent_hashes = parts[1].strip().split()

                try:
                    date_obj = datetime.strptime(
                        parts[4].strip(), '%Y-%m-%d %H:%M:%S %z')
                except ValueError:
                    current_commit = None
                    continue

                current_commit = {
                    'hash': commit_hash,
                    'parents': parent_hashes,
                    'author': parts[2],
                    'email': parts[3],
                    'date': date_obj,
                    'added_lines': 0,
                    'deleted_lines': 0,
                }
            elif current_commit and ('insertion' in line or 'deletion' in line):
                parts = line.strip().split(',')
                for part in parts:
                    part = part.strip()
                    if 'insertion' in part:
                        current_commit['added_lines'] = int(part.split(' ')[0])
                    elif 'deletion' in part:
                        current_commit['deleted_lines'] = int(
                            part.split(' ')[0])

        if current_commit:
            commits.append(current_commit)

        if filter_orphan_commits:
            commits = self._filter_orphan_commits(commits)

        return commits

    def get_github_url(self) -> str:
        """Gets the GitHub URL of the repository."""
        remote_url = self.run_command(['remote', 'get-url', 'origin'])
        if not remote_url:
            return ""

        if remote_url.startswith('git@github.com:'):
            repo_part = remote_url.replace(
                'git@github.com:', '').replace('.git', '')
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
            check=False  # This can fail if the file is not in git history
        )
        if output:
            return int(output.splitlines()[-1])
        return None

    def get_file_modification_count(self, file_path: str) -> int:
        """Counts the number of commits that have modified a file."""
        # We subtract 1 because the first commit is the addition
        output = self.run_command(
            ['log', '--format=%H', '--', file_path],
            check=False  # This can fail if the file is not in git history
        )
        if output:
            return max(0, len(output.splitlines()) - 1)
        return 0

    def get_file_history_metrics(self, file_paths: Optional[List[str]] = None) -> Dict[str, Dict[str, int]]:
        """
        Gets add timestamp and modification count for files in the repository.
        If file_paths is provided, metrics are returned only for those files,
        processed in chunks to avoid "argument list too long" errors.
        Otherwise, it processes all files in the repository.

        Args:
            file_paths: An optional list of file paths to restrict the search to.

        Returns:
            A dictionary where keys are file paths and values are dictionaries
            with 'added_timestamp' and 'modifications' keys.
        """
        all_file_metrics: Dict[str, Dict[str, int]] = {}

        # Initialize metrics for all requested files
        if file_paths:
            for path in file_paths:
                all_file_metrics[path] = {
                    'added_timestamp': None, 'modifications': 0}

        base_log_command = [
            'log', '--all', '--pretty=format:"%H %ct"', '--name-status', '--no-merges', '--no-renames'
        ]

        def process_log_output(log_output: str, metrics_dict: Dict):
            lines = log_output.splitlines()
            current_commit_hash = None
            current_commit_timestamp = None
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                if line.startswith('"') and line.endswith('"'):
                    parts = line.strip('"').split(' ')
                    if len(parts) == 2:
                        current_commit_hash, current_commit_timestamp = parts[0], int(
                            parts[1])
                    continue
                if current_commit_hash and current_commit_timestamp:
                    parts = line.split('\t', 1)
                    if len(parts) == 2:
                        status, file_path = parts[0], parts[1]
                        if file_path in metrics_dict:
                            if status == 'A' and metrics_dict[file_path]['added_timestamp'] is None:
                                metrics_dict[file_path]['added_timestamp'] = current_commit_timestamp
                            metrics_dict[file_path]['modifications'] += 1

        if not file_paths:
            # Process the entire repository
            log_output = self.run_command(base_log_command)
            if log_output:
                # First pass to discover all files and initialize metrics
                temp_metrics = {}
                process_log_output(log_output, temp_metrics)
                all_file_metrics = temp_metrics
        else:
            # Process in chunks to avoid arg length limits
            CHUNK_SIZE = 500
            for i in range(0, len(file_paths), CHUNK_SIZE):
                chunk = file_paths[i:i + CHUNK_SIZE]
                log_command = base_log_command + ['--'] + chunk
                log_output = self.run_command(log_command)
                if log_output:
                    process_log_output(log_output, all_file_metrics)

        # Adjust modification count for all processed files
        for file_path, metrics in all_file_metrics.items():
            if metrics['added_timestamp'] is not None and metrics['modifications'] > 0:
                all_file_metrics[file_path]['modifications'] = max(
                    0, metrics['modifications'] - 1)

        return all_file_metrics

    def get_file_content_from_blob(self, file_path: str) -> Optional[str]:
        """Gets the content of a file directly from the Git index (blob)."""
        # Use git show :<path> to get content from the index
        # This assumes populate_index() has been called.
        try:
            content = self.run_command(['show', f':{file_path}'], check=False)
            return content if content else None
        except Exception:
            return None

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

    def get_raw_diff_tree(self, commit_hash: str, parent_hash: Optional[str] = None, detect_renames: bool = False, ignore_whitespaces: bool = True) -> str:
        """
        Gets the raw diff-tree output for a commit.

        Args:
            commit_hash: The hash of the commit to diff.
            parent_hash: The parent to diff against. If None, it's a root commit.

        Returns:
            The raw string output of the git diff-tree command.
        """
        command = ["diff-tree", "--patch", "--no-commit-id", "-r"]
        if ignore_whitespaces:
            command.append("--ignore-all-space")
        if detect_renames:
            command.append("--find-renames")
        if parent_hash:
            command.extend([parent_hash, commit_hash])
        else:
            # This is a root commit
            command.extend(['--root', commit_hash])

        return self.run_command(command)

    def deepen_shallow_history(self) -> str:
        """
        If the repository is a shallow clone, this fetches the immediate parent
        for all commits that currently have no parents, effectively "deepening"
        the history by one level. This is crucial for fixing diffs on the
        earliest commits in a shallow clone.

        Returns:
            A string indicating the result: 'DEEPENED', 'NOT_SHALLOW', or 'DEEPEN_FAILED'.
        """
        shallow_file = os.path.join(self.repo_path, '.git', 'shallow')
        if os.path.exists(shallow_file):
            print(f"Deepening shallow repository at {self.repo_path}...")
            try:
                # Using subprocess directly to ensure we can catch errors robustly
                result = subprocess.run(
                    ['git', 'fetch', '--deepen=1'],
                    cwd=self.repo_path,
                    capture_output=True,
                    text=True,
                    check=True,
                    encoding='utf-8',
                    errors='ignore'
                )
                # Check stderr for "unshallowing" message from Git
                if 'unshallowing' in result.stderr.lower():
                    print("Deepening complete.")
                    return 'DEEPENED'
                else:
                    # This can happen if the repo is shallow but already has full history
                    print(
                        "Skipping deepening: Repository is shallow but no new commits were fetched.")
                    return 'NOT_SHALLOW'
            except subprocess.CalledProcessError as e:
                print(
                    f"Error deepening repository at {self.repo_path}: {e.stderr.strip()}")
                return 'DEEPEN_FAILED'
        else:
            return 'NOT_SHALLOW'

    def _filter_orphan_commits(self, commits: List[Dict]) -> List[Dict]:
        """
        Filters out commits that have no parents.
        This is useful for ignoring the initial commit or the first commit in a shallow clone.
        """
        print("!!!!filter before:", len(commits))
        filtered_commits = [c for c in commits if c.get('parents')]
        if len(filtered_commits) < len(commits):
            print(
                f"Filtered out {len(commits) - len(filtered_commits)} orphan commits in {self.repo_path}.")
        return filtered_commits
