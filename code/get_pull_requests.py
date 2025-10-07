import csv
from utils.data import Author, PRCommit, PullRequest
from utils.github import GITHUB_API, parse_github_url

# GraphQL query with pagination
OLDQUERY = """
query($queryString: String!, $pageSize: Int!, $cursor: String) {
  search(query: $queryString, type: ISSUE, first: $pageSize, after: $cursor) {
    issueCount
    pageInfo {
      endCursor
      hasNextPage
    }
    nodes {
      ... on PullRequest {
        number
        title
        headRefName
        updatedAt
        mergedAt
        additions
        deletions
        changedFiles
        author {
            login
            ... on User {
                  name
            }
        }
        mergeCommit {
            oid
        }
        labels(first: 5) {
           nodes {
             name
             }
        }
        commits(first: 200) {
          nodes {
            commit {
              oid
              message
              committedDate
              author {
                name
                email
                user { login }
              }
            }
          }
        }
      }
    }
  }
  rateLimit {
    cost
    remaining
    resetAt
  }
}
"""

QUERY = """
query($owner: String!, $name: String!, $pageSize: Int!, $cursor: String) {
repository(owner: $owner, name: $name) {
    pullRequests(first: $pageSize, after: $cursor, orderBy: {field: UPDATED_AT, direction: DESC}) {
    totalCount
    pageInfo {
      endCursor
      hasNextPage
    }
    nodes {
      ... on PullRequest {
        number
        title
        headRefName
        updatedAt
        mergedAt
        additions
        deletions
        changedFiles
        author {
            login
            ... on User {
                  name
            }
        }
        mergeCommit {
            oid
        }
        labels(first: 5) {
           nodes {
             name
             }
        }
        commits(first: 200) {
          nodes {
            commit {
              oid
              message
              committedDate
              author {
                name
                email
                user { login }
              }
            }
          }
        }
      }
    }
  }
  }
  rateLimit {
    cost
    remaining
    resetAt
  }
}
"""

def old_fetch_prs(owner: str, repo: str, since_date: str, page_size: int =50, max_results: int =3000):
    query_string = f"repo:{owner}/{repo} is:pr updated:>={since_date}"
    cursor = None
    count = 0

    while True:
        variables = {"queryString": query_string, "pageSize": page_size, "cursor": cursor}
        data = GITHUB_API.run_graphQL_query(QUERY, variables)

        # Print rate limit info
        rl = data["rateLimit"]
        print(f"[rateLimit] cost={rl['cost']}, remaining={rl['remaining']}, resetAt={rl['resetAt']}")

        search = data["search"]
        for pr in search["nodes"]:
            if max_results and count >= max_results:
                return
            yield pr
            count += 1

        if not search["pageInfo"]["hasNextPage"]:
            break
        cursor = search["pageInfo"]["endCursor"]

def fetch_prs(owner: str, repo: str, since_date: str, page_size: int =50, max_results: int =5000):
    cursor = None
    count = 0

    while True:
        variables = {"owner": owner, "name": repo, "pageSize": page_size, "cursor": cursor}
        data = GITHUB_API.run_graphQL_query(QUERY, variables)
        pr_connection = data["repository"]["pullRequests"]

        # Print rate limit info
        #rl = data["rateLimit"]
        #print(f"[rateLimit] cost={rl['cost']}, remaining={rl['remaining']}, resetAt={rl['resetAt']}")

        for pr in pr_connection["nodes"]:
            if pr['updatedAt'] < since_date:
                return
            if max_results and count >= max_results:
                return
            yield pr
            count += 1

        if not pr_connection["pageInfo"]["hasNextPage"]:
            break
        cursor = pr_connection["pageInfo"]["endCursor"]

def build_commit(data: dict[str,str], pr_number: int) -> PRCommit:
    commit = data["commit"]
    author = commit.get("author", {})

    # The 'user' object can sometimes be null in the API response even if 'author' exists.
    # We need to handle this case safely to prevent an AttributeError.
    user = author.get("user") if author else None
    login = user.get("login") if user else "no GH user"

    name =  author.get("name") if author else ""
    email =  author.get("email") if author else ""
    date = commit.get("committedDate", "")
    message = commit.get("message", "")
    sha = commit.get("oid","")
    auth = Author(login=login, name=name, email=email)
    return PRCommit(sha=sha, author=auth, co_authors=[], date=date, message=message, pr_number=pr_number)



def get_pull_requests(url: str, since_date: str) -> list[PullRequest]:
    owner, repo = parse_github_url(url)
    prs = []
    for pr in fetch_prs(owner, repo, since_date):
        pr_number = int(pr["number"])
        pr_url = f"https://github.com/{owner}/{repo}/pull/{pr_number}"
        pr_title = pr["title"]
        pr_branch_name = pr["headRefName"]
        pr_updated = pr["updatedAt"]
        pr_merged_at = pr["mergedAt"]
        merge_commit = pr.get("mergeCommit")
        pr_merge_commit_sha = merge_commit["oid"] if merge_commit else ""  # safe handling
        pr_add = pr.get("additions", 0)
        pr_del = pr.get("deletions", 0)
        author = pr.get("author")
        pr_author_login = author.get("login") if author else ""
        pr_author_name = author.get("name") if author else ""
        pr_files = pr.get("changedFiles", 0)
        pr_commits = [build_commit(data, pr_number) for data in pr["commits"]["nodes"]]
        pr_labels = [n["name"] for n in pr["labels"]["nodes"]]
        pr_author = Author(login=pr_author_login, name=pr_author_name, email="")

        pr = PullRequest(url=pr_url, number=pr_number, owner=owner, repo=repo, branch_name=pr_branch_name, title=pr_title, updated_at=pr_updated, \
            merged_at=pr_merged_at, merge_commit_sha=pr_merge_commit_sha, additions=pr_add, deletions=pr_del, changed_files=pr_files, \
            labels=pr_labels, commits=pr_commits, pr_author=pr_author)
        prs.append(pr)
    return prs


if __name__ == "__main__":
    owner = "liam-hq"
    #owner = "MontrealAI"
    repo = "liam"
    #repo = "AGI-Alpha-Agent-v0"
    since_date = "2025-09-01T00:00:00Z"
    github_url = f"https://github.com/{owner}/{repo}"
    csv_file = "github_prs.csv"
    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        fieldnames = [
            "pr_number",
            "pr_author_login",
            "pr_url",
            "pr_title",
            "pr_updated_at",
            "pr_merged_at",
            "pr_merge_commit_sha",
            "pr_commits",
            "pr_label_1"
        ]

        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for pr in get_pull_requests(github_url, since_date):

            writer.writerow({
                "pr_number": pr.number,
                "pr_author_login": pr.pr_author.login,
                "pr_url": pr.url,
                "pr_title": pr.title,
                "pr_updated_at": pr.updated_at,
                "pr_merged_at": pr.merged_at,
                "pr_merge_commit_sha": pr.merge_commit_sha,
                "pr_commits": len(pr.commits),
                "pr_label_1": pr.labels[0] if pr.labels else ""
            })

    print(f"Data written to {csv_file}")
