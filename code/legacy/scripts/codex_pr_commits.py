#!/usr/bin/env python3
"""
GitHub PR Search Script
Searches for pull requests with the "codex" label, groups by repository,
and exports results to CSV with commit count estimates.
"""

import requests
import csv
from datetime import datetime
import time
import os
from typing import List, Dict
from collections import defaultdict

# GitHub API configuration
GITHUB_API_URL = "https://api.github.com"
GITHUB_TOKEN = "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"  # Optional: Set for higher rate limits

def get_headers():
    """Get headers for GitHub API requests."""
    headers = {
        'Accept': 'application/vnd.github.v3+json',
        'User-Agent': 'GitHub-PR-Search-Script'
    }
    if GITHUB_TOKEN:
        headers['Authorization'] = f'token {GITHUB_TOKEN}'
    return headers

def search_prs_with_label(label: str, per_page: int = 100) -> List[Dict]:
    """
    Search for pull requests with a specific label.
    
    Args:
        label: The label to search for
        per_page: Number of results per page (max 100)
    
    Returns:
        List of pull request data dictionaries
    """
    all_prs = []
    page = 1
    
    while True:
        # GitHub search API query for PRs with specific label
        search_url = f"{GITHUB_API_URL}/search/issues"
        params = {
            'q': f'type:pr label:"{label}"',
            'per_page': per_page,
            'page': page,
            'sort': 'updated',
            'order': 'desc'
        }
        
        print(f"Fetching page {page}...")
        
        try:
            response = requests.get(search_url, headers=get_headers(), params=params)
            response.raise_for_status()
            
            data = response.json()
            items = data.get('items', [])
            
            if not items:
                break
                
            all_prs.extend(items)
            
            # Check if we've reached the last page
            if len(items) < per_page:
                break
                
            page += 1
            
            # Rate limiting - GitHub allows 30 requests per minute for unauthenticated
            # and 5000 per hour for authenticated requests
            time.sleep(1)  # Be respectful to the API
            
        except requests.exceptions.RequestException as e:
            print(f"Error fetching data from GitHub API: {e}")
            break
    
    return all_prs

def get_commit_count_category(owner: str, repo: str) -> str:
    """
    Estimate the commit count category for a repository.
    
    Args:
        owner: Repository owner
        repo: Repository name
        
    Returns:
        Commit count category string
    """
    try:
        # Get repository statistics
        stats_url = f"{GITHUB_API_URL}/repos/{owner}/{repo}/stats/contributors"
        response = requests.get(stats_url, headers=get_headers())
        
        if response.status_code == 202:
            # GitHub is computing stats, wait a bit and try again
            print(f"  Waiting for GitHub to compute stats for {owner}/{repo}...")
            time.sleep(3)
            response = requests.get(stats_url, headers=get_headers())
        
        if response.status_code == 200:
            contributors = response.json()
            if contributors:
                # Sum up all commits from all contributors
                total_commits = sum(contributor.get('total', 0) for contributor in contributors)
                
                # Categorize commit count
                if total_commits < 50:
                    return "< 50"
                elif total_commits < 100:
                    return "50-100"
                elif total_commits < 250:
                    return "100-250"
                elif total_commits < 500:
                    return "250-500"
                elif total_commits < 1000:
                    return "500-1000"
                else:
                    return "1000+"
        
        # Fallback: try to get a rough estimate from commits API
        commits_url = f"{GITHUB_API_URL}/repos/{owner}/{repo}/commits"
        params = {'per_page': 1}
        response = requests.get(commits_url, headers=get_headers(), params=params)
        
        if response.status_code == 200:
            # Check if we can get pagination info from headers
            link_header = response.headers.get('Link', '')
            if 'last' in link_header:
                # Try to extract page count from link header
                import re
                last_page_match = re.search(r'page=(\d+)>; rel="last"', link_header)
                if last_page_match:
                    approx_commits = int(last_page_match.group(1)) * 30  # GitHub default per_page
                    
                    if approx_commits < 50:
                        return "< 50"
                    elif approx_commits < 100:
                        return "50-100"
                    elif approx_commits < 250:
                        return "100-250"
                    elif approx_commits < 500:
                        return "250-500"
                    elif approx_commits < 1000:
                        return "500-1000"
                    else:
                        return "1000+"
        
        return "Unknown"
        
    except Exception as e:
        print(f"  Error getting commit count for {owner}/{repo}: {e}")
        return "Error"

def group_prs_by_repo(pr_list: List[Dict]) -> Dict[str, Dict]:
    """
    Group pull requests by repository and aggregate information.
    
    Args:
        pr_list: List of raw PR data from GitHub API
        
    Returns:
        Dictionary with repository info and aggregated PR data
    """
    repo_groups = defaultdict(lambda: {
        'prs': [],
        'codex_pr_count': 0,
        'authors': set(),
        'earliest_date': None,
        'latest_date': None,
        'open_prs': 0,
        'closed_prs': 0
    })
    
    for pr in pr_list:
        # Extract repository info from PR URL
        html_url = pr.get('html_url', '')
        if '/pull/' in html_url:
            repo_url = html_url.split('/pull/')[0]
            repo_parts = repo_url.replace('https://github.com/', '').split('/')
            if len(repo_parts) >= 2:
                owner, repo_name = repo_parts[0], repo_parts[1]
                repo_key = f"{owner}/{repo_name}"
                
                # Add PR to the group
                repo_groups[repo_key]['prs'].append(pr)
                repo_groups[repo_key]['codex_pr_count'] += 1
                repo_groups[repo_key]['authors'].add(pr.get('user', {}).get('login', ''))
                
                # Track dates
                created_at = pr.get('created_at', '')
                if created_at:
                    try:
                        dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                        if repo_groups[repo_key]['earliest_date'] is None or dt < repo_groups[repo_key]['earliest_date']:
                            repo_groups[repo_key]['earliest_date'] = dt
                        if repo_groups[repo_key]['latest_date'] is None or dt > repo_groups[repo_key]['latest_date']:
                            repo_groups[repo_key]['latest_date'] = dt
                    except:
                        pass
                
                # Track PR states
                if pr.get('state') == 'open':
                    repo_groups[repo_key]['open_prs'] += 1
                else:
                    repo_groups[repo_key]['closed_prs'] += 1
    
    # Convert sets to lists and add repo metadata
    result = {}
    for repo_key, data in repo_groups.items():
        owner, repo_name = repo_key.split('/')
        
        print(f"Processing repository: {repo_key}")
        print(f"  Found {data['codex_pr_count']} PRs with 'codex' label")
        
        # Get commit count estimate
        commit_category = get_commit_count_category(owner, repo_name)
        print(f"  Estimated commit count: {commit_category}")
        
        result[repo_key] = {
            'repository': repo_name,
            'owner': owner,
            'project_url': f"https://github.com/{repo_key}",
            'codex_pr_count': data['codex_pr_count'],
            'authors': list(data['authors']),
            'author_count': len(data['authors']),
            'earliest_pr_date': data['earliest_date'].strftime('%Y-%m-%d %H:%M:%S UTC') if data['earliest_date'] else '',
            'latest_pr_date': data['latest_date'].strftime('%Y-%m-%d %H:%M:%S UTC') if data['latest_date'] else '',
            'open_prs': data['open_prs'],
            'closed_prs': data['closed_prs'],
            'commit_count_category': commit_category
        }
        
        time.sleep(0.5)  # Rate limiting between repo queries
    
    return result

def save_to_csv(repo_data: Dict[str, Dict], filename: str = 'github_repos_codex.csv'):
    """
    Save repository information to CSV file.
    
    Args:
        repo_data: Dictionary of repository information
        filename: Output CSV filename
    """
    if not repo_data:
        print("No repositories found to save.")
        return
    
    fieldnames = [
        'repository', 'owner', 'project_url', 'codex_pr_count', 
        'author_count', 'authors', 'earliest_pr_date', 'latest_pr_date',
        'open_prs', 'closed_prs', 'commit_count_category'
    ]
    
    with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        
        for repo_key, data in sorted(repo_data.items()):
            # Convert authors list to comma-separated string
            row = data.copy()
            row['authors'] = ', '.join(data['authors'])
            writer.writerow(row)
    
    print(f"Saved {len(repo_data)} repositories to {filename}")

def main():
    """Main function to orchestrate the PR search and CSV export."""
    print("Searching for GitHub pull requests with 'codex' label...")
    
    # Search for PRs with "codex" label
    raw_prs = search_prs_with_label("codex")
    
    if not raw_prs:
        print("No pull requests found with the 'codex' label.")
        return
    
    print(f"Found {len(raw_prs)} pull requests with 'codex' label")
    print("Grouping by repository and gathering additional data...")
    
    # Group PRs by repository and get additional info
    repo_data = group_prs_by_repo(raw_prs)
    
    # Display summary
    print("\n" + "="*60)
    print("REPOSITORY SUMMARY")
    print("="*60)
    
    total_prs = 0
    for repo_key, data in sorted(repo_data.items(), key=lambda x: x[1]['codex_pr_count'], reverse=True):
        print(f"\nRepository: {data['repository']} ({data['owner']})")
        print(f"  URL: {data['project_url']}")
        print(f"  Codex PRs: {data['codex_pr_count']}")
        print(f"  Authors: {data['author_count']} ({', '.join(data['authors'][:3])}{'...' if len(data['authors']) > 3 else ''})")
        print(f"  Open/Closed: {data['open_prs']}/{data['closed_prs']}")
        print(f"  Date range: {data['earliest_pr_date']} to {data['latest_pr_date']}")
        print(f"  Estimated commits: {data['commit_count_category']}")
        total_prs += data['codex_pr_count']
    
    # Save to CSV
    save_to_csv(repo_data)
    
    print(f"\nFINAL SUMMARY:")
    print(f"Total repositories: {len(repo_data)}")
    print(f"Total PRs: {total_prs}")

if __name__ == "__main__":
    main()
