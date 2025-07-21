#!/usr/bin/env python3
"""
GitHub PR Search by Branch Pattern
Searches for Pull Requests across all accessible repositories by branch name patterns.
"""

import requests
import json
import sys
import csv
from typing import List, Dict, Optional
from urllib.parse import quote
from io import StringIO

class GitHubPRSearcher:
    def __init__(self, token: str):
        """
        Initialize with GitHub personal access token.
        
        Args:
            token: GitHub personal access token with appropriate permissions
        """
        self.token = token
        self.base_url = "https://api.github.com"
        self.headers = {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json"
        }

    def _format_pr_results(self, items: List[Dict]) -> List[Dict]:
        """Format API response items into clean PR data."""
        formatted_prs = []
        
        for item in items:
            # Extract repository info from URL
            repo_url = item.get("repository_url", "")
            repo_parts = repo_url.split("/")
            repo_name = f"{repo_parts[-2]}/{repo_parts[-1]}" if len(repo_parts) >= 2 else "unknown"
            
            formatted_pr = {
                "number": item.get("number"),
                "title": item.get("title"),
                "repository": repo_name,
                "state": item.get("state"),
                "url": item.get("html_url"),
                "created_at": item.get("created_at"),
                "updated_at": item.get("updated_at"),
                "user": item.get("user", {}).get("login", "unknown"),
                # Note: branch names aren't directly available in search results
                # Would need additional API call to get PR details for branch names
            }
            formatted_prs.append(formatted_pr)
    
    def search_prs_by_branch_pattern(
        self, 
        branch_pattern: str, 
        state: str = "open", 
        org: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict]:
        """
        Search for PRs by branch name pattern.
        
        Args:
            branch_pattern: Branch pattern (e.g., "feature/*", "*-dev", "hotfix/*")
            state: PR state ("open", "closed", "all")
            org: Optional organization to limit search to
            limit: Maximum number of results to return
            
        Returns:
            List of PR dictionaries with relevant information
        """
        # Build search query
        query_parts = [
            "type:pr",
            f"head:{branch_pattern}",
        ]
        
        if state != "all":
            query_parts.append(f"state:{state}")
            
        if org:
            query_parts.append(f"org:{org}")
        
        query = "+".join(query_parts)
        
        # Make API request
        url = f"{self.base_url}/search/issues"
        params = {
            "q": query,
            "per_page": min(limit, 100),  # GitHub API max is 100 per page
            "sort": "updated",
            "order": "desc"
        }
        
        try:
            response = requests.get(url, headers=self.headers, params=params)
            response.raise_for_status()
            
            data = response.json()
            return self._format_pr_results(data.get("items", []))
            
        except requests.exceptions.RequestException as e:
            print(f"Error searching GitHub: {e}")
            return []
    
    def search_prs_multiple_patterns(
        self, 
        patterns: List[str], 
        state: str = "open", 
        org: Optional[str] = None
    ) -> Dict[str, List[Dict]]:
        """
        Search for PRs using multiple branch patterns.
        
        Args:
            patterns: List of branch patterns to search for
            state: PR state ("open", "closed", "all")
            org: Optional organization to limit search to
            
        Returns:
            Dictionary with pattern as key and list of PRs as value
        """
        results = {}
        
        for pattern in patterns:
            print(f"Searching for pattern: {pattern}")
            prs = self.search_prs_by_branch_pattern(pattern, state, org)
            results[pattern] = prs
            
        return results
    
    def save_prs_to_csv(self, prs: List[Dict], filename: str = "github_prs.csv") -> str:
        """
        Save PR results to CSV file.
        
        Args:
            prs: List of PR dictionaries
            filename: Output CSV filename
            
        Returns:
            Path to the saved CSV file
        """
        if not prs:
            print("No PRs to save.")
            return ""
        
        fieldnames = ["project_name", "pr_url", "pr_state", "pr_date"]
        
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for pr in prs:
                writer.writerow({
                    "project_name": pr["repository"],
                    "pr_url": pr["url"],
                    "pr_state": pr["state"],
                    "pr_date": pr["created_at"]
                })
        
        print(f"CSV saved to: {filename}")
        return filename
    
    def get_prs_as_csv_string(self, prs: List[Dict]) -> str:
        """
        Convert PR results to CSV string.
        
        Args:
            prs: List of PR dictionaries
            
        Returns:
            CSV formatted string
        """
        if not prs:
            return "project_name,pr_url,pr_state,pr_date\n"
        
        output = StringIO()
        fieldnames = ["project_name", "pr_url", "pr_state", "pr_date"]
        
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        
        for pr in prs:
            writer.writerow({
                "project_name": pr["repository"],
                "pr_url": pr["url"],
                "pr_state": pr["state"],
                "pr_date": pr["created_at"]
            })
        
        return output.getvalue()
    
    def search_and_save_csv(
        self, 
        branch_pattern: str, 
        filename: str = "github_prs.csv",
        state: str = "open", 
        org: Optional[str] = None,
        limit: int = 100
    ) -> str:
        """
        Search for PRs and directly save to CSV.
        
        Args:
            branch_pattern: Branch pattern to search for
            filename: Output CSV filename
            state: PR state filter
            org: Optional organization filter
            limit: Maximum results
            
        Returns:
            Path to saved CSV file
        """
        prs = self.search_prs_by_branch_pattern(branch_pattern, state, org, limit)
        return self.save_prs_to_csv(prs, filename)
        """Format API response items into clean PR data."""
        formatted_prs = []
        
        for item in items:
            # Extract repository info from URL
            repo_url = item.get("repository_url", "")
            repo_parts = repo_url.split("/")
            repo_name = f"{repo_parts[-2]}/{repo_parts[-1]}" if len(repo_parts) >= 2 else "unknown"
            
            formatted_pr = {
                "number": item.get("number"),
                "title": item.get("title"),
                "repository": repo_name,
                "state": item.get("state"),
                "url": item.get("html_url"),
                "created_at": item.get("created_at"),
                "updated_at": item.get("updated_at"),
                "user": item.get("user", {}).get("login", "unknown"),
                # Note: branch names aren't directly available in search results
                # Would need additional API call to get PR details for branch names
            }
            formatted_prs.append(formatted_pr)
            
        return formatted_prs
    
    def get_pr_branch_details(self, repo_owner: str, repo_name: str, pr_number: int) -> Dict:
        """
        Get detailed branch information for a specific PR.
        
        Args:
            repo_owner: Repository owner
            repo_name: Repository name
            pr_number: PR number
            
        Returns:
            Dictionary with branch details
        """
        url = f"{self.base_url}/repos/{repo_owner}/{repo_name}/pulls/{pr_number}"
        
        try:
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            
            data = response.json()
            return {
                "head_branch": data.get("head", {}).get("ref"),
                "base_branch": data.get("base", {}).get("ref"),
                "head_repo": data.get("head", {}).get("repo", {}).get("full_name"),
                "base_repo": data.get("base", {}).get("repo", {}).get("full_name"),
            }
            
        except requests.exceptions.RequestException as e:
            print(f"Error getting PR details: {e}")
            return {}

def print_csv_output(prs: List[Dict]):
    """Print PR results as CSV to stdout."""
    searcher = GitHubPRSearcher("")  # Empty token just for CSV formatting
    csv_output = searcher.get_prs_as_csv_string(prs)
    print(csv_output, end="")

def save_multiple_patterns_to_csv(
    searcher: GitHubPRSearcher, 
    patterns: List[str], 
    filename: str = "all_patterns.csv",
    state: str = "open", 
    org: Optional[str] = None
):
    """
    Search multiple patterns and save all results to a single CSV.
    
    Args:
        searcher: GitHubPRSearcher instance
        patterns: List of branch patterns
        filename: Output CSV filename
        state: PR state filter
        org: Optional organization filter
    """
    all_prs = []
    
    for pattern in patterns:
        print(f"Searching for pattern: {pattern}")
        prs = searcher.search_prs_by_branch_pattern(pattern, state, org)
        all_prs.extend(prs)
    
    # Remove duplicates based on PR URL
    seen_urls = set()
    unique_prs = []
    for pr in all_prs:
        if pr['url'] not in seen_urls:
            seen_urls.add(pr['url'])
            unique_prs.append(pr)
    
    searcher.save_prs_to_csv(unique_prs, filename)
    print(f"Total unique PRs found: {len(unique_prs)}")

def print_pr_results(prs: List[Dict], show_details: bool = True):
    """Print PR results in a formatted way."""
    if not prs:
        print("No PRs found matching the criteria.")
        return
    
    print(f"\nFound {len(prs)} PR(s):")
    print("-" * 80)
    
    for pr in prs:
        print(f"#{pr['number']} - {pr['title']}")
        print(f"Repository: {pr['repository']}")
        print(f"State: {pr['state']} | Author: {pr['user']}")
        print(f"URL: {pr['url']}")
        
        if show_details:
            print(f"Created: {pr['created_at']}")
            print(f"Updated: {pr['updated_at']}")
        
        print("-" * 80)

def main():
    """Main function with example usage."""
    # You need to set your GitHub token here
    # Get one from: https://github.com/settings/tokens
    GITHUB_TOKEN = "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"
    
    if GITHUB_TOKEN == "your_github_token_here":
        print("Please set your GitHub token in the GITHUB_TOKEN variable")
        sys.exit(1)
    
    searcher = GitHubPRSearcher(GITHUB_TOKEN)
    #searcher.search_and_save_csv("*cursor*", "cursor-prs.csv")

    
    # Example searches
    print("=== Searching for feature branch PRs ===")
    feature_prs = searcher.search_prs_by_branch_pattern("feature/*", state="open")
    print_pr_results(feature_prs)
    
    #print("\n=== Searching for hotfix branch PRs ===")
    #hotfix_prs = searcher.search_prs_by_branch_pattern("hotfix/*", state="all")
    #print_pr_results(hotfix_prs)
    
    #print("\n=== Searching within specific organization ===")
    #org_prs = searcher.search_prs_by_branch_pattern(
    #    "release/*", 
    #    state="open", 
    #    org="your-org-name"  # Replace with your org name
    #)
    #print_pr_results(org_prs)
    
    #print("\n=== Multiple pattern search ===")
    #patterns = ["feature/*", "bugfix/*", "*-dev"]
    #multi_results = searcher.search_prs_multiple_patterns(patterns)
    
    #for pattern, prs in multi_results.items():
    #    print(f"\n--- Results for pattern: {pattern} ---")
    #    print_pr_results(prs, show_details=False)

if __name__ == "__main__":
    main()
