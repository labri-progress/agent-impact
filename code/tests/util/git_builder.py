import subprocess
import os
from datetime import datetime
from typing import List
from tests.util.scenario_types import FileState


class GitRepoBuilder:
    """A helper class to programmatically build a Git repository for testing."""

    def __init__(self, repo_path: str):
        """Initializes or re-initializes a Git repository at the given path."""
        self.repo_path = repo_path
        if not os.path.exists(self.repo_path):
            os.makedirs(self.repo_path)

        # Initialize a new git repository
        self._run_git_command(['init'])
        # Set a default user, can be overridden by make_commit
        self._run_git_command(['config', 'user.name', 'Test Runner'])
        self._run_git_command(['config', 'user.email', 'runner@example.com'])
        # Set the default branch name to 'main'
        self._run_git_command(['config', 'init.defaultBranch', 'main'])
        self._run_git_command(['checkout', '-b', 'main'])


    def _run_git_command(self, command: list, env: dict = None, check: bool = True):
        """
        Runs a Git command in the repository's directory.

        Args:
            command: The Git command to run as a list of strings.
            env: Optional dictionary of environment variables for the command.
        """
        base_env = os.environ.copy()
        if env:
            base_env.update(env)

        result = subprocess.run(
            ['git'] + command,
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            check=check,
            env=base_env,
            encoding='utf-8',
            errors='ignore'
        )
        if check and result.returncode != 0:
            raise subprocess.CalledProcessError(
                result.returncode, ['git'] + command, output=result.stdout, stderr=result.stderr)
        return result.stdout.strip()

    def make_commit(self, changes: List[FileState], author: str, date: datetime, message: str):
        """
        Creates a commit with a specific author, date, and a set of file changes.
        This can create, modify, or delete files.
        """
        staged_files = []
        for change in changes:
            file_path = os.path.join(self.repo_path, change.file_name)
            if change.content is not None:
                # Create/overwrite file
                os.makedirs(os.path.dirname(file_path), exist_ok=True)
                with open(file_path, 'w') as f:
                    f.write(change.content)
                staged_files.append(change.file_name)
            elif os.path.exists(file_path):
                # Delete file if content is None and file exists
                os.remove(file_path)
                staged_files.append(change.file_name)

        if not staged_files:
             # Allow empty commits for branching
            self._run_git_command(['commit', '--allow-empty', '-m', message])
            return self._run_git_command(['rev-parse', 'HEAD'])


        # Stage all changed files
        self._run_git_command(['add'] + staged_files)

        # Set environment variables for author/committer to ensure determinism
        author_name, author_email = author.split(' <')
        author_email = author_email[:-1]

        commit_env = {
            "GIT_AUTHOR_NAME": author_name,
            "GIT_AUTHOR_EMAIL": author_email,
            "GIT_AUTHOR_DATE": date.isoformat(),
            "GIT_COMMITTER_NAME": author_name,
            "GIT_COMMITTER_EMAIL": author_email,
            "GIT_COMMITTER_DATE": date.isoformat(),
        }

        # Create the commit with the specified message and overridden date/author
        self._run_git_command(['commit', '-m', message], env=commit_env)
        commit_hash = self._run_git_command(['rev-parse', 'HEAD'])

        return commit_hash

    def create_branch(self, branch_name: str):
        """Creates and checks out a new branch."""
        self._run_git_command(['checkout', '-b', branch_name])

    def checkout_branch(self, branch_name: str):
        """Checks out an existing branch."""
        self._run_git_command(['checkout', branch_name])
