# code/scripts/manage_repos.py
import argparse
import os
import sys
from aie.io import csv
from aie.utils import cloning, parallel
from aie.git.repository import GitRepository


def process_repo(task: dict):
    """
    Worker function to either clone or update a single repository.
    This function is designed to be run in parallel.
    """
    url = task.get("url")
    dest_path = task.get("dest_path")
    token = task.get("token")
    shallow = task.get("shallow", False)
    partial = task.get("partial", False)
    action = task.get("action")

    status = "Unknown"
    message = ""

    try:
        if action == "update":
            print(f"Repository exists. Updating {url}...")
            cloning.update_repo(dest_path, repo_url=url, token=token)
            status = "Updated"
        elif action == "clone":
            print(f"Cloning {url}...")
            cloning.clone_repo(
                url,
                dest_path,
                token=token,
                shallow=shallow,
                partial=partial
            )
            status = "Cloned"
    except Exception as e:
        status = "Failed"
        message = str(e)
        print(f"Failed to process {url}: {e}", file=sys.stderr)

    return {"url": url, "status": status, "message": message}


def get_tasks_from_csv(args):
    """Reads a CSV file and generates a list of clone/update tasks."""
    repo_urls = []
    try:
        repo_urls = csv.read_csv_column_named(args.csv_file, args.url_column)
    except FileNotFoundError:
        print(
            f"Error: The file '{args.csv_file}' was not found.", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        # If the specified column is not found, try the alternative
        if args.url_column == "github_url":
            fallback_column = "url"
        elif args.url_column == "url":
            fallback_column = "github_url"
        else:
            # If a custom column name was provided and failed, don't try fallback
            print(f"Error reading CSV: {e}", file=sys.stderr)
            sys.exit(1)

        print(f"Column '{args.url_column}' not found. Trying '{fallback_column}'...", file=sys.stderr)
        try:
            repo_urls = csv.read_csv_column_named(args.csv_file, fallback_column)
            # Update args.url_column so subsequent messages are accurate if needed
            args.url_column = fallback_column
        except ValueError as e_fallback:
            print(f"Error reading CSV with '{fallback_column}': {e_fallback}", file=sys.stderr)
            sys.exit(1)

    tasks = []
    os.makedirs(args.dest_dir, exist_ok=True)
    for url in repo_urls:
        if not url or not url.startswith("http"):
            print(f"Skipping invalid URL: {url}")
            continue
        repo_name = url.rstrip("/").split("/")[-1].replace(".git", "")
        dest_path = os.path.join(args.dest_dir, repo_name)
        tasks.append({
            "url": url,
            "dest_path": dest_path,
            "token": args.token,
            "shallow": args.shallow,
            "partial": args.partial,
            "action": "update" if os.path.exists(dest_path) else "clone"
        })
    return tasks


def get_tasks_from_dir(args):
    """Scans a directory and generates a list of update tasks."""
    tasks = []
    if not os.path.isdir(args.update_dir):
        print(
            f"Error: Directory '{args.update_dir}' not found.", file=sys.stderr)
        sys.exit(1)

    for entry in os.scandir(args.update_dir):
        if entry.is_dir():
            repo_path = entry.path
            try:
                repo = GitRepository(repo_path)
                url = repo.get_github_url()
                if not url:
                    print(
                        f"Skipping {repo_path}: could not determine remote URL.")
                    continue
                tasks.append({
                    "url": url,
                    "dest_path": repo_path,
                    "token": args.token,
                    "action": "update"
                })
            except ValueError:
                # Not a git repository, just ignore it
                continue
    return tasks


def main():
    parser = argparse.ArgumentParser(
        description="Clone or update GitHub repositories in parallel.",
        formatter_class=argparse.RawTextHelpFormatter
    )

    # --- Input Mode Group ---
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument(
        "-f", "--csv_file",
        help="Path to a CSV file with repository URLs to clone or update."
    )
    input_group.add_argument(
        "-u", "--update_dir",
        help="Path to a directory containing git repositories to update."
    )

    # --- CSV Specific Arguments ---
    parser.add_argument(
        "-d", "--dest_dir", help="Directory to clone new repositories into (used with --csv_file).")
    parser.add_argument("-c", "--url_column", default="github_url",
                        help="Name of the column with repo URLs (used with --csv_file).")

    # --- Cloning Specific Arguments ---
    clone_group = parser.add_argument_group(
        'Cloning Options (used with --csv_file)')
    clone_group.add_argument(
        "-s", "--shallow", action="store_true", help="Perform a shallow clone (--depth 1).")
    clone_group.add_argument("-p", "--partial", action="store_true",
                             help="Perform a partial clone (--filter=blob:none).")

    # --- General Arguments ---
    parser.add_argument("-t", "--token", default=os.getenv("GITHUB_TOKEN"),
                        help="GitHub PAT (or GITHUB_TOKEN env var).")
    parser.add_argument("-w", "--max_workers", type=int, default=10,
                        help="Number of parallel threads (default: 10).")
    parser.add_argument("-r", "--results_csv", default="manage_repos_results.csv",
                        help="Path to write the results CSV file.")

    args = parser.parse_args()

    # --- Argument Validation ---
    if args.csv_file and not args.dest_dir:
        parser.error("--dest_dir is required when using --csv_file.")

    if not args.token:
        print("Warning: No GitHub token provided. Operations may fail for private repos or due to rate limiting.", file=sys.stderr)

    # --- Task Generation ---
    if args.csv_file:
        tasks = get_tasks_from_csv(args)
    elif args.update_dir:
        tasks = get_tasks_from_dir(args)
    else:
        tasks = []

    if not tasks:
        print("No repositories found to process.")
        return

    # --- Execution ---
    print(
        f"Found {len(tasks)} repositories to process with {args.max_workers} workers.")
    results = parallel.run_parallel(
        process_repo, tasks, max_workers=args.max_workers)

    if results:
        print(f"\nWriting results to {args.results_csv}...")
        csv.write_csv(args.results_csv, results, headers=[
                            "url", "status", "message"])
        print("Done.")


if __name__ == "__main__":
    main()
