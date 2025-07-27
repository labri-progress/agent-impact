# code/aie/api/github.py
import os
import configparser
import requests
import time
import threading
from collections import deque
from typing import List, Dict, Optional
from datetime import datetime

def get_github_tokens() -> List[str]:
    """
    Retrieves GitHub tokens from an environment variable or a config file.
    The primary source is the AIE_GITHUB_TOKENS environment variable, which
    should contain a comma-separated list of tokens.
    If the environment variable is not set, it falls back to 'config/tokens.ini'.
    """
    # 1. Try environment variable first
    env_tokens = os.environ.get("AIE_GITHUB_TOKENS")
    if env_tokens:
        tokens = [token.strip() for token in env_tokens.split(',')]
        if tokens:
            print("Loaded GitHub tokens from AIE_GITHUB_TOKENS environment variable.")
            return tokens

    # 2. Fallback to config file
    config_path = os.path.join(os.path.dirname(__file__), '..', '..', 'config', 'tokens.ini')
    if not os.path.exists(config_path):
        print("Warning: No AIE_GITHUB_TOKENS env var and config/tokens.ini not found.")
        return []

    config = configparser.ConfigParser()
    try:
        config.read(config_path)
        tokens_str = config.get('github', 'tokens', fallback='')
        if tokens_str:
            tokens = [token.strip() for token in tokens_str.strip().split('\n') if token.strip()]
            if tokens:
                print(f"Loaded {len(tokens)} GitHub tokens from {config_path}.")
                return tokens
    except Exception as e:
        print(f"Error reading tokens from {config_path}: {e}")

    return []


class RepositoryTooLargeError(Exception):
    """Custom exception for when a repository is too large for the API."""
    pass

class TokenPool:
    """Manages a pool of GitHub tokens to distribute API requests and handle rate limits."""
    def __init__(self, tokens: Optional[List[str]] = None):
        if tokens is None:
            tokens = get_github_tokens()
        
        self.tokens = deque(tokens)
        self.lock = threading.Lock()
        self.rate_limits = {token: {'remaining': 5000, 'reset_time': time.time() + 3600} for token in tokens}

    def get_token(self) -> Optional[str]:
        """Gets the next available token with rate limiting awareness."""
        with self.lock:
            if not self.tokens:
                return None

            for _ in range(len(self.tokens)):
                token = self.tokens.popleft()
                self.tokens.append(token)

                reset_time = self.rate_limits[token].get('reset_time', 0)
                remaining = self.rate_limits[token].get('remaining', 1)

                if time.time() > reset_time:
                    return token
                
                if remaining > 50:  # Keep a buffer
                    return token
            
            best_token = min(self.rate_limits, key=lambda t: self.rate_limits[t]['reset_time'])
            wait_time = self.rate_limits[best_token]['reset_time'] - time.time()
            if wait_time > 0:
                print(f"All tokens are rate-limited. Waiting for {wait_time:.1f}s...")
                time.sleep(wait_time)
            return best_token

    def update_rate_limit(self, token: str, response_headers: dict):
        """Updates rate limit information for a token from response headers."""
        with self.lock:
            if 'X-RateLimit-Remaining' in response_headers:
                self.rate_limits[token] = {
                    'remaining': int(response_headers['X-RateLimit-Remaining']),
                    'reset_time': int(response_headers['X-RateLimit-Reset'])
                }

class GitHubAPI:
    """A client for interacting with the GitHub API, with token pooling and rate limit handling."""

    def __init__(self, tokens: Optional[List[str]] = None):
        self.base_url = "https://api.github.com"
        self.session = requests.Session()
        self.session.headers.update({
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'AIE-Refactoring-Script'
        })
        self.token_pool = TokenPool(tokens)

    def print_rate_limit_status(self):
        """Prints the current rate limit status for all tokens in the pool."""
        print("\n📊 Rate Limit Status:")
        if not self.token_pool.tokens:
            print("  - No tokens loaded.")
            return

        for token in self.token_pool.tokens:
            token_short = f"{token[:8]}...{token[-4:]}"
            limits = self.token_pool.rate_limits.get(token, {})
            remaining = limits.get('remaining', 'N/A')
            reset_time_ts = limits.get('reset_time', 0)
            reset_time_str = datetime.fromtimestamp(reset_time_ts).strftime('%H:%M:%S') if reset_time_ts else 'N/A'
            
            print(f"  - Token {token_short}: {remaining} requests remaining (resets at {reset_time_str})")
        print("")

    def _make_request(self, method: str, url: str, **kwargs) -> requests.Response:
        """Makes an HTTP request, handling token selection and rate limiting."""
        token = self.token_pool.get_token()
        if not token:
            raise ValueError("No GitHub tokens available. Set AIE_GITHUB_TOKENS or create config/tokens.ini.")

        headers = kwargs.get('headers', {})
        headers['Authorization'] = f'token {token}'
        kwargs['headers'] = headers

        response = self.session.request(method, url, **kwargs)
        self.token_pool.update_rate_limit(token, response.headers)

        if response.status_code == 403 and 'rate limit' in response.text.lower():
            print("Rate limit hit. The token pool will handle waiting.")
            token = self.token_pool.get_token()
            headers['Authorization'] = f'token {token}'
            response = self.session.request(method, url, **kwargs)

        response.raise_for_status()
        return response

    def _paginated_get(self, url: str, params: dict, max_results: int) -> List[Dict]:
        """Handles pagination for GET requests."""
        results = []
        while url and len(results) < max_results:
            response = self._make_request('get', url, params=params)
            data = response.json()
            
            items = data.get('items', data if isinstance(data, list) else [])
            results.extend(items)
            
            url = response.links.get('next', {}).get('url')
            params = {}  # Params are only for the first request
        
        return results[:max_results]

    def get_file_list_by_api(self, owner: str, repo: str) -> List[str]:
        """
        Gets a repository's file list using the Git Trees API.

        Args:
            owner: The repository owner.
            repo: The repository name.

        Returns:
            A list of file paths.
        
        Raises:
            RepositoryTooLargeError: If the API response is truncated.
            requests.exceptions.HTTPError: For other API errors.
        """
        api_url = f"{self.base_url}/repos/{owner}/{repo}/git/trees/HEAD"
        print(f"Attempting to get file list for '{owner}/{repo}' via API...")
        
        response = self._make_request('get', api_url, params={'recursive': '1'})
        
        tree_data = response.json()

        if tree_data.get('truncated', False):
            raise RepositoryTooLargeError(f"Repository {owner}/{repo} is too large to list files via the API.")

        return [
            item['path'] for item in tree_data.get('tree', [])
            if item['type'] == 'blob'
        ]

    def search_commits(self, query: str, max_results: int = 1000) -> List[Dict]:
        """Searches for commits."""
        url = f"{self.base_url}/search/commits"
        params = {'q': query, 'per_page': 100}
        # Special header for commit search
        self.session.headers['Accept'] = 'application/vnd.github.cloak-preview+json'
        results = self._paginated_get(url, params, max_results)
        # Reset header to default
        self.session.headers['Accept'] = 'application/vnd.github.v3+json'
        return results

    def search_pull_requests(self, query: str, max_results: int = 1000) -> List[Dict]:
        """Searches for pull requests (via issues search)."""
        url = f"{self.base_url}/search/issues"
        params = {'q': f'type:pr {query}', 'per_page': 100}
        return self._paginated_get(url, params, max_results)
