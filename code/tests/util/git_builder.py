import subprocess
import os
from datetime import datetime
from typing import List
from tests.util.churn_types import FileChange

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

    def _run_git_command(self, command: list, env: dict = None):
        """
        Runs a Git command in the repository's directory.
        
        Args:
            command: The Git command to run as a list of strings.
            env: Optional dictionary of environment variables for the command.
        """
        base_env = os.environ.copy()
        if env:
            base_env.update(env)
        
        subprocess.run(
            ['git'] + command, 
            cwd=self.repo_path, 
            check=True, 
            env=base_env,
            capture_output=True # Suppress stdout/stderr from appearing in test logs
        )

    def make_commit(self, changes: List[FileChange], author: str, date: datetime, message: str):
        """
        Creates a commit with a specific author, date, and a set of file changes.
        This can create, modify, or delete files.
        """
        staged_files = []
        for change in changes:
            file_path = os.path.join(self.repo_path, change.file_name)
            if change.content:
                # Create/overwrite file
                with open(file_path, 'w') as f:
                    f.write(change.content)
                staged_files.append(change.file_name)
            elif os.path.exists(file_path):
                # Delete file if content is empty and file exists
                os.remove(file_path)
                staged_files.append(change.file_name)

        if not staged_files:
            # Handle commits that might not change files but should still be recorded (e.g., empty commit)
            # For now, we assume a commit must have file changes.
            # If empty commits are needed, the command would be `git commit --allow-empty -m "message"`
            return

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
