import git
import csv
import re
import os
import sys

# === CONFIGURATION ===
REPO_PATH = sys.argv[1]  # Path to the repo
BRANCH_NAME_PATTERN = r'.*/codex/.*'  # Regex to match branch names
OUTPUT_CSV = f'{REPO_PATH}_branch_all_commits.csv'

# === SCRIPT ===
def main():
    repo = git.Repo(REPO_PATH)

    # Optional: fetch latest remote data
    repo.remotes.origin.fetch()

    # Get all branches (local + remote)
    branches = []
    for ref in repo.references:
        if isinstance(ref, git.Head):
            branches.append(('local', ref.name))
        elif isinstance(ref, git.RemoteReference):
            branches.append(('remote', ref.name))

    seen_pairs = set()  # (branch_name, commit_hash)

    with open(OUTPUT_CSV, mode='w', newline='', encoding='utf-8') as file:
        writer = csv.writer(file)
        writer.writerow(['branch_type', 'branch_name', 'commit_hash', 'author', 'date', 'message'])

        for branch_type, full_branch_name in branches:
            print(full_branch_name)
            
            short_name = os.path.basename(full_branch_name)
            if not re.match(BRANCH_NAME_PATTERN, full_branch_name):
                continue

            try:
                print(f"Processing {branch_type} branch: {full_branch_name}")

                # Checkout remote branches in detached HEAD mode
                #if branch_type == 'remote':
                repo.git.checkout(full_branch_name)
                #else:
                #    repo.git.checkout(short_name)

                # Get all commits in the branch
                commits = list(repo.iter_commits(full_branch_name))

                for commit in commits:
                    #key = (short_name, commit.hexsha)
                    key = commit.hexsha
                    if key in seen_pairs:
                        continue
                    seen_pairs.add(key)

                    writer.writerow([
                        branch_type,
                        full_branch_name,
                        commit.hexsha,
                        commit.author.name,
                        commit.committed_datetime.isoformat(),
                        commit.message.strip()
                    ])

            except Exception as e:
                print(f"Error processing {full_branch_name}: {e}")

    print(f"\n✅ Done! Commit info written to {OUTPUT_CSV}")


if __name__ == '__main__':
    main()

