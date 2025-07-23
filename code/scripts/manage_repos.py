# code/scripts/manage_repos.py
import argparse
import os
from code.aie.io import csv
from code.aie.utils import cloning

def main():
    parser = argparse.ArgumentParser(description="Clone or update GitHub repositories from a CSV file.")
    parser.add_argument("csv_file", help="Path to the CSV file containing repository URLs.")
    parser.add_argument("dest_dir", help="Directory to clone repositories into.")
    parser.add_argument("--url_column", default="github_url", help="Name of the column with repo URLs.")
    parser.add_argument("--token", default=os.getenv("GITHUB_TOKEN"), help="GitHub personal access token.")
    parser.add_argument("--update", action="store_true", help="Update existing repos instead of cloning.")
    
    clone_group = parser.add_mutually_exclusive_group()
    clone_group.add_argument("--shallow", action="store_true", help="Perform a shallow clone.")
    clone_group.add_argument("--partial", action="store_true", help="Perform a partial clone (metadata only).")
    
    args = parser.parse_args()

    os.makedirs(args.dest_dir, exist_ok=True)
    
    repo_urls = csv.read_csv_column_named(args.csv_file, args.url_column)

    for url in repo_urls:
        repo_name = url.rstrip("/").split("/")[-1]
        dest_path = os.path.join(args.dest_dir, repo_name)
        
        if args.update:
            cloning.update_repo(dest_path, token=args.token)
        else:
            cloning.clone_repo(
                url,
                dest_path,
                token=args.token,
                shallow=args.shallow,
                partial=args.partial
            )

if __name__ == "__main__":
    main()
