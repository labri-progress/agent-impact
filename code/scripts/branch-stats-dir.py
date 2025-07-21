import git
import csv
import re
import os
import sys

# === CONFIGURATION ===
REPO_PATH = sys.argv[1]  # Path to the repo
BRANCH_NAME_PATTERNS = [r'.*codex/.*', r'.*copilot/.*', r'.*jetbrains-junie/.*']  # List of regex patterns
OUTPUT_DIR = './repo_csvs'  # Where to store CSV files


def matches_any_pattern(name, patterns):
    return any(re.match(pattern, name) for pattern in patterns)


def process_repo(repo_path):
    repo_name = os.path.basename(repo_path.rstrip('/'))
    output_csv = os.path.join(OUTPUT_DIR, f'{repo_name}_commits.csv')
    print(f"\n🔍 Processing repo: {repo_name}")

    try:
        repo = git.Repo(repo_path)
    except git.exc.InvalidGitRepositoryError:
        print(f"⚠️ Skipping: {repo_name} is not a valid Git repo.")
        return

    # Optional: fetch latest from remote
    try:
        repo.remotes.origin.fetch()
    except Exception:
        pass  # Ignore if no remote or offline

    # Gather all branches (local and remote)
    branches = []
    for ref in repo.references:
        if isinstance(ref, git.Head):
            branches.append(('local', ref.name))
        elif isinstance(ref, git.RemoteReference):
            branches.append(('remote', ref.name))

    seen_commits = {}
    with open(output_csv, mode='w', newline='', encoding='utf-8') as file:
        writer = csv.writer(file)
        writer.writerow(['branch_type', 'branch_name', 'commit_hash', 'author', 'date', 'message'])

        for branch_type, full_branch_name in branches:
            short_name = os.path.basename(full_branch_name)

            if not matches_any_pattern(full_branch_name, BRANCH_NAME_PATTERNS):
                continue

            try:
                print(f" → {branch_type} branch: {full_branch_name}")

                
                repo.git.checkout(full_branch_name)
                
                for commit in repo.iter_commits(full_branch_name):
                    if commit.hexsha not in seen_commits:
                        seen_commits[commit.hexsha] = (branch_type, full_branch_name, commit)

            except Exception as e:
                print(f"  ⚠️ Error checking out {full_branch_name}: {e}")

        for sha, (branch_type, branch_name, commit) in seen_commits.items():
            writer.writerow([
                branch_type,
                branch_name,
                commit.hexsha,
                commit.author.name,
                commit.committed_datetime.isoformat(),
                commit.message.strip()
            ])

    print(f"✅ Finished: {repo_name} → {output_csv}")


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    for entry in os.scandir(REPO_PATH):
        if entry.is_dir():
            process_repo(entry.path)


if __name__ == '__main__':
    main()

