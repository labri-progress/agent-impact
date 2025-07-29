import requests
import csv
import re
import time
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta

class ExtendedGitHubCoAuthorFinder:
    def __init__(self, github_token=None):
        self.session = requests.Session()
        self.base_url = "https://api.github.com"
        
        if github_token:
            self.session.headers.update({
                'Authorization': f'token {github_token}',
                'Accept': 'application/vnd.github.v3+json'
            })
        else:
            print("Warning: No GitHub token provided. Rate limits will be lower (60 requests/hour)")
    
    def search_commits_by_date_ranges(self, coauthor_name, start_date="2020-01-01", end_date=None):
        """
        Search for commits using date range segmentation to bypass 1000 result limit.
        
        Args:
            coauthor_name (str): Name of the co-author to search for
            start_date (str): Start date in YYYY-MM-DD format
            end_date (str): End date in YYYY-MM-DD format (defaults to today)
        
        Returns:
            list: Combined list of all commit data
        """
        if end_date is None:
            end_date = datetime.now().strftime("%Y-%m-%d")
        
        all_commits = []
        
        # Strategy 1: Monthly chunks
        print("Strategy 1: Searching by monthly date ranges...")
        weekly_commits = self._search_by_weekly_chunks(coauthor_name, start_date, end_date)
        all_commits.extend(weekly_commits)
        
        # Strategy 2: Language-specific searches
        #print("Strategy 2: Searching by programming languages...")
        #language_commits = self._search_by_languages(coauthor_name)
        #all_commits.extend(language_commits)
        
        # Strategy 3: Repository size searches
        #print("Strategy 3: Searching by repository characteristics...")
        #repo_commits = self._search_by_repo_characteristics(coauthor_name)
        #all_commits.extend(repo_commits)
        
        # Remove duplicates based on commit hash
        unique_commits = self._deduplicate_commits(all_commits)
        print(f"Total unique commits found: {len(unique_commits)}")
        
        return unique_commits
    
    def _search_by_monthly_chunks(self, coauthor_name, start_date, end_date):
        """Search commits in monthly chunks to bypass 1000 limit."""
        commits = []
        current_date = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(end_date, "%Y-%m-%d")
        
        while current_date < end_dt:
            # Calculate month range
            month_start = current_date.strftime("%Y-%m-%d")
            next_month = current_date + relativedelta(months=1)
            month_end = min(next_month, end_dt).strftime("%Y-%m-%d")
            
            print(f"  Searching {month_start} to {month_end}...")
            
            # Search for commits in this month
            query = f'co-author:{coauthor_name} committer-date:{month_start}..{month_end}'
            month_commits = self._perform_search(query)
            commits.extend(month_commits)
            
            current_date = next_month
            time.sleep(1)  # Rate limiting
        
    def _search_by_weekly_chunks(self, coauthor_name, start_date, end_date):
        """Search commits in weekly chunks to bypass 1000 limit."""
        commits = []
        current_date = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(end_date, "%Y-%m-%d")

        while current_date < end_dt:
            # Calculate weekly range
            week_start = current_date.strftime("%Y-%m-%d")
            next_week = current_date + timedelta(days=7)
            week_end = min(next_week, end_dt).strftime("%Y-%m-%d")

            print(f"  Searching {week_start} to {week_end}...")

            # Search for commits in this week
            query = f'co-author:{coauthor_name} committer-date:{week_start}..{week_end}'
            week_commits = self._perform_search(query, max_results=1000, search_data = week_start)
            print(f"found {len([week_commits])} results")
            commits.extend(week_commits)

            current_date = next_week
            time.sleep(1)  # Rate limiting

        return commits


    
    def _search_by_languages(self, coauthor_name):
        """Search commits by programming language to get more results."""
        commits = []
        
        # Common programming languages
        languages = [
            'python', 'javascript', 'typescript', 'java', 'cpp', 'c',
            'go', 'rust', 'php', 'ruby', 'swift', 'kotlin', 'scala',
            'html', 'css', 'shell', 'dockerfile', 'yaml', 'json'
        ]
        
        for language in languages:
            print(f"  Searching {language} repositories...")
            query = f'co-author:{coauthor_name} language:{language}'
            lang_commits = self._perform_search(query, max_results=200)  # Limit per language
            commits.extend(lang_commits)
            time.sleep(1)
        
        return commits
    
    def _search_by_repo_characteristics(self, coauthor_name):
        """Search by repository size, stars, etc."""
        commits = []
        
        # Different repository characteristics
        repo_filters = [
            #'stars:>1000',
            #'stars:100..1000', 
            #'stars:10..100',
            #'size:>10000',
            #'size:1000..10000',
            #'size:500..1000',
            #'size:100..500',
            'forks:>50'
        ]
        
        for repo_filter in repo_filters:
            print(f"  Searching repositories with {repo_filter}...")
            query = f'co-author:{coauthor_name} repo:{repo_filter}'
            repo_commits = self._perform_search(query, max_results=100, search_data=repo_filter)
            commits.extend(repo_commits)
            time.sleep(1)
        
        return commits
    
    def search_specific_organizations(self, coauthor_name, organizations):
        """
        Search within specific organizations where openhands might contribute.
        
        Args:
            coauthor_name (str): Co-author name
            organizations (list): List of GitHub organization names
        """
        commits = []
        
        for org in organizations:
            print(f"Searching in organization: {org}...")
            query = f'co-author:{coauthor_name} org:{org}'
            org_commits = self._perform_search(query)
            commits.extend(org_commits)
            time.sleep(1)
        
        return commits
    
    def search_specific_repositories(self, coauthor_name, repositories):
        """
        Search within specific repositories.
        
        Args:
            coauthor_name (str): Co-author name  
            repositories (list): List of 'owner/repo' strings
        """
        commits = []
        
        for repo in repositories:
            print(f"Searching in repository: {repo}...")
            query = f'co-author:{coauthor_name} repo:{repo}'
            repo_commits = self._perform_search(query)
            commits.extend(repo_commits)
            time.sleep(1)
        
        return commits
    
    def _perform_search(self, query, max_results=1000, search_data=" "):
        """Perform a single search query with optimized pagination."""
        print(f"searching with search data: {search_data}")
        commits_data = []
        page = 1
        per_page = 100

        headers = {'Accept': 'application/vnd.github.cloak-preview+json'}
        search_url = f"{self.base_url}/search/commits"

        while len(commits_data) < max_results:
            params = {
                'q': query,
                'sort': 'committer-date',
                'order': 'desc',
                'per_page': min(per_page, max_results - len(commits_data)),
                'page': page
            }

            response = self.session.get(search_url, params=params, headers=headers)

            if response.status_code == 403:
                print("Rate limit exceeded. Waiting 60 seconds...")
                time.sleep(60)
                continue
            elif response.status_code == 422:
                print(f"Hit 1000 result limit for query: {query}")
                print(response.text)
                break
            elif response.status_code != 200:
                print(f"Error {response.status_code}: {response.text}")
                break

            data = response.json()
            commits = data.get('items', [])

            # ✅ Stop if there are no more results
            if not commits:
                break

            for commit in commits:
                commit_info = self.extract_commit_info(commit, "openhands", search_data)
                if commit_info:
                    commits_data.append(commit_info)

            # ✅ Stop early if returned fewer results than expected
            if len(commits) < per_page:
                break

            page += 1

        return commits_data


    
    def _perform_search_old(self, query, max_results=1000, search_data = " "):
        """Perform a single search query."""
        print(f"searching with search data: {search_data}")
        commits_data = []
        page = 1
        per_page = 100
        
        while len(commits_data) < max_results:
            search_url = f"{self.base_url}/search/commits"
            print(search_url)
            params = {
                'q': query,
                'sort': 'committer-date',
                'order': 'desc',
                'per_page': min(per_page, max_results - len(commits_data)),
                'page': page
            }
            print(params)
            
            headers = {'Accept': 'application/vnd.github.cloak-preview+json'}
            response = self.session.get(search_url, params=params, headers=headers)
            
            if response.status_code == 403:
                print("Rate limit exceeded. Waiting 60 seconds...")
                time.sleep(60)
                continue
            elif response.status_code == 422:
                print(f"Hit 1000 result limit for query: {query}")
                print(response.text)
                break
            elif response.status_code != 200:
                print(f"Error {response.status_code}: {response.text}")
                break
            
            data = response.json()
            commits = data.get('items', [])
            
            if not commits:
                break
            
            for commit in commits:
                commit_info = self.extract_commit_info(commit, "openhands", search_data)  # hardcoded for now
                if commit_info:
                    commits_data.append(commit_info)
                
            
            page += 1
            
            # Break if we hit the API's 1000 result limit
            if len(commits_data) >= 1000:
                break
        
        return commits_data
    
    def _deduplicate_commits(self, commits):
        """Remove duplicate commits based on commit hash."""
        seen_hashes = set()
        unique_commits = []
        
        for commit in commits:
            commit_hash = commit.get('commit_hash')
            if commit_hash and commit_hash not in seen_hashes:
                seen_hashes.add(commit_hash)
                unique_commits.append(commit)
        
        return unique_commits
    
    def extract_commit_info(self, commit, coauthor_name, search_data = " "):
        """Extract commit information (same as before)."""
        try:
            commit_hash = commit['sha']
            commit_url = commit['html_url']
            repo_info = commit['repository']
            project_name = repo_info['full_name']
            project_url = repo_info['html_url']
            
            author = commit['commit']['author']['name']
            commit_message = commit['commit']['message']
            co_authors = self.extract_coauthors(commit_message)
            
            target_coauthors = [ca for ca in co_authors if coauthor_name.lower() in ca.lower()]
            
            if target_coauthors:
                return {
                    'commit_hash': commit_hash,
                    'author': author,
                    'co_authors': '; '.join(co_authors),
                    'target_co_author': '; '.join(target_coauthors),
                    'project_name': project_name,
                    'project_url': project_url,
                    'commit_url': commit_url,
                    'commit_date': commit['commit']['author']['date'],
                    'search_data': search_data
                }
        except KeyError as e:
            print(f"Error extracting commit info: {e}")
        
        return None
    
    def extract_coauthors(self, commit_message):
        """Extract co-authors from commit message."""
        coauthor_pattern = r'Co-authored-by:\s*([^<]+?)(?:\s*<[^>]+>)?(?:\n|$)'
        matches = re.findall(coauthor_pattern, commit_message, re.IGNORECASE | re.MULTILINE)
        coauthors = [match.strip() for match in matches if match.strip()]
        return coauthors
    
    def save_to_csv(self, commits_data, filename='extended_openhands_commits.csv'):
        """Save to CSV file."""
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
        
        print(f"Saved {len(commits_data)} unique commits to {filename}")

def main():
    # Configuration
    GITHUB_TOKEN = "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"  # Replace with your token
    COAUTHOR_NAME = "openhands"
    
    print(f"Extended search for commits co-authored by '{COAUTHOR_NAME}'...")
    
    finder = ExtendedGitHubCoAuthorFinder(github_token=GITHUB_TOKEN)
    
    # Method 1: Comprehensive date-based search
    all_commits = finder.search_commits_by_date_ranges(COAUTHOR_NAME, start_date="2025-01-01")
    #all_commits = finder._search_by_repo_characteristics(COAUTHOR_NAME)
     
   
    # Method 2: If you know specific organizations openhands contributes to
    # known_orgs = ['openai', 'microsoft', 'google', 'facebook']  # Example
    # org_commits = finder.search_specific_organizations(COAUTHOR_NAME, known_orgs)
    # all_commits.extend(org_commits)
    
    # Method 3: If you know specific repositories
    # known_repos = ['owner/repo1', 'owner/repo2']  # Example
    # repo_commits = finder.search_specific_repositories(COAUTHOR_NAME, known_repos)
    # all_commits.extend(repo_commits)
    
    # Final deduplication
    unique_commits = finder._deduplicate_commits(all_commits)
    
    print(f"Total unique commits found: {len(unique_commits)}")
    
    if unique_commits:
        finder.save_to_csv(unique_commits, 'extended_openhands_commits_projects.csv')
        
        # Show summary
        projects = set(commit['project_name'] for commit in unique_commits)
        print(f"Commits found across {len(projects)} different repositories")
        print(f"Date range: {min(c['commit_date'] for c in unique_commits)} to {max(c['commit_date'] for c in unique_commits)}")

if __name__ == "__main__":
    main()