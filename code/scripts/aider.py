#!/usr/bin/env python3
"""
Script to search for Aider AI commits on GitHub.
Requires: pip install requests
"""

import requests
import json
import time
import csv
from datetime import datetime

class GitHubAiderSearch:
    def __init__(self, token=None):
        self.token = token
        self.headers = {
            'Accept': 'application/vnd.github.v3+json',
            'User-Agent': 'Aider-Search-Script'
        }
        if token:
            self.headers['Authorization'] = f'token {token}'
    
    def search_commits(self, query="aider", per_page=30, max_results=100):
        """
        Search for commits containing '(aider)' in author or committer name
        """
        url = "https://api.github.com/search/commits"
        params = {
            'q': f'author-name:{query} OR committer-name:{query}',
            'per_page': per_page,
            'sort': 'committer-date',
            'order': 'desc'
        }
        
        results = []
        page = 1
        
        while len(results) < max_results:
            params['page'] = page
            
            try:
                response = requests.get(url, headers=self.headers, params=params)
                
                if response.status_code == 403:
                    print("Rate limited. Waiting...")
                    time.sleep(60)
                    continue
                
                if response.status_code != 200:
                    print(f"Error: {response.status_code} - {response.text}")
                    break
                
                data = response.json()
                commits = data.get('items', [])
                
                if not commits:
                    break
                
                for commit in commits:
                    if len(results) >= max_results:
                        break
                    
                    # Extract relevant info
                    commit_info = {
                        'sha': commit['sha'],
                        'message': commit['commit']['message'][:100] + '...' if len(commit['commit']['message']) > 100 else commit['commit']['message'],
                        'author': commit['commit']['author']['name'],
                        'committer': commit['commit']['committer']['name'],
                        'date': commit['commit']['committer']['date'],
                        'repo': commit['repository']['full_name'],
                        'url': commit['html_url']
                    }
                    results.append(commit_info)
                
                print(f"Found {len(results)} commits so far...")
                page += 1
                
                # Be nice to the API
                time.sleep(1)
                
            except Exception as e:
                print(f"Error fetching data: {e}")
                break
        
        return results
    
    def search_repositories(self, query="(aider)", max_results=50):
        """
        Search for repositories that might contain Aider commits
        """
        url = "https://api.github.com/search/repositories"
        params = {
            'q': f'{query} in:readme OR {query} in:description',
            'per_page': min(max_results, 100),
            'sort': 'updated',
            'order': 'desc'
        }
        
        try:
            response = requests.get(url, headers=self.headers, params=params)
            
            if response.status_code != 200:
                print(f"Error: {response.status_code} - {response.text}")
                return []
            
            data = response.json()
            repos = []
            
            for repo in data.get('items', []):
                repo_info = {
                    'name': repo['full_name'],
                    'description': repo.get('description', ''),
                    'url': repo['html_url'],
                    'updated': repo['updated_at'],
                    'stars': repo['stargazers_count']
                }
                repos.append(repo_info)
            
            return repos
            
        except Exception as e:
            print(f"Error searching repositories: {e}")
            return []

    def save_to_csv(self, commits, repos, filename_prefix="aider_search"):
        """
        Save results to CSV files
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Save commits to CSV
        if commits:
            commits_filename = f"{filename_prefix}_commits_{timestamp}.csv"
            with open(commits_filename, 'w', newline='', encoding='utf-8') as csvfile:
                fieldnames = ['repository', 'sha', 'author', 'committer', 'date', 'message', 'url']
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                
                writer.writeheader()
                for commit in commits:
                    writer.writerow({
                        'repository': commit['repo'],
                        'sha': commit['sha'],
                        'author': commit['author'],
                        'committer': commit['committer'],
                        'date': commit['date'],
                        'message': commit['message'],
                        'url': commit['url']
                    })
            
            print(f"✅ Saved {len(commits)} commits to {commits_filename}")
        
        # Save repositories to CSV
        if repos:
            repos_filename = f"{filename_prefix}_repositories_{timestamp}.csv"
            with open(repos_filename, 'w', newline='', encoding='utf-8') as csvfile:
                fieldnames = ['name', 'description', 'url', 'stars', 'updated']
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                
                writer.writeheader()
                for repo in repos:
                    writer.writerow({
                        'name': repo['name'],
                        'description': repo['description'],
                        'url': repo['url'],
                        'stars': repo['stars'],
                        'updated': repo['updated']
                    })
            
            print(f"✅ Saved {len(repos)} repositories to {repos_filename}")

def main():
    # Initialize search (add your GitHub token for higher rate limits)
    # Get a token from: https://github.com/settings/tokens
    token = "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"  # Replace with your GitHub token if you have one
    
    searcher = GitHubAiderSearch(token)
    
    print("🔍 Searching for Aider commits on GitHub...")
    print("=" * 50)
    
    # Search for commits
    commits = searcher.search_commits(max_results=1000)
    
    if commits:
        print(f"\n✅ Found {len(commits)} Aider commits")
    else:
        print("❌ No Aider commits found")
    
    # Also search for repositories mentioning Aider
    print("\n🔍 Searching for repositories mentioning Aider...")
    repos = None #searcher.search_repositories(max_results=50)
    
    if repos:
        print(f"✅ Found {len(repos)} repositories mentioning Aider")
    else:
        print("❌ No repositories found")
    
    # Save to CSV
    print("\n💾 Saving results to CSV files...")
    searcher.save_to_csv(commits, repos)
    
    # Optional: Print summary to console
    print("\n📊 Summary:")
    if commits:
        print(f"Top 5 most recent Aider commits:")
        for i, commit in enumerate(commits[:5], 1):
            print(f"{i}. {commit['repo']} - {commit['message'][:50]}...")
    
    if repos:
        print(f"\nTop 5 repositories by stars:")
        sorted_repos = sorted(repos, key=lambda x: x['stars'], reverse=True)
        for i, repo in enumerate(sorted_repos[:5], 1):
            print(f"{i}. {repo['name']} (⭐ {repo['stars']})")

if __name__ == "__main__":
    main()