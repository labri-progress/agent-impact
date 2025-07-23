import csv
import os
import subprocess
import time
import random
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import sys
import argparse
import shutil

# === CONFIG ===
CSV_FILE_PATH = "repos.csv"
DESTINATION_DIR = "file_lists"
URL_COLUMN_INDEX = 0
MAX_WORKERS = 10
MIN_DELAY = 0.2
MAX_DELAY = 0.8
MAX_RETRIES = 3
RESULTS_CSV = "filelist_results_step2.csv"

GITHUB_USERNAME = "rrobbes"
# Replace or load via env var
GITHUB_PAT = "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"

# === SECURE URL REWRITING ===


def inject_pat(url):
    parsed = urlparse(url.strip())
    if parsed.scheme == "https" and "github.com" in parsed.netloc:
        return f"https://{GITHUB_USERNAME}:{GITHUB_PAT}@github.com{parsed.path}"
    return url

# === SHALLOW CLONE AND FILE LIST FUNCTION ===


def get_filelist_with_logging(repo_url, destination_dir):
    original_url = repo_url.strip()
    if not original_url.startswith("http"):
        return (original_url, "Skipped", "Invalid URL")

    repo_url_with_auth = inject_pat(original_url)
    repo_name = original_url.rstrip("/").split("/")[-1].replace(".git", "")
    repo_auth = original_url.rstrip("/").split("/")[-2].replace(".git", "")

    # File list output path
    filelist_filename = f"{repo_auth}-{repo_name}_files.txt"
    filelist_path = os.path.join(destination_dir, filelist_filename)

    # Temporary clone directory
    temp_clone_dir = os.path.join(
        destination_dir, f"temp_{repo_auth}-{repo_name}")

    if os.path.exists(filelist_path):
        return (original_url, "Skipped", "File list already exists")

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            # Shallow clone with no checkout
            subprocess.run(
                ["git", "clone", "--depth", "1", "--no-checkout",
                    repo_url_with_auth, temp_clone_dir],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )

            # Change to the cloned directory and get file list
            try:
                result = subprocess.run(
                    ["git", "ls-tree", "-r", "--name-only", "HEAD"],
                    cwd=temp_clone_dir,
                    check=True,
                    capture_output=True,
                    text=True
                )

                # Write file list to output file
                with open(filelist_path, 'w', encoding='utf-8') as f:
                    f.write(result.stdout)

                # Clean up temporary directory
                shutil.rmtree(temp_clone_dir, ignore_errors=True)

                time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))

                # Count files for reporting
                file_count = len(result.stdout.strip().split(
                    '\n')) if result.stdout.strip() else 0
                return (original_url, "Success", f"Generated file list with {file_count} files", filelist_path)

            except subprocess.CalledProcessError as e:
                shutil.rmtree(temp_clone_dir, ignore_errors=True)
                return (original_url, "Failed", f"Failed to get file list: {e}", "")

        except subprocess.CalledProcessError:
            # Clean up on clone failure
            shutil.rmtree(temp_clone_dir, ignore_errors=True)

            if attempt < MAX_RETRIES:
                wait_time = 2 ** attempt + random.uniform(0, 1)
                print(
                    f"Retry {attempt}/{MAX_RETRIES} for {repo_name} in {wait_time:.1f}s...")
                time.sleep(wait_time)
            else:
                return (original_url, "Failed", f"Clone failed after {attempt} attempts", "")
        except Exception as e:
            shutil.rmtree(temp_clone_dir, ignore_errors=True)
            return (original_url, "Error", str(e), "")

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


def generate_filelists_parallel(csv_file_path, destination_dir, url_column_index=0, max_workers=6):
    if not os.path.exists(destination_dir):
        os.makedirs(destination_dir)

    urls = read_urls_from_csv(csv_file_path, url_column_index)
    results = []

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(
            get_filelist_with_logging, url, destination_dir) for url in urls]
        for i, future in enumerate(as_completed(futures), 1):
            result = future.result()
            results.append(result)
            print(f"[{i}] {result[0]} → {result[1]} ({result[2]})")

    # Write results to CSV
    with open(RESULTS_CSV, mode="w", newline="", encoding="utf-8") as logfile:
        writer = csv.writer(logfile)
        writer.writerow(["Repo URL", "Status", "Message", "File Path"])
        writer.writerows(results)

    print(f"\n📝 File list generation results written to: {RESULTS_CSV}")
    print(f"📁 File lists saved in: {destination_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description='Generate file lists from repositories using shallow clones')
    parser.add_argument('input_file', help='Input CSV file path')
    parser.add_argument('-o', '--output', default='file_lists',
                        help='Output directory for file lists')

    args = parser.parse_args()
    CSV_FILE_PATH = args.input_file
    DESTINATION_DIR = args.output
    generate_filelists_parallel(
        CSV_FILE_PATH, DESTINATION_DIR, URL_COLUMN_INDEX, MAX_WORKERS)
