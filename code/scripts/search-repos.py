import requests
import csv
import time
import re
import argparse

GITHUB_TOKEN = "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"  # Optional but recommended for higher rate limits
HEADERS = {
    "Accept": "application/vnd.github.v3+json",
    "Authorization": f"token {GITHUB_TOKEN}" if GITHUB_TOKEN else None
}

SEARCH_CODE_URL = "https://api.github.com/search/code"

def parse_args():
    parser = argparse.ArgumentParser(description="Search GitHub for repos containing a specific file")
    parser.add_argument("--filename", type=str, required=True, help="File name to search for (e.g., Claude.md)")
    parser.add_argument("--language", type=str, help="Primary repo language (e.g., Python)")
    parser.add_argument("--stars", type=str, help='Star filter (e.g., ">=100", "50..500")')
    parser.add_argument("--min-commits", type=int, default=0, help="Minimum number of commits (default: 0)")
    parser.add_argument("--max-pages", type=int, default=10, help="Maximum number of pages to search (default: 10)")
    return parser.parse_args()

def build_search_query(filename, language=None, stars=None):
    terms = [f"filename:{filename}"]
    if language:
        terms.append(f"language:{language}")
    if stars:
        terms.append(f"stars:{stars}")
    return " ".join(terms)

def get_repositories_with_file(query, max_pages=10):
    repos = set()
    for page in range(1, max_pages + 1):
        print(f"🔍 Searching page {page}...")
        params = {"q": query, "per_page": 100, "page": page}
        response = requests.get(SEARCH_CODE_URL, headers=HEADERS, params=params)

        if response.status_code != 200:
            print(f"❌ Error: {response.status_code} - {response.text}")
            break

        items = response.json().get("items", [])
        if not items:
            break

        for item in items:
            repo = item["repository"]
            repos.add((repo["full_name"], repo["html_url"]))

        time.sleep(1)  # GitHub rate limit protection
    return repos

def get_commit_count(full_name):
    url = f"https://api.github.com/repos/{full_name}/commits?per_page=1"
    response = requests.get(url, headers=HEADERS)
    if response.status_code != 200:
        return 0
    link_header = response.headers.get("Link", "")
    match = re.search(r'&page=(\d+)>; rel="last"', link_header)
    if match:
        return int(match.group(1))
    return 1  # Only one commit

def generate_output_filename(base_filename, language=None, stars=None, min_commits=0):
    name_parts = [base_filename.replace(".", "_")]
    if language:
        name_parts.append(f"lang-{language}")
    if stars:
        name_parts.append(f"stars-{stars.replace(' ', '').replace('..', '-').replace('>=', 'ge').replace('<=', 'le').replace('<', 'lt').replace('>', 'gt')}")
    if min_commits > 0:
        name_parts.append(f"mincommits-{min_commits}")
    return "-".join(name_parts) + ".csv"

def write_to_csv(repo_data, filename):
    with open(filename, mode='w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["Repository", "URL", "Commit Count"])
        for name, url, commits in sorted(repo_data, key=lambda x: -x[2]):
            writer.writerow([name, url, commits])
    print(f"\n✅ Wrote {len(repo_data)} repositories to {filename}")

def main():
    args = parse_args()
    search_query = build_search_query(args.filename, args.language, args.stars)
    print(f"\n🔎 GitHub search query: {search_query}")

    raw_repos = get_repositories_with_file(search_query, max_pages=args.max_pages)
    print(f"\n📦 Found {len(raw_repos)} candidate repositories. Filtering by minimum commits ≥ {args.min_commits}...\n")

    filtered_repos = []
    for full_name, url in raw_repos:
        commit_count = get_commit_count(full_name)
        print(f"{full_name}: {commit_count} commits")
        if commit_count >= args.min_commits:
            filtered_repos.append((full_name, url, commit_count))
        time.sleep(1)

    output_filename = generate_output_filename(
        args.filename,
        language=args.language,
        stars=args.stars,
        min_commits=args.min_commits,
    )

    write_to_csv(filtered_repos, output_filename)

if __name__ == "__main__":
    main()

