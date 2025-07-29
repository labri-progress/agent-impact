import requests
import csv
import time
import re
import argparse
import sys
from datetime import datetime, timedelta

GITHUB_TOKEN = "fillme"  # Optional but recommended for higher rate limits
HEADERS = {
    "Accept": "application/vnd.github.v3+json",
    "User-Agent": "GitHub-Repo-Search-Script"
}

# Only add Authorization header if token is provided and not placeholder
if GITHUB_TOKEN and GITHUB_TOKEN != "fillme":
    HEADERS["Authorization"] = f"token {GITHUB_TOKEN}"

SEARCH_CODE_URL = "https://api.github.com/search/code"
SEARCH_REPOS_URL = "https://api.github.com/search/repositories"

def parse_args():
    parser = argparse.ArgumentParser(description="Search GitHub for repos containing a specific file")
    parser.add_argument("--filename", type=str, required=True, help="File name to search for (e.g., Claude.md)")
    parser.add_argument("--language", type=str, help="Primary repo language (e.g., Python)")
    parser.add_argument("--stars", type=str, help='Star filter (e.g., ">=100", "50..500")')
    parser.add_argument("--min-commits", type=int, default=0, help="Minimum number of commits (default: 0)")
    parser.add_argument("--max-pages", type=int, default=10, help="Maximum number of pages to search (default: 10)")
    parser.add_argument("--strategy", type=str, choices=["filename-first", "repo-first", "time-slice"], 
                       default="filename-first", help="Search strategy to use (default: filename-first)")
    parser.add_argument("--debug", action="store_true", help="Enable debug output")
    return parser.parse_args()

def build_code_search_query(filename, language=None):
    """Build code search query (filename only, no stars filter)"""
    terms = [f"filename:{filename}"]
    if language:
        terms.append(f"language:{language}")
    return " ".join(terms)

def build_repo_search_query(language=None, stars=None):
    """Build repository search query (with stars filter)"""
    terms = []
    if language:
        terms.append(f"language:{language}")
    if stars:
        terms.append(f"stars:{stars}")
    # Add a minimal search term to avoid empty query
    if not terms:
        terms.append("is:public")
    elif len(terms) == 1 and terms[0].startswith("stars:"):
        terms.append("is:public")
    return " ".join(terms)

def search_repositories_by_filter(language=None, stars=None, max_pages=10, debug=False):
    """Search repositories using repository filters (stars, language)"""
    query = build_repo_search_query(language, stars)
    repos = set()
    
    print(f"🔍 Searching repositories with query: '{query}'")
    
    for page in range(1, max_pages + 1):
        print(f"   📄 Page {page}...")
        
        params = {
            "q": query,
            "per_page": 100,
            "page": page,
            "sort": "stars",
            "order": "desc"
        }
        
        try:
            response = requests.get(SEARCH_REPOS_URL, headers=HEADERS, params=params, timeout=30)
            
            if debug:
                print(f"DEBUG: Response status: {response.status_code}")
            
            if response.status_code != 200:
                print(f"❌ Error: {response.status_code} - {response.text}")
                break

            data = response.json()
            items = data.get("items", [])
            
            if not items:
                break

            for repo in items:
                repos.add((repo["full_name"], repo["html_url"], repo["stargazers_count"]))

            time.sleep(2)
            
        except requests.exceptions.RequestException as e:
            print(f"❌ Request failed: {e}")
            break
    
    return repos

def check_file_exists_in_repo(repo_name, filename, debug=False):
    """Check if a specific file exists in a repository"""
    # Use the search API to check if the file exists in this specific repo
    query = f"filename:{filename} repo:{repo_name}"
    
    params = {
        "q": query,
        "per_page": 1
    }
    
    try:
        response = requests.get(SEARCH_CODE_URL, headers=HEADERS, params=params, timeout=30)
        
        if response.status_code == 200:
            data = response.json()
            return data.get("total_count", 0) > 0
        else:
            if debug:
                print(f"DEBUG: File check failed for {repo_name}: {response.status_code}")
            return False
            
    except requests.exceptions.RequestException as e:
        if debug:
            print(f"DEBUG: File check error for {repo_name}: {e}")
        return False

def get_repositories_with_file_filename_first(filename, language=None, stars=None, max_pages=10, debug=False):
    """Strategy 1: Search by filename first, then filter by stars"""
    # First, get all repos containing the file
    query = build_code_search_query(filename, language)
    print(f"🔍 Step 1: Searching for files with query: '{query}'")
    
    repos = set()
    for page in range(1, max_pages + 1):
        print(f"   📄 Page {page}...")
        
        params = {
            "q": query,
            "per_page": 100,
            "page": page
        }
        
        try:
            response = requests.get(SEARCH_CODE_URL, headers=HEADERS, params=params, timeout=30)
            
            if response.status_code != 200:
                print(f"❌ Error: {response.status_code} - {response.text}")
                break

            data = response.json()
            items = data.get("items", [])
            
            if not items:
                break

            for item in items:
                repo = item["repository"]
                repos.add((repo["full_name"], repo["html_url"]))

            time.sleep(2)
            
        except requests.exceptions.RequestException as e:
            print(f"❌ Request failed: {e}")
            break
    
    print(f"📦 Found {len(repos)} repositories with the file")
    
    # Now filter by stars if specified
    if stars:
        print(f"🔍 Step 2: Filtering by stars ({stars})...")
        filtered_repos = []
        
        for repo_name, repo_url in repos:
            repo_info = get_repository_info(repo_name, debug)
            if repo_info and matches_star_filter(repo_info["stargazers_count"], stars):
                filtered_repos.append((repo_name, repo_url))
            time.sleep(1)
        
        print(f"⭐ {len(filtered_repos)} repositories match star criteria")
        return filtered_repos
    
    return list(repos)

def get_repositories_with_file_repo_first(filename, language=None, stars=None, max_pages=10, debug=False):
    """Strategy 2: Search repositories by filters first, then check for file"""
    # First, get repositories matching the criteria
    repos_with_stars = search_repositories_by_filter(language, stars, max_pages, debug)
    print(f"📦 Found {len(repos_with_stars)} repositories matching criteria")
    
    # Now check which ones contain the file
    print(f"🔍 Step 2: Checking which repositories contain '{filename}'...")
    
    repos_with_file = []
    for i, (repo_name, repo_url, star_count) in enumerate(repos_with_stars, 1):
        print(f"   [{i}/{len(repos_with_stars)}] Checking {repo_name}...")
        
        if check_file_exists_in_repo(repo_name, filename, debug):
            repos_with_file.append((repo_name, repo_url))
        
        time.sleep(1.5)  # Be conservative with API calls
    
    print(f"📄 {len(repos_with_file)} repositories contain the file")
    return repos_with_file

def get_repositories_with_file_time_slice(filename, language=None, stars=None, max_pages=10, debug=False):
    """Strategy 3: Use time-based slicing to get more results"""
    print("🔍 Using time-slice strategy to overcome 1000 result limit...")
    
    # Define time ranges (e.g., by year)
    current_year = datetime.now().year
    all_repos = set()
    
    for year in range(current_year - 5, current_year + 1):  # Last 5 years
        start_date = f"{year}-01-01"
        end_date = f"{year}-12-31"
        
        query = build_code_search_query(filename, language)
        query += f" created:{start_date}..{end_date}"
        
        print(f"   📅 Searching repositories created in {year}...")
        
        year_repos = set()
        for page in range(1, max_pages + 1):
            params = {
                "q": query,
                "per_page": 100,
                "page": page
            }
            
            try:
                response = requests.get(SEARCH_CODE_URL, headers=HEADERS, params=params, timeout=30)
                
                if response.status_code != 200:
                    break

                data = response.json()
                items = data.get("items", [])
                
                if not items:
                    break

                for item in items:
                    repo = item["repository"]
                    year_repos.add((repo["full_name"], repo["html_url"]))

                time.sleep(2)
                
            except requests.exceptions.RequestException as e:
                print(f"❌ Request failed for {year}: {e}")
                break
        
        print(f"      Found {len(year_repos)} repositories from {year}")
        all_repos.update(year_repos)
    
    print(f"📦 Total unique repositories found: {len(all_repos)}")
    
    # Filter by stars if specified
    if stars:
        print(f"🔍 Filtering by stars ({stars})...")
        filtered_repos = []
        
        for repo_name, repo_url in all_repos:
            repo_info = get_repository_info(repo_name, debug)
            if repo_info and matches_star_filter(repo_info["stargazers_count"], stars):
                filtered_repos.append((repo_name, repo_url))
            time.sleep(1)
        
        return filtered_repos
    
    return list(all_repos)

def get_repository_info(full_name, debug=False):
    """Get repository information including star count"""
    url = f"https://api.github.com/repos/{full_name}"
    
    try:
        response = requests.get(url, headers=HEADERS, timeout=30)
        
        if response.status_code == 200:
            return response.json()
        else:
            if debug:
                print(f"DEBUG: Failed to get repo info for {full_name}: {response.status_code}")
            return None
            
    except requests.exceptions.RequestException as e:
        if debug:
            print(f"DEBUG: Repo info error for {full_name}: {e}")
        return None

def matches_star_filter(star_count, stars_filter):
    """Check if a star count matches the filter criteria"""
    if not stars_filter:
        return True
    
    # Parse different star filter formats
    if stars_filter.startswith(">="):
        return star_count >= int(stars_filter[2:])
    elif stars_filter.startswith("<="):
        return star_count <= int(stars_filter[2:])
    elif stars_filter.startswith(">"):
        return star_count > int(stars_filter[1:])
    elif stars_filter.startswith("<"):
        return star_count < int(stars_filter[1:])
    elif ".." in stars_filter:
        min_stars, max_stars = map(int, stars_filter.split(".."))
        return min_stars <= star_count <= max_stars
    else:
        return star_count == int(stars_filter)

def get_commit_count(full_name, debug=False):
    """Get the total number of commits for a repository"""
    url = f"https://api.github.com/repos/{full_name}/commits"
    
    try:
        response = requests.get(url, headers=HEADERS, params={"per_page": 1}, timeout=30)
        
        if response.status_code == 404:
            return 0
        elif response.status_code == 409:
            return 0
        elif response.status_code != 200:
            return 0
        
        commits = response.json()
        if not commits:
            return 0
            
        link_header = response.headers.get("Link", "")
        if link_header:
            match = re.search(r'[?&]page=(\d+)[^>]*>;\s*rel="last"', link_header)
            if match:
                return int(match.group(1))
        
        # Get larger sample to estimate
        response = requests.get(url, headers=HEADERS, params={"per_page": 100}, timeout=30)
        if response.status_code == 200:
            commits = response.json()
            if len(commits) < 100:
                return len(commits)
            else:
                return 100  # Estimate
        
        return 1
        
    except requests.exceptions.RequestException as e:
        if debug:
            print(f"DEBUG: Request failed for {full_name}: {e}")
        return 0

def generate_output_filename(base_filename, language=None, stars=None, min_commits=0, strategy=None):
    """Generate a descriptive filename for the CSV output"""
    name_parts = [base_filename.replace(".", "_")]
    
    if language:
        name_parts.append(f"lang-{language}")
    
    if stars:
        stars_clean = (stars.replace(" ", "")
                           .replace("..", "-")
                           .replace(">=", "ge")
                           .replace("<=", "le")
                           .replace("<", "lt")
                           .replace(">", "gt"))
        name_parts.append(f"stars-{stars_clean}")
    
    if min_commits > 0:
        name_parts.append(f"mincommits-{min_commits}")
    
    if strategy:
        name_parts.append(f"strategy-{strategy}")
    
    return "-".join(name_parts) + ".csv"

def write_to_csv(repo_data, filename):
    """Write repository data to CSV file"""
    with open(filename, mode='w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["Repository", "URL", "Commit Count"])
        
        for name, url, commits in sorted(repo_data, key=lambda x: -x[2]):
            writer.writerow([name, url, commits])
    
    print(f"\n✅ Wrote {len(repo_data)} repositories to {filename}")

def main():
    args = parse_args()
    
    print(f"\n🚀 Starting GitHub search with strategy: {args.strategy}")
    print(f"📋 Parameters:")
    print(f"   - Filename: {args.filename}")
    print(f"   - Language: {args.language}")
    print(f"   - Stars: {args.stars}")
    print(f"   - Min commits: {args.min_commits}")
    
    # Choose search strategy
    if args.strategy == "filename-first":
        raw_repos = get_repositories_with_file_filename_first(
            args.filename, args.language, args.stars, args.max_pages, args.debug
        )
    elif args.strategy == "repo-first":
        raw_repos = get_repositories_with_file_repo_first(
            args.filename, args.language, args.stars, args.max_pages, args.debug
        )
    elif args.strategy == "time-slice":
        raw_repos = get_repositories_with_file_time_slice(
            args.filename, args.language, args.stars, args.max_pages, args.debug
        )
    else:
        print(f"❌ Unknown strategy: {args.strategy}")
        sys.exit(1)
    
    if not raw_repos:
        print("❌ No repositories found. Try:")
        print("  - Using a different search strategy (--strategy)")
        print("  - Adjusting filters")
        print("  - Adding a GitHub token for higher rate limits")
        sys.exit(1)
    
    print(f"\n📊 Getting commit counts for {len(raw_repos)} repositories...")
    
    # Filter repositories by commit count
    filtered_repos = []
    for i, (full_name, url) in enumerate(raw_repos, 1):
        commit_count = get_commit_count(full_name, args.debug)
        print(f"[{i}/{len(raw_repos)}] {full_name}: {commit_count} commits")
        
        if commit_count >= args.min_commits:
            filtered_repos.append((full_name, url, commit_count))
        
        time.sleep(1.5)

    if not filtered_repos:
        print(f"\n❌ No repositories found with at least {args.min_commits} commits.")
        sys.exit(1)

    # Generate output filename and write results
    output_filename = generate_output_filename(
        args.filename,
        language=args.language,
        stars=args.stars,
        min_commits=args.min_commits,
        strategy=args.strategy
    )

    write_to_csv(filtered_repos, output_filename)
    print(f"🎉 Success! {len(filtered_repos)} repositories meet your criteria.")
    
    # Print strategy recommendations
    print(f"\n💡 Strategy used: {args.strategy}")
    if args.strategy == "filename-first" and args.stars:
        print("   - Good for specific files, but limited by GitHub's 1000 result cap")
        print("   - Try 'repo-first' strategy for better star filtering")
    elif args.strategy == "repo-first":
        print("   - Good for star/language filtering, but slower file checking")
        print("   - Most accurate for star-based searches")
    elif args.strategy == "time-slice":
        print("   - Best for getting more than 1000 results")
        print("   - Slower but more comprehensive")

if __name__ == "__main__":
    main()
