import requests
import csv
import re
import time
import os
from datetime import datetime

class GitHubCoAuthorFinder:
    def __init__(self, github_token=None):
        """
        Initialize the GitHub API client.
        Args:
            github_token (str): GitHub personal access token for higher rate limits
        """
        self.session = requests.Session()
        self.base_url = "https://api.github.com"
        
        # Try to get token from environment if not provided
        if not github_token:
            github_token = os.getenv('GITHUB_TOKEN')
        
        if github_token and github_token != "fillme":
            self.session.headers.update({
                'Authorization': f'token {github_token}',
                'Accept': 'application/vnd.github.v3+json'
            })
            print("Using GitHub token - higher rate limits available")
        else:
            print("Warning: No GitHub token provided. Rate limits will be lower (60 requests/hour)")
    
    def load_existing_commits(self, filename):
        """
        Load existing commit hashes from a previous CSV file.
        Args:
            filename (str): Path to the existing CSV file
        Returns:
            set: Set of existing commit hashes
        """
        existing_hashes = set()
        try:
            with open(filename, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)
                for row in reader:
                    if 'commit_hash' in row:
                        existing_hashes.add(row['commit_hash'])
            print(f"Loaded {len(existing_hashes)} existing commit hashes from {filename}")
        except FileNotFoundError:
            print(f"No existing file found at {filename}, starting fresh")
        except Exception as e:
            print(f"Error loading existing commits: {e}")
        
        return existing_hashes
    
    def check_rate_limit(self):
        """Check current rate limit status"""
        response = self.session.get(f"{self.base_url}/rate_limit")
        if response.status_code == 200:
            data = response.json()
            search_limit = data['resources']['search']
            print(f"Search API: {search_limit['remaining']}/{search_limit['limit']} requests remaining")
            return search_limit['remaining']
        return 0
    
    def search_commits_with_coauthor(self, coauthor_name, max_results=1000, existing_hashes=None):
        """
        Search for commits that have the specified co-author.
        Args:
            coauthor_name (str): Name of the co-author to search for
            max_results (int): Maximum number of results to fetch
            existing_hashes (set): Set of existing commit hashes to filter out
        Returns:
            list: List of commit data dictionaries
        """
        if existing_hashes is None:
            existing_hashes = set()
        
        commits_data = []
        page = 1
        per_page = 100  # GitHub API maximum
        new_commits_found = 0
        
        print(f"Searching for commits co-authored by '{coauthor_name}'...")
        
        while len(commits_data) < max_results and page < 15:
            # GitHub search API query for commits with co-author
            search_url = f"{self.base_url}/search/commits"
            params = {
                'q': f'co-author:{coauthor_name}',
                'sort': 'committer-date',
                'order': 'desc',
                'per_page': min(per_page, max_results - len(commits_data)),
                'page': page
            }
            
            # Need to accept the preview header for commit search
            headers = {'Accept': 'application/vnd.github.cloak-preview+json'}
            
            print(f"  Fetching page {page}...")
            response = self.session.get(search_url, params=params, headers=headers)
            
            if response.status_code == 403:
                print("Rate limit exceeded. Waiting...")
                time.sleep(60)
                continue
            elif response.status_code != 200:
                print(f"Error: {response.status_code} - {response.text}")
                break
            
            data = response.json()
            commits = data.get('items', [])
            
            if not commits:
                break
            
            for commit in commits:
                commit_info = self.extract_commit_info(commit, coauthor_name)
                if commit_info:
                    # Check if this commit hash already exists
                    if commit_info['commit_hash'] not in existing_hashes:
                        commits_data.append(commit_info)
                        new_commits_found += 1
                    # else:
                    #     print(f"  Skipping existing commit: {commit_info['commit_hash'][:8]}")
            
            page += 1
            time.sleep(1)  # Be nice to the API
        
        print(f"  Found {new_commits_found} new commits for '{coauthor_name}' (filtered out {len([c for c in commits if c['sha'] in existing_hashes]) if commits else 0} existing)")
        return commits_data
    
    def extract_commit_info(self, commit, coauthor_name):
        """
        Extract relevant information from a commit object.
        Args:
            commit (dict): GitHub commit object
            coauthor_name (str): Name of the co-author we're looking for
        Returns:
            dict: Extracted commit information
        """
        try:
            # Basic commit info
            commit_hash = commit['sha']
            commit_url = commit['html_url']
            repo_info = commit['repository']
            project_name = repo_info['full_name']
            project_url = repo_info['html_url']
            
            # Author info
            author = commit['commit']['author']['name']
            
            # Extract co-authors from commit message
            commit_message = commit['commit']['message']
            co_authors = self.extract_coauthors(commit_message)
            
            # Filter to only include commits where our target is a co-author
            target_coauthors = [ca for ca in co_authors if coauthor_name.lower() in ca.lower()]
            target_author = coauthor_name.lower() in author.lower()
            
            if target_author or target_coauthors:
                return {
                    'commit_hash': commit_hash,
                    'author': author,
                    'co_authors': '; '.join(co_authors),
                    'target_co_author': '; '.join(target_coauthors),
                    'searched_name': coauthor_name,  # Add which name we were searching for
                    'project_name': project_name,
                    'project_url': project_url,
                    'commit_url': commit_url,
                    'commit_date': commit['commit']['author']['date']
                }
        except KeyError as e:
            print(f"Error extracting commit info: {e}")
        
        return None
    
    def extract_coauthors(self, commit_message):
        """
        Extract co-author information from commit message.
        Args:
            commit_message (str): The commit message
        Returns:
            list: List of co-author names
        """
        # Pattern to match Co-authored-by: lines
        coauthor_pattern = r'Co-authored-by:\s*([^<]+?)(?:\s*<[^>]+>)?(?:\n|$)'
        matches = re.findall(coauthor_pattern, commit_message, re.IGNORECASE | re.MULTILINE)
        
        # Clean up the matches
        coauthors = [match.strip() for match in matches if match.strip()]
        return coauthors
    
    def save_to_csv(self, commits_data, filename='github_coauthored_commits.csv'):
        """
        Save commits data to CSV file.
        Args:
            commits_data (list): List of commit data dictionaries
            filename (str): Output CSV filename
        """
        if not commits_data:
            print("No data to save.")
            return
        
        fieldnames = [
            'commit_hash', 'author', 'searched_name', 'target_co_author', 'co_authors',
            'project_name', 'project_url', 'commit_url', 'commit_date'
        ]
        
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(commits_data)
        
        print(f"Saved {len(commits_data)} commits to {filename}")

def main():
    # Configuration
    GITHUB_TOKEN = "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"  # Set your GitHub token here or use GITHUB_TOKEN environment variable
    NAMES_TO_SEARCH = ["cursor agent", "google-labs-jules", "openhands", "devin-ai-integration", 
                      "copilot-swe-agent", "copilot", "claude", "aider", "gru-agent", "gemini-code-assist"]
    NAMES_TO_SEARCH = ["cursor agent", "google-labs-jules", "openhands", "devin-ai-integration", 
                      "copilot-swe-agent", "claude", "aider", "gru-agent", "sourcery-ai", "windsurf-bot"]
    NAMES_TO_SEARCH = ["cursoragent", "google-labs-jules", "openhands", "devin-ai-integration", 
                      "copilot-swe-agent", "claude", "aider", "gru-agent", "windsurf-bot","dev@fly.io"]
    NAMES_TO_SEARCH =  ["chatgpt@chatgpt.com","chatgpt@openai.com", "chatGPT@no-reply.com"]
    MAX_RESULTS_PER_NAME = 1000
    DATE = "04-07-25"
    
    # File paths
    OUTPUT_FILE = f"ai_coauthored_commits_{DATE}.csv"
    PREVIOUS_FILE = "previous_commits.csv"  # Change this to your previous file path
    
    print(f"Searching for commits co-authored by AI tools...")
    print(f"Names to search: {', '.join(NAMES_TO_SEARCH)}")
    
    # Initialize the finder
    finder = GitHubCoAuthorFinder(github_token=GITHUB_TOKEN)
    
    # Load existing commit hashes to filter out
    existing_hashes = finder.load_existing_commits(PREVIOUS_FILE)
    
    # Check rate limit before starting
    remaining = finder.check_rate_limit()
    if remaining < 10:
        print("Warning: Low rate limit remaining. Consider waiting or using a token.")
    
    # Collect all commits from all names
    all_commits = []
    
    for name in NAMES_TO_SEARCH:
        commits = finder.search_commits_with_coauthor(
            name, 
            max_results=MAX_RESULTS_PER_NAME,
            existing_hashes=existing_hashes
        )
        all_commits.extend(commits)
        
        # Add a small delay between searches
        time.sleep(2)
    
    print(f"\nTotal commits found across all names: {len(all_commits)}")
    
    if all_commits:
        # Remove duplicates based on commit hash
        unique_commits = {}
        for commit in all_commits:
            hash_key = commit['commit_hash']
            if hash_key not in unique_commits:
                unique_commits[hash_key] = commit
            else:
                # If duplicate, combine the searched names
                existing_names = unique_commits[hash_key]['searched_name']
                new_name = commit['searched_name']
                if new_name not in existing_names:
                    unique_commits[hash_key]['searched_name'] = f"{existing_names}, {new_name}"
        
        final_commits = list(unique_commits.values())
        print(f"Unique commits after deduplication: {len(final_commits)}")
        
        # Save to CSV
        finder.save_to_csv(final_commits, OUTPUT_FILE)
        
        # Display summary by searched name
        print(f"\nSummary by AI tool:")
        name_counts = {}
        for commit in final_commits:
            names = commit['searched_name'].split(', ')
            for name in names:
                name_counts[name] = name_counts.get(name, 0) + 1
        
        for name, count in sorted(name_counts.items()):
            print(f"  {name}: {count} commits")
        
        # Display first few results
        print(f"\nFirst 5 results:")
        for i, commit in enumerate(final_commits[:5]):
            print(f"{i+1}. {commit['project_name']} - {commit['commit_hash'][:8]} by {commit['author']}")
            print(f"   Searched for: {commit['searched_name']}")
            print(f"   Co-authors: {commit['target_co_author']}")
            print(f"   URL: {commit['commit_url']}")
            print()
    else:
        print("No new commits found with the specified co-authors.")

if __name__ == "__main__":
    main()
