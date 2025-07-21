import requests
import csv
import re
import time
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
        
        if github_token:
            self.session.headers.update({
                'Authorization': f'token {github_token}',
                'Accept': 'application/vnd.github.v3+json'
            })
        else:
            print("Warning: No GitHub token provided. Rate limits will be lower (60 requests/hour)")
    
    def search_commits_with_coauthor(self, coauthor_name, max_results=1000):
        """
        Search for commits that have the specified co-author.
        
        Args:
            coauthor_name (str): Name of the co-author to search for
            max_results (int): Maximum number of results to fetch
        
        Returns:
            list: List of commit data dictionaries
        """
        commits_data = []
        page = 1
        per_page = 100  # GitHub API maximum
        
        while len(commits_data) < max_results:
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
            
            print(f"Fetching page {page}...")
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
                    commits_data.append(commit_info)
            
            page += 1
            time.sleep(1)  # Be nice to the API
        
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
            'commit_hash', 'author', 'target_co_author', 'co_authors',
            'project_name', 'project_url', 'commit_url', 'commit_date'
        ]
        
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(commits_data)
        
        print(f"Saved {len(commits_data)} commits to {filename}")


def main(botname, date, max = 1000):
    # Configuration
    GITHUB_TOKEN = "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"  # Set your GitHub token here or pass as environment variable
    COAUTHOR_NAME = botname
    
    MAX_RESULTS = max
    OUTPUT_FILE = f"{botname}_{date}_coauthored_commits.csv"
    
    # You can get a GitHub token from: https://github.com/settings/tokens
    # For better rate limits, uncomment and set your token:
    # GITHUB_TOKEN = "your_github_token_here"
    
    print(f"Searching for commits co-authored by '{COAUTHOR_NAME}'...")
    
    # Initialize the finder
    finder = GitHubCoAuthorFinder(github_token=GITHUB_TOKEN)
    
    # Search for commits
    commits = finder.search_commits_with_coauthor(COAUTHOR_NAME, max_results=MAX_RESULTS)
    
    print(f"Found {len(commits)} commits")
    
    if commits:
        # Save to CSV
        finder.save_to_csv(commits, OUTPUT_FILE)
        
        # Display first few results
        print("\nFirst 5 results:")
        for i, commit in enumerate(commits[:5]):
            print(f"{i+1}. {commit['project_name']} - {commit['commit_hash'][:8]} by {commit['author']}")
            print(f"   Co-authors: {commit['target_co_author']}")
            print(f"   URL: {commit['commit_url']}")
            print()
    else:
        print("No commits found with the specified co-author.")

names = ["google-labs-jules", "openhands", "devin-ai-integration", "copilot-swe-agent", "copilot", "claude", "aider"]
names = ["gemini-code-assist"]
names = ["codegen"]
if __name__ == "__main__":
    for n in names:
        main(n, "codegen", max = 1000)
