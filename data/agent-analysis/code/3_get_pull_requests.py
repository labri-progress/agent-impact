import sys
import requests
import time
import json
import csv
from urllib.parse import urlparse
from pathlib import Path


PR_STATE = 'all'
OUTPUT_DIR = Path('pr-temp')
OUTPUT_DIR.mkdir(exist_ok=True)
HEADER = ['owner_repo', 'pr_id', 'pr_state', 'pr_is_merged', 'pr_branch_name', 'pr_labels', 'pr_date', 'commits', 'commit_hashes']

token_index = 0

def read_github_repos(file_path):
    repos = []
    with open(file_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line or 'github.com' not in line:
                continue
            parsed = urlparse(line)
            parts = parsed.path.strip('/').split('/')
            if len(parts) >= 2:
                owner, repo_name = parts[0], parts[1]
                repos.append((owner, repo_name))
    return repos

def fetch_prs_and_commits(owner, repo_name):
    prs_url = f"https://api.github.com/repos/{owner}/{repo_name}/pulls"
    pr_params = {'state': PR_STATE, 'per_page': 100, 'page': 1}
    all_prs = []
    summary_rows = []

    while True:
        pr_resp = github_get(prs_url, params=pr_params)
        if pr_resp.status_code != 200:
            print(f"Failed to fetch PRs: {pr_resp.status_code} - {pr_resp.text}")
            return
        
        prs = pr_resp.json()
        if not prs:
            break
        
        first_pr = prs[0]
        first_pr_date = first_pr['created_at']
        if not first_pr_date.startswith('2024') and not first_pr_date.startswith('2025'):
            break

        all_prs.extend(prs)

        if 'Link' not in pr_resp.headers:
            break
        links = pr_resp.headers['Link']
        if 'rel="next"' not in links:
            break

        pr_params['page'] += 1

    print(f"{owner}/{repo_name} {len(all_prs)}")
    repo_full_name = f"{owner}-{repo_name}"
    # directory = Path(f"prs/{repo_full_name}")
    # directory.mkdir(parents=True, exist_ok=True)

    # prs_file = OUTPUT_DIR / repo_full_name / f"{repo_full_name}-prs-raw.json"
    # save_json(all_prs, prs_file)

    for pr in all_prs:
        
        pr_date = pr['created_at']
        if not pr_date.startswith('2024') and not pr_date.startswith('2025'):
            break

        pr_id = pr['number']
        pr_branch_name = pr['head']['ref']
        pr_state = pr['state']
        pr_is_merged = pr.get('merged_at') is not None
        pr_labels = [label['name'] for label in pr.get('labels', [])]
        pr_labels_str = ';'.join(pr_labels)

        # Fetch commits
        commits_url = f"https://api.github.com/repos/{owner}/{repo_name}/pulls/{pr_id}/commits"

        commit_hashes = []
        commit_params = {'per_page': 100, 'page': 1}
        while True:
            commits_resp = github_get(commits_url, params=commit_params)
            if commits_resp.status_code != 200:
                print(f"Error fetching commits: {commits_resp.status_code}")
                break

            commits = commits_resp.json()
            if not commits:
                break

            hashes = [commit['sha'] for commit in commits]
            commit_hashes.extend(hashes)

            if 'Link' not in commits_resp.headers:
                break
            links = commits_resp.headers['Link']
            if 'rel="next"' not in links:
                break

            commit_params['page'] += 1

        commit_hashes_str = ';'.join(commit_hashes)

        # commit_file = OUTPUT_DIR / repo_full_name / f"{repo_full_name}-{pr_id}-commits.json"
        # save_json(commits, commit_file)
        print(f"PR #{pr_id}, {pr_date}, commits: {len(commit_hashes)}")

        summary_rows.append({
            'owner_repo': f'{owner}/{repo_name}',
            'pr_id': pr_id,
            'pr_state': pr_state,
            'pr_is_merged': pr_is_merged,
            'pr_branch_name': pr_branch_name,
            'pr_labels': pr_labels_str,
            'pr_date': pr_date,
            'commits': len(commit_hashes),
            'commit_hashes': commit_hashes_str
        })

    csv_file = OUTPUT_DIR / f"{repo_full_name}-prs.csv"
    save_csv(summary_rows, HEADER , csv_file)

def github_get(url, params=None):
    while True:
        headers = get_headers()
        try:
            resp = requests.get(url, headers=headers, params=params, timeout=10)
            if resp.status_code in [403, 429] and "rate limit" in resp.text.lower():
                print("Rate limit hit. Waiting 60 seconds...")
                time.sleep(60)
                continue
        except:
            print("Error. Waiting 60 seconds...")
            time.sleep(60)
            continue
        return resp

def get_headers():
    global token_index
    token = TOKENS[token_index]
    token_index = (token_index + 1) % len(TOKENS)
    return {
        'Authorization': f'token {token}',
        'Accept': 'application/vnd.github.v3+json'
    }

def save_json(obj, filename):
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2)

def save_csv(rows, header, filename):
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=header)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

REPOS_FILE = sys.argv[1]
TOKEN_1 = sys.argv[2]
TOKEN_2 = sys.argv[3]

TOKENS = []
TOKENS.append(TOKEN_1)
TOKENS.append(TOKEN_2)

repos = read_github_repos(REPOS_FILE)
for owner, repo_name in repos:
    fetch_prs_and_commits(owner, repo_name)
