import csv
import os
import subprocess
import time
import random
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import sys
import argparse

# === CONFIG ===
CSV_FILE_PATH = "repos.csv"
DESTINATION_DIR = "cloned_repos"
URL_COLUMN_INDEX = 0
MAX_WORKERS = 6
MIN_DELAY = 0.2
MAX_DELAY = 0.8
MAX_RETRIES = 3
RESULTS_CSV = "clone_results.csv"

GITHUB_USERNAME = "rrobbes"
GITHUB_PAT = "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"  # Replace or load via env var

# === SECURE URL REWRITING ===
def inject_pat(url):
    parsed = urlparse(url.strip())
    if parsed.scheme == "https" and "github.com" in parsed.netloc:
        return f"https://{GITHUB_USERNAME}:{GITHUB_PAT}@github.com{parsed.path}"
    return url

# === CLONE FUNCTION WITH RETRIES AND LOGGING ===
def clone_repo_with_logging(repo_url, destination_dir):
    original_url = repo_url.strip()
    if not original_url.startswith("http"):
        return (original_url, "Skipped", "Invalid URL")

    repo_url_with_auth = inject_pat(original_url)
    repo_name = original_url.rstrip("/").split("/")[-1].replace(".git", "")
    repo_auth = original_url.rstrip("/").split("/")[-2].replace(".git", "")
    repo_path = os.path.join(destination_dir, f"{repo_auth}-{repo_name}")

    if os.path.exists(repo_path):
        return (original_url, "Skipped", "Already exists")

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            subprocess.run(
                ["git", "clone", repo_url_with_auth, repo_path],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))
            return (original_url, "Cloned", "")
        except subprocess.CalledProcessError:
            if attempt < MAX_RETRIES:
                wait_time = 2 ** attempt + random.uniform(0, 1)
                print(f"Retry {attempt}/{MAX_RETRIES} for {repo_name} in {wait_time:.1f}s...")
                time.sleep(wait_time)
            else:
                return (original_url, "Failed", f"CalledProcessError on attempt {attempt}")
        except Exception as e:
            return (original_url, "Error", str(e))

# === READ CSV ===
def read_urls_from_csv(csv_file_path, url_column_index=0):
    urls = []
    with open(csv_file_path, newline='', encoding='utf-8') as csvfile:
        reader = csv.reader(csvfile)
        for row in reader:
            if row and len(row) > url_column_index:
                urls.append(row[url_column_index])
    return urls

# === MAIN RUNNER ===
def clone_repos_parallel_with_logging(csv_file_path, destination_dir, url_column_index=0, max_workers=6):
    if not os.path.exists(destination_dir):
        os.makedirs(destination_dir)

    urls = read_urls_from_csv(csv_file_path, url_column_index)
    results = []

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(clone_repo_with_logging, url, destination_dir) for url in urls]
        for i, future in enumerate(as_completed(futures), 1):
            result = future.result()
            results.append(result)
            print(f"[{i}] {result[0]} → {result[1]}")

    # Write results to CSV
    with open(RESULTS_CSV, mode="w", newline="", encoding="utf-8") as logfile:
        writer = csv.writer(logfile)
        writer.writerow(["Repo URL", "Status", "Message"])
        writer.writerows(results)

    print(f"\n📝 Clone results written to: {RESULTS_CSV}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Filter repositories by activity in 2025 and code lines > 5000')
    parser.add_argument('input_file', help='Input CSV file path')
    parser.add_argument('-o', '--output', default='cloned_repos', 
                        help='Output directories)')
    
    args = parser.parse_args()
    CSV_FILE_PATH = args.input_file
    DESTINATION_DIR = args.output
    clone_repos_parallel_with_logging(CSV_FILE_PATH, DESTINATION_DIR, URL_COLUMN_INDEX, MAX_WORKERS)

