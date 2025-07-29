import requests
import csv
import time
from urllib.parse import urlparse
from collections import defaultdict
import sys


# Optional: Replace with your GitHub API token for higher rate limits
GITHUB_TOKEN = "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"  # Leave empty for unauthenticated
HEADERS = {
    'Accept': 'application/vnd.github+json'
}
if GITHUB_TOKEN:
    HEADERS['Authorization'] = f'token {GITHUB_TOKEN}'

BASE_API_URL = "https://api.github.com"

def parse_repo_url(url):
    """Extract owner and repo name from GitHub URL."""
    parts = urlparse(url).path.strip("/").split("/")
    if len(parts) >= 2:
        return parts[0], parts[1]
    return None, None

def get_paginated(url):
    results = []
    while url:
        resp = requests.get(url, headers=HEADERS)
        if resp.status_code != 200:
            break
        results.extend(resp.json())
        url = resp.links.get('next', {}).get('url')
        time.sleep(0.1)  # To respect rate limits
    return results

def get_repo_stats(owner, repo):
    stats = defaultdict(lambda: "N/A")
    repo_url = f"{BASE_API_URL}/repos/{owner}/{repo}"

    # Get repo metadata
    r = requests.get(repo_url, headers=HEADERS)
    if r.status_code != 200:
        return None
    data = r.json()
    stats.update({
        "full_name": data.get("full_name"),
        "stars": data.get("stargazers_count"),
        "forks": data.get("forks_count"),
        "license": data.get("license", {}).get("name") if data.get("license") else "None"
    })

    # Branches
    branches = get_paginated(f"{repo_url}/branches")
    stats["num_branches"] = len(branches)

    # Commits
    commits = get_paginated(f"{repo_url}/commits")
    stats["num_commits"] = len(commits)
    if commits:
        stats["first_commit"] = commits[-1]["commit"]["author"]["date"]
        stats["last_commit"] = commits[0]["commit"]["author"]["date"]
        authors = set(c["commit"]["author"]["email"] for c in commits)
        stats["num_authors"] = len(authors)

    # Issues (only open by default, add `state=all` if needed)
    issues = get_paginated(f"{repo_url}/issues?state=all")
    stats["num_issues"] = len([i for i in issues if "pull_request" not in i])

    # Pull Requests
    prs = get_paginated(f"{repo_url}/pulls?state=all")
    stats["num_prs"] = len(prs)

    # Contents (files)
    contents = get_paginated(f"{repo_url}/contents")
    stats["num_files"] = len(contents)

    return stats

def get_commit_stats_fast(owner, repo):
    """Get commit statistics using the contributors API (much faster than paginating all commits)."""
    contributors_url = f"{BASE_API_URL}/repos/{owner}/{repo}/contributors"
    
    try:
        contributors = get_paginated(contributors_url)
        if not contributors:
            return 0, 0, None, None
        
        # Total commits is sum of all contributor contributions
        total_commits = sum(c.get('contributions', 0) for c in contributors)
        num_authors = len(contributors)
        
        # Get first and last commit dates from the default branch
        commits_url = f"{BASE_API_URL}/repos/{owner}/{repo}/commits"
        
        # Get most recent commit (first page, first item)
        recent_resp = requests.get(f"{commits_url}?per_page=1", headers=HEADERS)
        last_commit_date = None
        if recent_resp.status_code == 200:
            recent_commits = recent_resp.json()
            if recent_commits:
                last_commit_date = recent_commits[0]["commit"]["author"]["date"]
        
        # Get oldest commit (last page, last item) - this is trickier
        # We'll use a different approach: get commits in reverse chronological order
        old_resp = requests.get(f"{commits_url}?per_page=1&since=1970-01-01T00:00:00Z", headers=HEADERS)
        first_commit_date = None
        if old_resp.status_code == 200 and 'last' in old_resp.links:
            # Get the last page
            last_page_url = old_resp.links['last']['url']
            last_page_resp = requests.get(last_page_url, headers=HEADERS)
            if last_page_resp.status_code == 200:
                last_page_commits = last_page_resp.json()
                if last_page_commits:
                    first_commit_date = last_page_commits[-1]["commit"]["author"]["date"]
        
        return total_commits, num_authors, first_commit_date, last_commit_date
        
    except Exception as e:
        print(f"Error getting commit stats: {e}")
        return 0, 0, None, None

def get_issue_pr_counts_fast(owner, repo):
    """Get issue and PR counts using the search API."""
    try:
        # Get issue count (excluding PRs)
        issues_search_url = f"{BASE_API_URL}/search/issues?q=repo:{owner}/{repo}+type:issue"
        issues_resp = requests.get(issues_search_url, headers=HEADERS)
        issues_count = issues_resp.json().get('total_count', 0) if issues_resp.status_code == 200 else 0
        
        # Get PR count
        pr_search_url = f"{BASE_API_URL}/search/issues?q=repo:{owner}/{repo}+type:pr"
        pr_resp = requests.get(pr_search_url, headers=HEADERS)
        pr_count = pr_resp.json().get('total_count', 0) if pr_resp.status_code == 200 else 0
        
        time.sleep(0.2)  # Search API has stricter rate limits
        return issues_count, pr_count
        
    except Exception as e:
        print(f"Error getting issue/PR counts: {e}")
        return 0, 0

def get_repo_stats_fast(owner, repo):
    """Optimized version that avoids expensive pagination."""
    stats = defaultdict(lambda: "N/A")
    repo_url = f"{BASE_API_URL}/repos/{owner}/{repo}"
    
    # Get repo metadata
    r = requests.get(repo_url, headers=HEADERS)
    if r.status_code != 200:
        return None
    
    data = r.json()
    stats.update({
        "full_name": data.get("full_name"),
        "stars": data.get("stargazers_count"),
        "forks": data.get("forks_count"),
        "license": data.get("license", {}).get("name") if data.get("license") else "None"
    })
    
    # Get commit stats using contributors API (fast)
    num_commits, num_authors, first_commit, last_commit = get_commit_stats_fast(owner, repo)
    stats.update({
        "num_commits": num_commits,
        "num_authors": num_authors,
        "first_commit": first_commit,
        "last_commit": last_commit
    })
    
    # Get issue/PR counts using search API (fast)
    issues_count, pr_count = get_issue_pr_counts_fast(owner, repo)
    stats["num_issues"] = issues_count
    stats["num_prs"] = pr_count
    
    # Branches - still need to paginate, but usually not too many
    branches = get_paginated(f"{repo_url}/branches")
    stats["num_branches"] = len(branches)
    
    # Contents (root directory only, so fast)
    contents = get_paginated(f"{repo_url}/contents")
    stats["num_files"] = len(contents)
    
    return stats

def main(input_csv="project-list-s.csv", output_csv="output.csv"):
    with open(input_csv, newline='') as csvfile:
        reader = csv.DictReader(csvfile)
        repos = [row["url"] for row in reader]

    all_stats = []

    for url in repos:
        owner, repo = parse_repo_url(url)
        print(f"Processing {owner}/{repo}...")
        stats = get_repo_stats_fast(owner, repo)
        if stats:
            all_stats.append(stats)
        else:
            print(f"Failed to fetch data for {url}")
        time.sleep(1)  # Be gentle to the API

    # Write output
    keys = [
        "full_name", "stars", "forks", "license",
        "num_branches", "num_commits", "first_commit", "last_commit",
        "num_authors", "num_issues", "num_prs", "num_files"
    ]
    with open(output_csv, "w", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=keys)
        writer.writeheader()
        for row in all_stats:
            writer.writerow({k: row.get(k, "N/A") for k in keys})

if __name__ == "__main__":
    csv_file = sys.argv[1]
    main(csv_file, f"metrics_{csv_file}")

