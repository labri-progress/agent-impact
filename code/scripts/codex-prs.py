#!/usr/bin/env python3
"""
GitHub PR Search Script
Searches for pull requests with the "codex" label and exports results to CSV.
"""

import requests
import csv
from datetime import datetime
import time
import os
from typing import List, Dict

# GitHub API configuration
GITHUB_API_URL = "https://api.github.com"
GITHUB_TOKEN = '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'  # Optional: Set for higher rate limits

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

def extract_pr_info(pr_data: Dict) -> Dict:
    """
    Extract relevant information from PR data.
    
    Args:
        pr_data: Raw PR data from GitHub API
        
    Returns:
        Dictionary with extracted PR information
    """
    # Parse the repository URL from the PR URL
    html_url = pr_data.get('html_url', '')
    if '/pull/' in html_url:
        project_url = html_url.split('/pull/')[0]
    else:
        project_url = ''
    
    # Format the created date
    created_at = pr_data.get('created_at', '')
    if created_at:
        try:
            dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
            formatted_date = dt.strftime('%Y-%m-%d %H:%M:%S UTC')
        except:
            formatted_date = created_at
    else:
        formatted_date = ''
    
    return {
        'pr_url': pr_data.get('html_url', ''),
        'author': pr_data.get('user', {}).get('login', ''),
        'date': formatted_date,
        'project_url': project_url,
        'pr_title': pr_data.get('title', ''),
        'pr_number': pr_data.get('number', ''),
        'state': pr_data.get('state', ''),
        'repository': project_url.split('/')[-1] if project_url else ''
    }

def save_to_csv(pr_info_list: List[Dict], filename: str = 'github_prs_codex_3.csv'):
    """
    Save PR information to CSV file.
    
    Args:
        pr_info_list: List of PR information dictionaries
        filename: Output CSV filename
    """
    if not pr_info_list:
        print("No pull requests found to save.")
        return
    
    fieldnames = [
        'pr_url', 'author', 'date', 'project_url', 
        'pr_title', 'pr_number', 'state', 'repository'
    ]
    
    with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(pr_info_list)
    
    print(f"Saved {len(pr_info_list)} pull requests to {filename}")

def main():
    """Main function to orchestrate the PR search and CSV export."""
    print("Searching for GitHub pull requests with 'codex' label...")
    
    # Search for PRs with "codex" label
    raw_prs = search_prs_with_label("codex")
    
    
    if not raw_prs:
        print("No pull requests found with the 'codex' label.")
        return
    
    print(f"Found {len(raw_prs)} pull requests with 'codex' label")
    
    # Extract relevant information
    pr_info_list = []
    for pr in raw_prs:
        pr_info = extract_pr_info(pr)
        pr_info_list.append(pr_info)
        
        # Log basic info to console
        print(f"PR #{pr_info['pr_number']}: {pr_info['pr_title']}")
        print(f"  Author: {pr_info['author']}")
        print(f"  Date: {pr_info['date']}")
        print(f"  State: {pr_info['state']}")
        print(f"  URL: {pr_info['pr_url']}")
        print(f"  Project: {pr_info['project_url']}")
        print("-" * 50)
    
    # Save to CSV
    save_to_csv(pr_info_list)
    
    print(f"\nSummary:")
    print(f"Total PRs found: {len(pr_info_list)}")
    open_prs = sum(1 for pr in pr_info_list if pr['state'] == 'open')
    closed_prs = len(pr_info_list) - open_prs
    print(f"Open PRs: {open_prs}")
    print(f"Closed PRs: {closed_prs}")

if __name__ == "__main__":
    main()
