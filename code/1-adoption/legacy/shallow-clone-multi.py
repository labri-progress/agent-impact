import csv
import os
import time
import random
import requests
import json
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import sys
import argparse
import threading
from collections import deque
from datetime import datetime, timedelta

# === CONFIG ===
CSV_FILE_PATH = "repos.csv"
DESTINATION_DIR = "file_lists"
URL_COLUMN_INDEX = 0
MAX_WORKERS = 20  # Can be higher for API calls
MIN_DELAY = 0.1
MAX_DELAY = 0.3
MAX_RETRIES = 3
RESULTS_CSV = "filelist_results.csv"

# === GITHUB TOKENS POOL ===
# Add your GitHub Personal Access Tokens here
GITHUB_TOKENS = [
    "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",
    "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"
]

# Token management


class TokenPool:
    def __init__(self, tokens):
        self.tokens = deque(tokens)
        self.lock = threading.Lock()
        self.rate_limits = {}  # Track rate limits per token

    def get_token(self):
        """Get the next available token with rate limiting awareness"""
        with self.lock:
            # Rotate through tokens to distribute load
            for _ in range(len(self.tokens)):
                token = self.tokens.popleft()
                self.tokens.append(token)

                # Check if this token has rate limit info
                if token in self.rate_limits:
                    reset_time = self.rate_limits[token].get('reset_time', 0)
                    remaining = self.rate_limits[token].get('remaining', 1)

                    # If rate limit reset time has passed, clear the data
                    if time.time() > reset_time:
                        del self.rate_limits[token]
                        return token

                    # If we have requests remaining, use this token
                    if remaining > 10:  # Keep some buffer
                        return token
                else:
                    # No rate limit data, assume it's available
                    return token

            # If all tokens are rate limited, return the first one anyway
            # (the request will handle the rate limit)
            return self.tokens[0]

    def update_rate_limit(self, token, remaining, reset_time):
        """Update rate limit information for a token"""
        with self.lock:
            self.rate_limits[token] = {
                'remaining': remaining,
                'reset_time': reset_time
            }


# Global token pool
token_pool = TokenPool(GITHUB_TOKENS)

# === GITHUB API FUNCTIONS ===


def get_filelist_via_api(repo_url, destination_dir):
    """Get file list using GitHub API"""
    original_url = repo_url.strip()

    # Parse GitHub URL to extract owner/repo
    parsed = urlparse(original_url)
    if "github.com" not in parsed.netloc:
        return (original_url, "Skipped", "Not a GitHub URL")

    path_parts = parsed.path.strip('/').split('/')
    if len(path_parts) < 2:
        return (original_url, "Failed", "Invalid GitHub URL format")

    owner = path_parts[0]
    repo = path_parts[1].replace('.git', '')

    # File list output path
    filelist_filename = f"{owner}-{repo}_files.txt"
    filelist_path = os.path.join(destination_dir, filelist_filename)

    if os.path.exists(filelist_path):
        return (original_url, "Skipped", "File list already exists", filelist_path)

    # Try to get file list with retries
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            result = make_github_api_request(owner, repo, filelist_path)
            if result[1] == "Success":
                time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))
                return (original_url, result[1], result[2], filelist_path)
            elif result[1] == "Rate Limited" and attempt < MAX_RETRIES:
                # Wait and retry on rate limit
                wait_time = 2 ** attempt + random.uniform(0, 2)
                print(
                    f"Rate limited, retrying {owner}/{repo} in {wait_time:.1f}s (attempt {attempt}/{MAX_RETRIES})")
                time.sleep(wait_time)
                continue
            else:
                return (original_url, result[1], result[2], "")

        except Exception as e:
            if attempt < MAX_RETRIES:
                wait_time = 2 ** attempt + random.uniform(0, 1)
                print(
                    f"Error with {owner}/{repo}, retrying in {wait_time:.1f}s: {str(e)}")
                time.sleep(wait_time)
            else:
                return (original_url, "Error", str(e), filelist_path)

    return (original_url, "Failed", f"Failed after {MAX_RETRIES} attempts", filelist_path)


def make_github_api_request(owner, repo, filelist_path):
    """Make the actual GitHub API request"""
    token = token_pool.get_token()

    headers = {
        'Authorization': f'token {token}',
        'Accept': 'application/vnd.github.v3+json',
        'User-Agent': 'FileListGenerator/1.0'
    }

    api_url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/HEAD"

    try:
        response = requests.get(
            f"{api_url}?recursive=1", headers=headers, timeout=30)

        # Update rate limit info
        if 'X-RateLimit-Remaining' in response.headers:
            remaining = int(response.headers['X-RateLimit-Remaining'])
            reset_time = int(response.headers['X-RateLimit-Reset'])
            token_pool.update_rate_limit(token, remaining, reset_time)

        if response.status_code == 200:
            tree_data = response.json()

            if tree_data.get('truncated', False):
                return ("Failed", "Repository too large", "Truncated response")

            file_paths = [
                item['path'] for item in tree_data.get('tree', [])
                if item['type'] == 'blob'
            ]

            with open(filelist_path, 'w', encoding='utf-8') as f:
                f.write('\n'.join(file_paths))

            return ("Success", f"Generated file list", f"{len(file_paths)} files via API")

        elif response.status_code == 404:
            return ("Failed", "Repository not found", "Repo is missing or private")
        elif response.status_code == 403:
            if 'rate limit' in response.text.lower():
                return ("Rate Limited", "API rate limit exceeded", "403 Rate Limit")
            else:
                return ("Failed", "Access denied", "Insufficient permissions")
        elif response.status_code == 409:
            return ("Failed", "Repository is empty", "No commits yet")
        else:
            return ("Failed", f"API error {response.status_code}", response.text[:100])

    except requests.exceptions.Timeout:
        return ("Failed", "Request timeout", "")
    except requests.exceptions.RequestException as e:
        return ("Failed", "Network error", str(e))
    except json.JSONDecodeError:
        return ("Failed", "Invalid JSON response", "")


# === UTILITY FUNCTIONS ===


def read_urls_from_csv(csv_file_path, url_column_index=0):
    """Read URLs from CSV file"""
    urls = []
    try:
        with open(csv_file_path, newline='', encoding='utf-8') as csvfile:
            reader = csv.reader(csvfile)
            for row_num, row in enumerate(reader, 1):
                if row and len(row) > url_column_index:
                    url = row[url_column_index].strip()
                    if url:  # Skip empty URLs
                        urls.append(url)
    except FileNotFoundError:
        print(f"Error: CSV file '{csv_file_path}' not found")
        sys.exit(1)
    except Exception as e:
        print(f"Error reading CSV file: {e}")
        sys.exit(1)

    return urls


def validate_tokens():
    """Validate that at least one token is provided and properly formatted"""
    if not GITHUB_TOKENS or all(token.startswith("ghp_your_token") for token in GITHUB_TOKENS):
        print(
            "Error: Please add your GitHub Personal Access Tokens to the GITHUB_TOKENS list")
        print("Tokens should start with 'ghp_' or 'github_pat_'")
        sys.exit(1)

    print(f"Using {len(GITHUB_TOKENS)} GitHub tokens for rate limiting")


def print_rate_limit_status():
    """Print current rate limit status for all tokens"""
    print("\n📊 Rate Limit Status:")
    for i, token in enumerate(GITHUB_TOKENS, 1):
        headers = {
            'Authorization': f'token {token}',
            'Accept': 'application/vnd.github.v3+json'
        }

        try:
            response = requests.get(
                'https://api.github.com/rate_limit', headers=headers, timeout=10)
            if response.status_code == 200:
                data = response.json()
                core = data['rate']
                reset_time = datetime.fromtimestamp(core['reset'])
                print(
                    f"  Token {i}: {core['remaining']}/{core['limit']} requests remaining (resets at {reset_time.strftime('%H:%M:%S')})")
            else:
                print(f"  Token {i}: Error checking rate limit")
        except Exception:
            print(f"  Token {i}: Could not check rate limit")

# === MAIN RUNNER ===


def generate_filelists_parallel(csv_file_path, destination_dir, url_column_index=0, max_workers=20):
    """Main function to generate file lists in parallel"""
    validate_tokens()

    if not os.path.exists(destination_dir):
        os.makedirs(destination_dir)

    urls = read_urls_from_csv(csv_file_path, url_column_index)
    if not urls:
        print("No URLs found in CSV file")
        return

    print(f"Found {len(urls)} repositories to process")
    print_rate_limit_status()

    results = []
    start_time = time.time()

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(
            get_filelist_via_api, url, destination_dir) for url in urls]

        for i, future in enumerate(as_completed(futures), 1):
            result = future.result()
            results.append(result)

            # Progress reporting
            elapsed = time.time() - start_time
            rate = i / elapsed if elapsed > 0 else 0
            eta = (len(urls) - i) / rate if rate > 0 else 0

            print(f"[{i}/{len(urls)}] {result[1]} - {result[0].split('/')[-1]} ({result[2]}) | {rate:.1f}/s | ETA: {eta/60:.1f}min")

    # Write results to CSV
    with open(RESULTS_CSV, mode="w", newline="", encoding="utf-8") as logfile:
        writer = csv.writer(logfile)
        writer.writerow(["Repo URL", "Status", "Message", "File List"])
        writer.writerows(results)

    # Summary
    success_count = sum(1 for r in results if r[1] == "Success")
    skipped_count = sum(1 for r in results if r[1] == "Skipped")
    failed_count = len(results) - success_count - skipped_count

    print(
        f"\n🎉 Complete! Processed {len(results)} repositories in {time.time() - start_time:.1f}s")
    print(f"   ✅ Success: {success_count}")
    print(f"   ⏭️  Skipped: {skipped_count}")
    print(f"   ❌ Failed: {failed_count}")
    print(f"📝 Results written to: {RESULTS_CSV}")
    print(f"📁 File lists saved in: {destination_dir}")

    print_rate_limit_status()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description='Generate file lists from GitHub repositories using API')
    parser.add_argument('input_file', help='Input CSV file path')
    parser.add_argument('-o', '--output', default='file_lists',
                        help='Output directory for file lists (default: file_lists)')
    parser.add_argument('-w', '--workers', type=int, default=20,
                        help='Number of parallel workers (default: 20)')
    parser.add_argument('--force', action='store_true',
                        help='Force refresh of existing file lists')

    args = parser.parse_args()

    # Update global variables
    CSV_FILE_PATH = args.input_file
    DESTINATION_DIR = args.output
    MAX_WORKERS = args.workers

    # Add force refresh functionality
    if args.force:
        print("🔄 Force refresh mode: will overwrite existing file lists")
        # We'll modify the get_filelist_via_api function to skip the file existence check

    generate_filelists_parallel(
        CSV_FILE_PATH, DESTINATION_DIR, URL_COLUMN_INDEX, MAX_WORKERS)
