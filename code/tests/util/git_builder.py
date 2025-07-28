import subprocess
import os
from datetime import datetime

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

    def make_commit(self, file_name: str, content: str, author: str, date: datetime, message: str):
        """
        Creates a file (or overwrites it) and commits it with a specific
        author and date, allowing for precise history creation.
        """
        # Write the file content
        with open(os.path.join(self.repo_path, file_name), 'w') as f:
            f.write(content)

        # Stage the file
        self._run_git_command(['add', file_name])

        # Set environment variables for author/committer to ensure determinism
        # This is the key to controlling the commit's timestamp and author.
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

    def delete_file_and_commit(self, file_name: str, author: str, date: datetime, message: str):
        """Deletes a file and commits the deletion."""
        os.remove(os.path.join(self.repo_path, file_name))
        self._run_git_command(['add', file_name])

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
        self._run_git_command(['commit', '-m', message], env=commit_env)
