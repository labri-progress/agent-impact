import requests
import csv
import time
import sys

# Replace with your GitHub personal access token for higher rate limits
GITHUB_TOKEN = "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"  # Leave as "" for unauthenticated access
HEADERS = {
    "Accept": "application/vnd.github.v3+json",
    "Authorization": f"token {GITHUB_TOKEN}" if GITHUB_TOKEN else None
}

filename = sys.argv[1]
filenodot = filename.replace('.','')
SEARCH_QUERY = f"filename:{filename}"
BASE_URL = "https://api.github.com/search/code"
CSV_FILENAME = f"repos_file_{filenodot}.csv"

def get_repositories_with_file(query, per_page=100, max_pages=10):
    repos = set()
    for page in range(1, max_pages + 1):
        params = {
            "q": query,
            "per_page": per_page,
            "page": page
        }
        print(f"Fetching page {page}...")
        response = requests.get(BASE_URL, headers=HEADERS, params=params)
        
        if response.status_code != 200:
            print(f"Error: {response.status_code} - {response.json()}")
            break
        
        data = response.json()
        items = data.get("items", [])
        if not items:
            break

        for item in items:
            repo_url = item["repository"]["html_url"]
            repos.add(repo_url)

        # To avoid hitting the secondary rate limit
        time.sleep(2)

    return repos

def write_to_csv(repo_urls, filename):
    with open(filename, mode='w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["Repository URL"])
        for url in sorted(repo_urls):
            writer.writerow([url])
    print(f"Wrote {len(repo_urls)} repo URLs to {filename}")

if __name__ == "__main__":
    repos = get_repositories_with_file(SEARCH_QUERY)
    write_to_csv(repos, CSV_FILENAME)

