# code/aie/utils/cloning.py
import os
import subprocess
import time
import random
from urllib.parse import urlparse
from aie.git.repository import GitRepository

def _inject_pat(url: str, token: str) -> str:
    """Injects a personal access token into a GitHub URL."""
    if not token:
        return url
    parsed = urlparse(url.strip())
    if "github.com" in parsed.netloc:
        # Ensure the path is included correctly
        return f"https://{token}@{parsed.netloc}{parsed.path}"
    return url

def clone_repo(repo_url: str, dest_path: str, token: str = None, shallow: bool = False, partial: bool = False, no_checkout: bool = False, max_retries: int = 3):
    """
    Clones a repository with various strategies.

    Args:
        repo_url: The URL of the repository to clone.
        dest_path: The local directory to clone into.
        token: Optional GitHub personal access token.
        shallow: If True, performs a shallow clone (--depth 1).
        partial: If True, performs a partial clone (--filter=blob:none).
        no_checkout: If True, performs a clone with --no-checkout.
        max_retries: Number of times to retry on failure.
    """
    if os.path.exists(dest_path):
        print(f"Skipping clone: {dest_path} already exists.")
        return

    repo_url_with_auth = _inject_pat(repo_url, token)
    
    clone_command = ['git', 'clone']
    if shallow:
        clone_command.extend(['--depth', '1'])
    if partial:
        clone_command.append('--filter=blob:none')
    if no_checkout:
        clone_command.append('--no-checkout')
    
    clone_command.extend([repo_url_with_auth, dest_path])

    for attempt in range(1, max_retries + 1):
        try:
            subprocess.run(
                clone_command,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            print(f"Successfully cloned {repo_url} to {dest_path}")
            return
        except subprocess.CalledProcessError:
            if attempt < max_retries:
                wait_time = 2 ** attempt + random.uniform(0, 1)
                print(f"Clone failed. Retrying in {wait_time:.1f}s...")
                time.sleep(wait_time)
            else:
                print(f"Failed to clone {repo_url} after {max_retries} attempts.")
                break

def update_repo(repo_path: str, repo_url: str, token: str = None):
    """
    Pulls the latest changes for an existing repository.
    
    Args:
        repo_path: The local path to the repository.
        repo_url: The canonical URL of the repository (for auth injection).
        token: Optional GitHub personal access token.
    """
    if not os.path.isdir(os.path.join(repo_path, '.git')):
        print(f"Skipping update: {repo_path} is not a valid Git repository.")
        return
    
    print(f"Updating repository: {repo_path}")
    try:
        repo = GitRepository(repo_path)
        
        # Update remote URL with auth token to ensure access
        if token:
            authed_url = _inject_pat(repo_url, token)
            repo.set_remote_url('origin', authed_url)
        
        # Fetch and pull
        repo.fetch('origin')
        repo.pull('origin')
        
        print(f"Successfully updated {repo_path}")

    except Exception as e:
        print(f"Error updating {repo_path}: {e}")
