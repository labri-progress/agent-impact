import csv
import re
from code.aie.api.github import GitHubAPI
from code.aie.io import csv as csv_utils

def extract_coauthors(commit_message):
    """
    Extract co-author information from commit message.
    """
    coauthor_pattern = r'Co-authored-by:\s*([^<]+?)(?:\s*<[^>]+>)?(?:\n|$)'
    matches = re.findall(coauthor_pattern, commit_message, re.IGNORECASE | re.MULTILINE)
    return [match.strip() for match in matches if match.strip()]

def extract_commit_info(commit, coauthor_name):
    """
    Extract relevant information from a commit object.
    """
    try:
        commit_hash = commit['sha']
        commit_url = commit['html_url']
        repo_info = commit['repository']
        project_name = repo_info['full_name']
        project_url = repo_info['html_url']
        author = commit['commit']['author']['name']
        commit_message = commit['commit']['message']
        co_authors = extract_coauthors(commit_message)
        
        target_coauthors = [ca for ca in co_authors if coauthor_name.lower() in ca.lower()]
        target_author = coauthor_name.lower() in author.lower()
        
        if target_author or target_coauthors:
            return {
                'commit_hash': commit_hash,
                'author': author,
                'co_authors': '; '.join(co_authors),
                'target_co_author': '; '.join(target_coauthors),
                'project_name': project_name,
                'project_url': project_url,
                'commit_url': commit_url,
                'commit_date': commit['commit']['author']['date']
            }
    except KeyError as e:
        print(f"Error extracting commit info: {e}")
    
    return None

def main(botname, date, max_results=1000):
    # Configuration
    GITHUB_TOKEN = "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"
    COAUTHOR_NAME = botname
    OUTPUT_FILE = f"{botname}_{date}_coauthored_commits.csv"
    
    print(f"Searching for commits co-authored by '{COAUTHOR_NAME}'...")
    
    api = GitHubAPI(token=GITHUB_TOKEN)
    query = f'co-author:"{COAUTHOR_NAME}"'
    raw_commits = api.search_commits(query, max_results=max_results)
    
    print(f"Found {len(raw_commits)} commits")
    
    if raw_commits:
        processed_commits = [extract_commit_info(c, COAUTHOR_NAME) for c in raw_commits]
        processed_commits = [c for c in processed_commits if c]

        if processed_commits:
            headers = [
                'commit_hash', 'author', 'target_co_author', 'co_authors',
                'project_name', 'project_url', 'commit_url', 'commit_date'
            ]
            csv_utils.write_csv(OUTPUT_FILE, processed_commits, headers=headers)
            print(f"Saved {len(processed_commits)} commits to {OUTPUT_FILE}")

            print("\nFirst 5 results:")
            for i, commit in enumerate(processed_commits[:5]):
                print(f"{i+1}. {commit['project_name']} - {commit['commit_hash'][:8]} by {commit['author']}")
                print(f"   Co-authors: {commit['target_co_author']}")
                print(f"   URL: {commit['commit_url']}")
                print()
        else:
            print("No relevant commits found after processing.")
    else:
        print("No commits found with the specified co-author.")

if __name__ == "__main__":
    names = ["google-labs-jules", "openhands", "devin-ai-integration", "copilot-swe-agent", "copilot", "claude", "aider", "gemini-code-assist", "codegen"]
    for n in names:
        main(n, "refactored", max_results=1000)