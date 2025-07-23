#!/usr/bin/env python3
"""
Script to partial clone GitHub repositories from a CSV file.
Usage: python clone_repos.py <csv_file> <output_directory>

Uses --filter=blob:none for partial cloning (metadata only).
Files can be fetched on-demand later using git checkout or git show.
"""

import argparse
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse


def is_valid_github_url(url):
    """Check if the URL is a valid GitHub repository URL."""
    try:
        parsed = urlparse(url)
        return (
            parsed.scheme in ('http', 'https') and
            parsed.netloc.lower() in ('github.com', 'www.github.com') and
            len(parsed.path.strip('/').split('/')) >= 2
        )
    except Exception:
        return False


def get_repo_name(url):
    """Extract repository name from GitHub URL."""
    try:
        parsed = urlparse(url)
        path_parts = parsed.path.strip('/').split('/')
        if len(path_parts) >= 2:
            user_name = path_parts[0]
            repo_name = path_parts[1]
            # Remove .git suffix if present
            if repo_name.endswith('.git'):
                repo_name = repo_name[:-4]
            return f'{user_name}-{repo_name}'
        return None
    except Exception:
        return None


def partial_clone_repo(url, output_dir, repo_name, token=None, delay=0):
    """Perform partial clone of a repository with blob filtering."""
    clone_path = os.path.join(output_dir, repo_name)
    
    # Add delay to avoid rate limiting
    if delay > 0:
        time.sleep(delay)
    
    # Skip if directory already exists
    if os.path.exists(clone_path):
        print(f"⚠️  Directory '{repo_name}' already exists, skipping...")
        return True, repo_name
    
    # Add token to URL if provided
    if token:
        parsed = urlparse(url)
        if parsed.netloc.lower() in ('github.com', 'www.github.com'):
            # Insert token into URL: https://token@github.com/user/repo.git
            url = f"{parsed.scheme}://{token}@{parsed.netloc}{parsed.path}"
    
    # Retry logic for rate limiting
    max_retries = 3
    retry_delay = 5
    
    for attempt in range(max_retries):
        try:
            if attempt > 0:
                print(f"🔄 Retrying {repo_name} (attempt {attempt + 1}/{max_retries})...")
            else:
                print(f"🔄 Partial cloning {repo_name} (metadata only)...")
            
            # Perform partial clone with blob filtering (no file contents) and no checkout
            result = subprocess.run([
                'git', 'clone', '--filter=blob:none', '--no-checkout', url, clone_path
            ], capture_output=True, text=True, timeout=300)
            
            if result.returncode == 0:
                print(f"✅ Successfully partial cloned {repo_name}")
                return True, repo_name
            else:
                error_msg = result.stderr.strip().lower()
                
                # Check for rate limiting errors
                if any(phrase in error_msg for phrase in ['rate limit', 'too many requests', '429', 'api rate limit']):
                    if attempt < max_retries - 1:
                        wait_time = retry_delay * (2 ** attempt)  # Exponential backoff
                        print(f"⏱️  Rate limited, waiting {wait_time} seconds before retry...")
                        time.sleep(wait_time)
                        continue
                    else:
                        print(f"❌ Rate limited and max retries reached for {repo_name}")
                        return False, repo_name
                
                # Other errors
                print(f"❌ Failed to partial clone {repo_name}: {result.stderr.strip()}")
                return False, repo_name
                
        except subprocess.TimeoutExpired:
            print(f"⏰ Timeout while partial cloning {repo_name}")
            if attempt < max_retries - 1:
                time.sleep(retry_delay)
                continue
            return False, repo_name
        except Exception as e:
            print(f"❌ Error partial cloning {repo_name}: {str(e)}")
            if attempt < max_retries - 1:
                time.sleep(retry_delay)
                continue
            return False, repo_name
    
    return False, repo_name


def clone_worker(args_tuple):
    """Worker function for parallel cloning."""
    url, output_dir, repo_name, token, delay = args_tuple
    return partial_clone_repo(url, output_dir, repo_name, token, delay)


def read_urls_from_csv(csv_file):
    """Read GitHub URLs from CSV file (one URL per line)."""
    urls = []
    
    try:
        with open(csv_file, 'r', encoding='utf-8') as file:
            for line_num, line in enumerate(file, 1):
                line = line.strip()
                if not line:  # Skip empty lines
                    continue
                    
                # Remove any quotes that might be around the URL
                url = line.strip('"\'')
                
                if is_valid_github_url(url):
                    urls.append(url)
                else:
                    print(f"⚠️  Line {line_num}: Invalid GitHub URL: {line}")
                    
    except FileNotFoundError:
        print(f"❌ CSV file '{csv_file}' not found")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error reading CSV file: {str(e)}")
        sys.exit(1)
    
    return urls


def main():
    parser = argparse.ArgumentParser(
        description="Partial clone GitHub repositories from a CSV file (metadata only)"
    )
    parser.add_argument(
        'csv_file',
        help='Path to CSV file containing GitHub URLs'
    )
    parser.add_argument(
        'output_dir',
        help='Directory where repositories will be cloned'
    )
    parser.add_argument(
        '--delay',
        type=float,
        default=0.5,
        help='Delay between requests in seconds (default: 0.5)'
    )
    parser.add_argument(
        '--workers', '-j',
        type=int,
        default=4,
        help='Number of parallel workers (default: 4)'
    )

    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Show what would be cloned without actually cloning'
    )
    
    args = parser.parse_args()
    
    # Check if git is available
    try:
        subprocess.run(['git', '--version'], capture_output=True, check=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("❌ Git is not installed or not available in PATH")
        sys.exit(1)
    
    # Check if CSV file exists
    if not os.path.isfile(args.csv_file):
        print(f"❌ CSV file '{args.csv_file}' does not exist")
        sys.exit(1)
    
    # Create output directory if it doesn't exist
    try:
        os.makedirs(args.output_dir, exist_ok=True)
    except Exception as e:
        print(f"❌ Cannot create output directory '{args.output_dir}': {str(e)}")
        sys.exit(1)
    
    # Read URLs from CSV
    print(f"📖 Reading URLs from {args.csv_file}...")
    urls = read_urls_from_csv(args.csv_file)
    
    if not urls:
        print("❌ No valid GitHub URLs found in the CSV file")
        sys.exit(1)
    
    print(f"📋 Found {len(urls)} repository URLs")
    
 
    
    print(f"👥 Using {args.workers} parallel workers")
    print(f"⏱️  Delay between requests: {args.delay} seconds")
    
    token = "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"

    # Prepare arguments for workers
    clone_args = []
    for i, url in enumerate(urls):
        repo_name = get_repo_name(url)
        if not repo_name:
            print(f"⚠️  Cannot extract repository name from: {url}")
            continue
        # Stagger the delays for parallel workers
        delay = args.delay * (i % args.workers)
        clone_args.append((url, args.output_dir, repo_name, token, delay))
    
    if not clone_args:
        print("❌ No valid repositories to clone")
        sys.exit(1)
    
    if args.dry_run:
        print("\n🔍 DRY RUN - Would clone:")
        for url, output_dir, repo_name, token, delay in clone_args:
            print(f"  - {repo_name} from {url} (delay: {delay}s)")
        return
    
    # Process repositories in parallel
    success_count = 0
    failed_repos = []
    
    print(f"\n🚀 Starting parallel cloning...")
    
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        # Submit all tasks
        future_to_repo = {
            executor.submit(clone_worker, args): args[2] 
            for args in clone_args
        }
        
        # Process completed tasks
        for future in as_completed(future_to_repo):
            repo_name = future_to_repo[future]
            try:
                success, repo = future.result()
                if success:
                    success_count += 1
                else:
                    failed_repos.append(repo)
            except Exception as e:
                print(f"❌ Unexpected error with {repo_name}: {str(e)}")
                failed_repos.append(repo_name)
    
    # Summary
    print(f"\n{'='*50}")
    print(f"📊 SUMMARY")
    print(f"{'='*50}")
    print(f"✅ Successfully cloned: {success_count}/{len(clone_args)} repositories")
    
    if failed_repos:
        print(f"❌ Failed to clone: {len(failed_repos)} repositories")
        print("Failed repositories:")
        for repo in failed_repos:
            print(f"  - {repo}")
    
    if args.dry_run:
        print("🔍 This was a dry run - no repositories were actually cloned")


if __name__ == "__main__":
    main()