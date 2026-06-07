"""
Clone repositories for non-adopter analysis directories.

This script reads analysis.log files from a directory of repositories,
extracts their GitHub URLs, and performs shallow clones for each one in parallel.
With --check-repos, it first verifies shallow clones for issues before re-cloning.
With --copy-files, it copies analysis files from source to output without cloning.
With --ai-stats, it counts AI commits from commit_stats_main.csv files (use --clones-only to filter).
With --prune MIN, it removes repos with fewer than MIN AI commits (use --dry-run to preview).
With --min-ai-commits N, it only clones repos with more than N AI commits.
With --sample N, it randomly samples N repos instead of processing all.
With --clones-only, only repos with both commit_stats_main.csv AND a git clone are counted.
"""

import argparse
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path
from repo_analyzer import RepoAnalyzer, StatSummary
from utils.parallel import run_parallel
from utils.import_export import read_dataclasses_from_csv, write_dataclasses_to_csv
from utils.data import LogCommit

# Files and directories to copy from source to output
FILES_TO_COPY = ["files.txt", "commit_list.csv", "commit_stats_main.csv", 
                 "commit_stats_files.csv", "ratios.csv", "adoption_dates.csv"]
DIRS_TO_COPY = ["pull_requests", "tools"]


def parse_human_size(size_str):
    """Parse human-readable size (e.g., '7.4M' or '7.4MB' or '1.2G') to bytes."""
    size_str = size_str.strip()
    if not size_str:
        return 0
    # Handle both single-letter ('M', 'G') and two-letter ('MB', 'GB') suffixes
    units = [('PB', 1024**5), ('P', 1024**5), ('TB', 1024**4), ('T', 1024**4),
             ('GB', 1024**3), ('G', 1024**3), ('MB', 1024**2), ('M', 1024**2),
             ('KB', 1024), ('K', 1024), ('B', 1), ('', 1)]
    for suffix, multiplier in sorted(units, key=lambda x: -len(x[0])):
        if size_str.endswith(suffix):
            try:
                return float(size_str[:-len(suffix)]) * multiplier
            except ValueError:
                return 0
    return 0


def get_dir_size(path):
    """Get directory size as human-readable string using du -sh."""
    clones_dir = os.path.join(path, "clones")
    if not os.path.exists(clones_dir):
        return "0B"
    try:
        result = subprocess.run(
            ['du', '-sh', clones_dir],
            capture_output=True, text=True, check=True
        )
        parts = result.stdout.strip().split()
        if parts:
            return parts[0]
        return "0B"
    except (subprocess.CalledProcessError, ValueError, IndexError):
        return "0B"


def format_size(size_bytes):
    """Convert bytes to human-readable format."""
    if size_bytes == 0:
        return "0 B"
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} PB"


def get_ai_commit_count(repo_dir: Path) -> int:
    """Count AI commits from commit_stats_main.csv in repo_dir."""
    csv_file = repo_dir / "commit_stats_main.csv"
    if not csv_file.exists():
        return 0
    try:
        stats = read_dataclasses_from_csv(csv_file, StatSummary)
        return sum(1 for s in stats if s.auth_type in ("AI", "AI-FOLLOWUP"))
    except Exception:
        return 0


def has_git_clone(repo_dir: Path) -> bool:
    """Check if repo has a git clone (shallow or full)."""
    # Check shallow clone location
    shallow_git = repo_dir / "clones" / "shallow" / ".git"
    if shallow_git.exists():
        return True
    # Check full clone
    full_git = repo_dir / ".git"
    return full_git.exists()

def needs_reclone(shallow_path: Path) -> bool:
    """Check if a shallow repo needs re-cloning."""
    if not (shallow_path / ".git").exists():
        return True
    try:
        subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD"],
            cwd=shallow_path,
            capture_output=True,
            text=True,
            check=True
        )
        return False  # Valid repo with HEAD
    except Exception:
        return True  # No HEAD or git error → re-clone



def clone_repo(task: dict) -> dict:
    """Worker function to clone a single repository and run analysis."""
    github_url = task["github_url"]
    output_dir = task["output_dir"]
    source_dir = task.get("source_dir")
    
    # Copy input files from source to output if different directories
    if source_dir and source_dir != output_dir:
        source_path = Path(source_dir)
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        for filename in FILES_TO_COPY:
            source_file = source_path / filename
            if source_file.exists():
                shutil.copy2(source_file, output_path / filename)
        for dirname in DIRS_TO_COPY:
            source_dir_path = source_path / dirname
            if source_dir_path.exists():
                dst_dir = output_path / dirname
                if dst_dir.exists():
                    shutil.rmtree(dst_dir)
                shutil.copytree(source_dir_path, dst_dir)
    
    try:
        analyzer = RepoAnalyzer(
            exp_name="",
            github_url=github_url,
            base_dir=str(output_dir),
            analysis_period="2025-01-01",
            resume=True
        )
        analyzer.shallow_clone_repo()
        
        # Verify the clone was successful
        shallow_clone_path = Path(output_dir) / "clones" / "shallow"
        git_dir = shallow_clone_path / ".git"
        
        if not git_dir.exists():
            error_msg = f"Shallow clone directory is not a valid Git repository (missing .git at {git_dir})"
            return {"success": False, "url": github_url, "error": error_msg}
        
        if not shallow_clone_path.is_dir():
            error_msg = f"Shallow clone path does not exist: {shallow_clone_path}"
            return {"success": False, "url": github_url, "error": error_msg}
        
        # Run full analysis
        result = analyzer.do_analysis()
        
        # Verify analysis completed (check for analysis log or result)
        log_file = Path(output_dir) / "analysis.log"
        if not log_file.exists():
            error_msg = f"Analysis did not complete (no analysis.log)"
            return {"success": False, "url": github_url, "error": error_msg}
        
        # Check if error occurred
        if result[0].error:
            error_msg = f"Analysis error: {result[0].error}"
            return {"success": False, "url": github_url, "error": error_msg}
        
        # For non-adopters without commit_stats_main.csv, create one from commit_list.csv
        commit_stats_main = Path(output_dir) / "commit_stats_main.csv"
        if not commit_stats_main.exists():
            commit_list_path = Path(output_dir) / "commit_list.csv"
            if commit_list_path.exists():
                try:
                    commits = read_dataclasses_from_csv(commit_list_path, LogCommit)
                    # Convert LogCommit to StatSummary with auth_type="Human"
                    stats = [StatSummary.from_log_commit("Human", "", commit) for commit in commits]
                    write_dataclasses_to_csv(commit_stats_main, stats, StatSummary)
                except Exception as e:
                    error_msg = f"Failed to create commit_stats_main.csv: {str(e)}"
                    return {"success": False, "url": github_url, "error": error_msg}
        
        return {"success": True, "url": github_url}
    except Exception as e:
        error_msg = f"{type(e).__name__}: {str(e)}"
        return {"success": False, "url": github_url, "error": error_msg}


def result_callback(result: dict):
    """Callback to handle individual results."""
    if result["success"]:
        print(f"✅ Cloned {result['url']}")
    else:
        print(f"❌ Failed to clone {result['url']}: {result['error']}")


def copy_repo_files(task: dict) -> dict:
    """Worker function to copy analysis files from source to output without cloning."""
    source_dir = task["source_dir"]
    output_dir = task["output_dir"]
    
    source_path = Path(source_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # Copy files
    for filename in FILES_TO_COPY:
        src_file = source_path / filename
        if src_file.exists():
            shutil.copy2(src_file, output_path / filename)
    
    # Copy directories (remove existing to ensure clean copy)
    for dirname in DIRS_TO_COPY:
        src_dir = source_path / dirname
        if src_dir.exists():
            dst_dir = output_path / dirname
            if dst_dir.exists():
                shutil.rmtree(dst_dir)
            shutil.copytree(src_dir, dst_dir)
    
    return {"success": True, "url": task.get("url", str(source_path))}


def clone_missing_repos(root_dir: str, max_workers: int = 4, check_repos: bool = False, output_dir: str = None, min_ai_commits: int = None, sample_size: int = None):
    """Clone repositories for non-adopter analysis directories."""
    root_path = Path(root_dir)
    output_path = Path(output_dir) if output_dir else None

    if not root_path.exists():
        print(f"❌ Directory not found: {root_dir}")
        return

    log_files = list(root_path.glob("**/analysis.log"))
    if not log_files:
        print(f"⚠️  No analysis.log files found in {root_dir}")
        return

    print(f"📂 Found {len(log_files)} repositories to process")

    # Filter by AI commit count if min_ai_commits is set
    if min_ai_commits is not None:
        filtered_log_files = []
        skipped_count = 0
        for log_file in log_files:
            repo_dir = log_file.parent
            ai_count = get_ai_commit_count(repo_dir)
            if ai_count > min_ai_commits:
                filtered_log_files.append(log_file)
            else:
                skipped_count += 1
        log_files = filtered_log_files
        if skipped_count > 0:
            print(f"  Skipped {skipped_count} repos with ≤{min_ai_commits} AI commits")
        print()

    # Sample if sample_size is set
    if sample_size is not None and sample_size < len(log_files):
        random.shuffle(log_files)
        original_count = len(log_files)
        log_files = log_files[:sample_size]
        print(f"  Sampling {sample_size} repos from {original_count}")
        print()

    # Extract tasks from log files
    tasks = []
    for log_file in log_files:
        try:
            with open(log_file) as f:
                content = f.read()
        except Exception as e:
            print(f"❌ Failed to read {log_file}: {e}")
            continue

        match = re.search(r"Starting analysis for (https://(www\.)?github\.com/\S+)", content)
        if not match:
            print(f"⚠️  Could not extract URL from {log_file}")
            continue

        github_url = match.group(1)
        
        # Determine output directory
        if output_path:
            # Mirror directory structure under output_dir, including two parent levels
            base_path = root_path.parent.parent
            rel_path = log_file.parent.relative_to(base_path)
            mirrored_output = output_path / rel_path
        else:
            mirrored_output = log_file.parent
        
        shallow_clone_path = Path(mirrored_output) / "clones" / "shallow"

        if check_repos:
            if not needs_reclone(shallow_clone_path):
                print(f"✅ {github_url} - OK, skipping")
                continue
            print(f"⚠️  {github_url} - needs re-clone")

        tasks.append({"github_url": github_url, "output_dir": str(mirrored_output), "url": github_url, "source_dir": str(log_file.parent)})
    
    if not tasks:
        print("⚠️  No repositories need cloning")
        return
    
    # Run cloning in parallel
    results = run_parallel(
        clone_repo,
        tasks,
        max_workers=max_workers,
        executor_type='thread',
        description="Cloning repositories",
        result_callback=result_callback
    )
    
    # Summary
    success_count = sum(1 for r in results if r.get("success"))
    failed_count = len(results) - success_count
    print(f"\n📊 Summary: {success_count} succeeded, {failed_count} failed")


def copy_missing_files(root_dir: str, max_workers: int = 4, output_dir: str = None):
    """Copy analysis files from source to output without cloning."""
    root_path = Path(root_dir)
    output_path = Path(output_dir) if output_dir else None

    if not root_path.exists():
        print(f"❌ Directory not found: {root_dir}")
        return

    log_files = list(root_path.glob("**/analysis.log"))
    if not log_files:
        print(f"⚠️  No analysis.log files found in {root_dir}")
        return

    print(f"📂 Found {len(log_files)} repositories to copy files for\n")

    tasks = []
    for log_file in log_files:
        try:
            with open(log_file) as f:
                content = f.read()
        except Exception as e:
            print(f"❌ Failed to read {log_file}: {e}")
            continue

        match = re.search(r"Starting analysis for (https://(www\.)?github\.com/\S+)", content)
        if not match:
            print(f"⚠️  Could not extract URL from {log_file}")
            continue

        github_url = match.group(1)
        
        # Determine output directory
        if output_path:
            base_path = root_path.parent.parent
            rel_path = log_file.parent.relative_to(base_path)
            mirrored_output = output_path / rel_path
        else:
            mirrored_output = log_file.parent

        tasks.append({"source_dir": str(log_file.parent), "output_dir": str(mirrored_output), 
                      "url": github_url})
    
    if not tasks:
        print("⚠️  No repositories need file copying")
        return

    results = run_parallel(
        copy_repo_files,
        tasks,
        max_workers=max_workers,
        executor_type='thread',
        description="Copying files",
        result_callback=result_callback
    )
    
    success_count = sum(1 for r in results if r.get("success"))
    failed_count = len(results) - success_count
    print(f"\n📊 Summary: {success_count} succeeded, {failed_count} failed")


def prune_repos(root_dir: str, min_ai_commits: int, dry_run: bool = True):
    """Remove repos with fewer than min_ai_commits AI commits."""
    root_path = Path(root_dir)
    
    if not root_path.exists():
        print(f"❌ Directory not found: {root_dir}")
        return
    
    # Find all commit_stats_main.csv files
    csv_files = list(root_path.glob("**/commit_stats_main.csv"))
    
    if not csv_files:
        print(f"No commit_stats_main.csv files found in {root_dir}")
        return
    
    print(f"Found {len(csv_files)} repositories to check\n")
    
    # Collect all repo data: (repo_dir, ai_count, size_str, size_bytes)
    repo_data = []
    for csv_file in csv_files:
        repo_dir = csv_file.parent
        try:
            stats = read_dataclasses_from_csv(csv_file, StatSummary)
            ai_count = sum(1 for s in stats if s.auth_type in ("AI", "AI-FOLLOWUP"))
            size_str = get_dir_size(repo_dir)
            size_bytes = parse_human_size(size_str)
            repo_data.append((repo_dir, ai_count, size_str, size_bytes))
        except Exception as e:
            print(f"⚠️  Failed to read {csv_file}: {e}")
    
    if dry_run:
        # Show simulation for each threshold from 1 to min_ai_commits
        print(f"\nSimulations for thresholds 1-{min_ai_commits}:")
        print("-" * 80)
        print(f"{'Threshold':>10} | {'Repos Kept':>11} | {'Repos Removed':>13} | {'Space Saved':>12} | {'Marginal':>12}")
        print("-" * 80)
        
        cumulative_saved = 0
        for threshold in range(1, min_ai_commits + 1):
            kept = sum(1 for _, ai, _, _ in repo_data if ai >= threshold)
            removed = len(repo_data) - kept
            
            # Space saved at this threshold (repos with ai_count < threshold)
            saved_at_threshold = sum(size for _, ai, _, size in repo_data if ai < threshold)
            cumulative_saved = saved_at_threshold  # cumulative up to this threshold
            
            # Marginal: repos with exactly (threshold-1) AI commits
            marginal = sum(size for _, ai, _, size in repo_data if ai == threshold - 1)
            
            print(f"{threshold:>10} | {kept:>11} | {removed:>13} | {format_size(cumulative_saved):>12} | {format_size(marginal):>12}")
        print("-" * 80)
        
        # Show detailed list for the requested threshold
        print(f"\nDetailed list for threshold={min_ai_commits}:")
        to_delete = [(r, a, s) for r, a, s, _ in repo_data if a < min_ai_commits]
        for repo_dir, ai_count, size_str in sorted(to_delete, key=lambda x: x[1]):
            print(f"  {repo_dir} ({ai_count} AI commits) - {size_str}")
        
        total_savings_bytes = sum(size for _, ai, _, size in repo_data if ai < min_ai_commits)
        print(f"\nTotal space to be saved: {format_size(total_savings_bytes)}")
    else:
        # Actual deletion
        to_delete = [(r, a) for r, a, _, _ in repo_data if a < min_ai_commits]
        kept = len(repo_data) - len(to_delete)
        
        print(f"Would keep {kept} repos")
        print(f"Would remove {len(to_delete)} repos with < {min_ai_commits} AI commits:")
        
        print("\nDeleting...")
        for repo_dir, ai_count in to_delete:
            try:
                shutil.rmtree(repo_dir)
                print(f"  ✅ Deleted {repo_dir}")
            except Exception as e:
                print(f"  ❌ Failed to delete {repo_dir}: {e}")
        
        print(f"\nDone. Kept {kept}, removed {len(to_delete)} repos.")
    
    if not dry_run:
        print("\nDeleting...")
        for repo_dir, ai_count in to_delete:
            try:
                shutil.rmtree(repo_dir)
                print(f"  ✅ Deleted {repo_dir}")
            except Exception as e:
                print(f"  ❌ Failed to delete {repo_dir}: {e}")
    else:
        print("\n(Dry run - no files were deleted. Remove --dry-run to actually delete.)")
    
    print(f"\nDone. Kept {kept}, removed {len(to_delete)} repos.")


def count_ai_commits_stats(root_dir: str, list_zero_ai: bool = False, clones_only: bool = False):
    """Count AI commits from commit_stats_main.csv files and output distribution statistics."""
    root_path = Path(root_dir)
    
    if not root_path.exists():
        print(f"Directory not found: {root_dir}")
        return
    
    # Define bins as (min, max, label) tuples
    bins = [
        (0, 0, "0"),
        (1, 1, "1"),
        (2, 2, "2"),
        (3, 3, "3"),
        (4, 4, "4"),
        (5, 5, "5"),
        (6, 10, "6-10"),
        (11, 25, "11-25"),
        (26, 50, "26-50"),
        (51, 100, "51-100"),
        (101, 500, "101-500"),
        (501, 1000, "501-1000"),
        (1001, float('inf'), "1000+")
    ]
    
    bin_repo_counts = {label: 0 for _, _, label in bins}
    bin_commit_counts = {label: 0 for _, _, label in bins}
    zero_ai_repos = []
    total_repos = 0
    total_ai_commits = 0
    
    # Find all commit_stats_main.csv files
    csv_files = list(root_path.glob("**/commit_stats_main.csv"))
    
    if not csv_files:
        print(f"No commit_stats_main.csv files found in {root_dir}")
        return
    
    # Filter to repos with git clones if clones_only is set
    if clones_only:
        original_count = len(csv_files)
        csv_files = [f for f in csv_files if has_git_clone(f.parent)]
        filtered_count = original_count - len(csv_files)
        if filtered_count > 0:
            print(f"Filtered out {filtered_count} repos without git clones")
    
    print(f"Found {len(csv_files)} repositories with commit_stats_main.csv")
    
    for csv_file in csv_files:
        try:
            stats = read_dataclasses_from_csv(csv_file, StatSummary)
            ai_count = sum(1 for s in stats if s.auth_type in ("AI", "AI-FOLLOWUP"))
            total_repos += 1
            total_ai_commits += ai_count
            
            if ai_count == 0:
                zero_ai_repos.append(str(csv_file))
            
            # Determine which bin this repo falls into
            for min_val, max_val, label in bins:
                if min_val <= ai_count <= max_val:
                    bin_repo_counts[label] += 1
                    bin_commit_counts[label] += ai_count
                    break
        except Exception as e:
            print(f"Warning: Failed to read {csv_file}: {e}")
    
    print(f"\nAI Commit Count Distribution ({total_repos} repos, {total_ai_commits} AI commits):")
    print("-" * 70)
    print(f"{'Bin':>10} | {'Repos':>8} | {'Repo %':>7} | {'AI Commits':>12} | {'Commit %':>9}")
    print("-" * 70)
    for _, _, label in bins:
        repo_count = bin_repo_counts[label]
        commit_count = bin_commit_counts[label]
        repo_pct = (repo_count / total_repos * 100) if total_repos > 0 else 0
        commit_pct = (commit_count / total_ai_commits * 100) if total_ai_commits > 0 else 0
        print(f"{label:>10} | {repo_count:>8} | {repo_pct:>6.1f}% | {commit_count:>12} | {commit_pct:>8.1f}%")
    print("-" * 70)
    
    if list_zero_ai and zero_ai_repos:
        print(f"\nRepos with 0 AI commits ({len(zero_ai_repos)}):")
        for repo in zero_ai_repos:
            print(f"  {repo}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clone missing repositories")
    parser.add_argument("root_directory", help="Root directory containing analysis subdirectories")
    parser.add_argument("max_workers", nargs='?', type=int, default=4,
                        help="Number of parallel workers (default: 4)")
    parser.add_argument("--check-repos", action="store_true",
                        help="Check shallow repos first; only re-clone if .git missing or no valid HEAD")
    parser.add_argument("--output-dir", type=str, default=None,
                        help="Mirror directory structure and clone repos into this parallel tree")
    parser.add_argument("--ai-stats", action="store_true",
                        help="Count AI commits from commit_stats_main.csv and output distribution statistics")
    parser.add_argument("--copy-files", action="store_true",
                        help="Copy analysis files only (no cloning or re-analysis)")
    parser.add_argument("--list-zero-ai", action="store_true",
                        help="List repos with 0 AI commits (use with --ai-stats)")
    parser.add_argument("--prune", type=int, metavar="MIN_AI_COMMITS", default=None,
                        help="Remove repos with fewer than MIN_AI_COMMITS AI commits")
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview deletions without actually deleting (use with --prune)")
    parser.add_argument("--min-ai-commits", type=int, metavar="N", default=None,
                        help="Only clone repos with more than N AI commits")
    parser.add_argument("--sample", type=int, metavar="N", default=None,
                        help="Randomly sample N repos instead of processing all")
    parser.add_argument("--clones-only", action="store_true",
                        help="Only count repos that have commit_stats_main.csv AND a git clone (use with --ai-stats)")
    args = parser.parse_args()

    if args.ai_stats:
        count_ai_commits_stats(args.root_directory, list_zero_ai=args.list_zero_ai, clones_only=args.clones_only)
    elif args.copy_files:
        copy_missing_files(args.root_directory, max_workers=args.max_workers, output_dir=args.output_dir)
    elif args.prune is not None:
        prune_repos(args.root_directory, min_ai_commits=args.prune, dry_run=args.dry_run)
    else:
        clone_missing_repos(args.root_directory, max_workers=args.max_workers, check_repos=args.check_repos, output_dir=args.output_dir, min_ai_commits=args.min_ai_commits, sample_size=args.sample)
