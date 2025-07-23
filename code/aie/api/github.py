# code/aie/api/github.py
import requests
import time
from typing import List, Dict, Optional

class GitHubAPI:
    """A client for interacting with the GitHub API."""

    def __init__(self, token: Optional[str] = None):
        self.base_url = "https://api.github.com"
        self.session = requests.Session()
        self.session.headers.update({
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'AIE-Refactoring-Script'
        })
        if token:
            self.session.headers['Authorization'] = f'token {token}'

    def _handle_rate_limiting(self, response: requests.Response):
        """Checks for rate limit errors and waits if necessary."""
        if response.status_code == 403 and 'rate limit exceeded' in response.text.lower():
            print("Rate limit exceeded. Waiting for 60 seconds...")
            time.sleep(60)
            return True
        return False

    def _paginated_get(self, url: str, params: dict, max_results: int) -> List[Dict]:
        """Handles pagination for GET requests."""
        results = []
        while url and len(results) < max_results:
            response = self.session.get(url, params=params)
            
            if self._handle_rate_limiting(response):
                continue # Retry the request

            response.raise_for_status()
            data = response.json()
            
            items = data.get('items', data if isinstance(data, list) else [])
            results.extend(items)
            
            url = response.links.get('next', {}).get('url')
            params = {} # Params are only for the first request
        
        return results[:max_results]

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
