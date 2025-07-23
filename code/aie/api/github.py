# code/aie/api/github.py
import requests
import time
import threading
from collections import deque
from typing import List, Dict, Optional

class RepositoryTooLargeError(Exception):
    """Custom exception for when a repository is too large for the API."""
    pass

class TokenPool:
    """Manages a pool of GitHub tokens to distribute API requests and handle rate limits."""
    def __init__(self, tokens: List[str]):
        self.tokens = deque(tokens)
        self.lock = threading.Lock()
        self.rate_limits = {token: {'remaining': 5000, 'reset_time': time.time() + 3600} for token in tokens}

    def get_token(self) -> str:
        """Gets the next available token with rate limiting awareness."""
        with self.lock:
            for _ in range(len(self.tokens)):
                token = self.tokens.popleft()
                self.tokens.append(token)

                reset_time = self.rate_limits[token].get('reset_time', 0)
                remaining = self.rate_limits[token].get('remaining', 1)

                if time.time() > reset_time:
                    # Rate limit has reset, this token is good to use
                    return token
                
                if remaining > 50:  # Keep a buffer
                    return token
            
            # If all tokens are rate-limited, wait for the one that resets soonest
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

    def __init__(self, tokens: List[str]):
        if not tokens:
            raise ValueError("At least one GitHub token is required.")
        self.base_url = "https://api.github.com"
        self.session = requests.Session()
        self.session.headers.update({
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'AIE-Refactoring-Script'
        })
        self.token_pool = TokenPool(tokens)

    def _make_request(self, method: str, url: str, **kwargs) -> requests.Response:
        """Makes an HTTP request, handling token selection and rate limiting."""
        token = self.token_pool.get_token()
        headers = kwargs.get('headers', {})
        headers['Authorization'] = f'token {token}'
        kwargs['headers'] = headers

        response = self.session.request(method, url, **kwargs)
        self.token_pool.update_rate_limit(token, response.headers)

        if response.status_code == 403 and 'rate limit' in response.text.lower():
            # This will trigger the wait logic in get_token on the next call
            print("Rate limit hit. The token pool will handle waiting.")
            # We can retry once immediately after waiting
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
