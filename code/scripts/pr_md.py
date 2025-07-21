import argparse
import requests
import os
import re

GITHUB_API_BASE = "https://api.github.com"

def get_pr_data(owner, repo, pr_number, token=None):
    headers = {'Authorization': f'token {token}'} if token else {}

    pr_resp = requests.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pr_number}", headers=headers)
    issue_comments_resp = requests.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/issues/{pr_number}/comments", headers=headers)
    reviews_resp = requests.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pr_number}/reviews", headers=headers)
    commits_resp = requests.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pr_number}/commits", headers=headers)

    pr_resp.raise_for_status()
    issue_comments_resp.raise_for_status()
    reviews_resp.raise_for_status()
    commits_resp.raise_for_status()

    pr = pr_resp.json()
    issue_comments = issue_comments_resp.json()
    reviews = reviews_resp.json()
    commits = commits_resp.json()

    # Get inline review comments
    all_review_comments = []
    for review in reviews:
        if review.get("id"):
            rc_resp = requests.get(
                f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pr_number}/reviews/{review['id']}/comments",
                headers=headers
            )
            rc_resp.raise_for_status()
            all_review_comments.extend(rc_resp.json())

    # Get full commit details to include stats
    full_commits = []
    for c in commits:
        sha = c['sha']
        commit_details_resp = requests.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/commits/{sha}", headers=headers)
        commit_details_resp.raise_for_status()
        full_commits.append(commit_details_resp.json())

    return pr, issue_comments, reviews, all_review_comments, full_commits

def extract_coauthors(commit_msg):
    coauthors = re.findall(r"Co-authored-by:\s*(.+)", commit_msg, flags=re.IGNORECASE)
    return coauthors

def markdownify(pr, issue_comments, reviews, review_comments, commits):
    lines = []
    lines += [
        f"# {pr['title']}",
        f"- **Author:** {pr['user']['login']}",
        f"- **State:** {pr['state']}",
        f"- **Created at:** {pr['created_at']}",
        f"{'- **Merged at:** ' + pr['merged_at'] if pr.get('merged_at') else ''}",
        f"- **URL:** {pr['html_url']}",
        f"- **Labels:** " + (", ".join(label['name'] for label in pr.get('labels', [])) or "None"),
        "\n---\n"
    ]

    lines.append("## 📝 Description")
    lines.append(pr.get('body') or "_No description provided._")
    lines.append("\n---\n")

    lines.append("## 🗨️ General Comments")
    if issue_comments:
        for c in issue_comments:
            lines += [
                f"**{c['user']['login']}** commented at {c['created_at']}:",
                f"> {c['body']}",
                ""
            ]
    else:
        lines.append("_No general comments._\n")

    lines.append("\n---\n## 🔍 Review Comments (Inline on Code)")
    if review_comments:
        for rc in review_comments:
            lines += [
                f"**{rc['user']['login']}** on `{rc['path']}` at line {rc.get('line', rc.get('original_line', 'N/A'))}, {rc['created_at']}:",
                f"> {rc['body']}",
                ""
            ]
    else:
        lines.append("_No inline review comments._\n")

    lines.append("\n---\n## 📄 Review Summaries")
    if reviews:
        for r in reviews:
            lines += [
                f"**{r['user']['login']}** submitted review **{r['state']}** at {r['submitted_at']}:",
                f"> {r.get('body') or '_No review comment._'}",
                ""
            ]
    else:
        lines.append("_No review submissions._\n")

    lines.append("\n---\n## 📦 Commits in This PR")
    if commits:
        for c in commits:
            title_line = c['commit']['message'].split('\n')[0]
            author = c['commit']['author']['name']
            coauthors = extract_coauthors(c['commit']['message'])
            commit_url = c['html_url']

            stats = c.get("stats", {})
            additions = stats.get("additions", 0)
            deletions = stats.get("deletions", 0)
            files_changed = len(c.get("files", []))

            lines.append(f"- [{title_line}]({commit_url})")
            lines.append(f"  - Author: {author}")
            if coauthors:
                lines.append(f"  - Co-authors: {', '.join(coauthors)}")
            lines.append(f"  - 📊 {files_changed} files changed, ➕ {additions} additions, ➖ {deletions} deletions\n")
    else:
        lines.append("_No commits found._")

    return "\n".join(lines)

def main():
    p = argparse.ArgumentParser(description="Export GitHub PR with full metadata, comments, reviews, and commits.")
    p.add_argument("repo", help="owner/repo (e.g. openai/gpt)")
    p.add_argument("pr_number", type=int, help="Pull request number")
    p.add_argument("--token", default=os.getenv("GITHUB_TOKEN"), help="GitHub token (or use GITHUB_TOKEN env var)")
    p.add_argument("--output", help="Optional output file (.md)")

    args = p.parse_args()

    owner, repo = args.repo.split("/")
    pr, issue_comments, reviews, review_comments, commits = get_pr_data(owner, repo, args.pr_number, args.token)
    md = markdownify(pr, issue_comments, reviews, review_comments, commits)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"✅ Export complete: {args.output}")
    else:
        print(md)

if __name__ == "__main__":
    main()
