#!/usr/bin/env python3
"""
Commit Classifier

This script classifies commits in a Git repository based on author patterns.
It identifies commits as 'ai', 'bot', or 'human' and saves the classification
to a CSV file, which can then be used by the productivity.py script.
"""
import os
import re
import argparse
from typing import List, Dict, Tuple, Optional

# REFACTORED: Use project's standard modules
from aie.git.repository import GitRepository
from aie.analysis.filters import CommitFilter
from aie.io import csv as csv_utils
from aie.utils.parallel import run_parallel

# --- Global variables for worker processes ---
# These are initialized in the main process and inherited by workers
compiled_ai_patterns: Optional[re.Pattern] = None
ai_group_mapping: Dict[str, Tuple[str, str]] = {}
compiled_bot_patterns: Optional[re.Pattern] = None
bot_group_mapping: Dict[str, Tuple[str, str]] = {}


def extract_coauthors(commit_message: str) -> List[Tuple[str, str]]:
    """Extract co-authors from commit message using the 'Co-authored-by' trailer."""
    coauthors = []
    coauthor_pattern = r'Co-authored-by:\s*([^<]+)<([^>]+)>'
    matches = re.finditer(coauthor_pattern, commit_message, re.IGNORECASE)
    for match in matches:
        coauthors.append((match.group(1).strip(), match.group(2).strip()))
    return coauthors


def compile_patterns_with_names(patterns: List[Tuple[str, str, str]]) -> Tuple[re.Pattern, Dict[str, Tuple[str, str]]]:
    """
    Compile patterns with named groups to identify which one matched.
    This is crucial for performance, as regexes are compiled only once.
    """
    if not patterns:
        # A regex that never matches, in case there are no patterns to match
        return re.compile(r'(?!.*)'), {}

    group_mapping = {}
    escaped_patterns = []
    for i, (pattern, category, subtype) in enumerate(patterns):
        group_name = f"pattern_{i}"
        # Each pattern is wrapped in a named group `(?P<name>...)`
        escaped_patterns.append(f"(?P<{group_name}>{re.escape(pattern)})")
        group_mapping[group_name] = (category, subtype)

    # Combine all patterns into a single regex for efficiency
    combined = "|".join(escaped_patterns)
    return re.compile(combined, re.IGNORECASE), group_mapping


def find_matching_pattern(text: str, compiled_pattern: re.Pattern, group_mapping: Dict[str, Tuple[str, str]]) -> Optional[Tuple[str, str]]:
    """Return the (category, subtype) of the first pattern that matched."""
    match = compiled_pattern.search(text)
    if not match:
        return None

    # Find which named group caused the match
    for group_name, (category, subtype) in group_mapping.items():
        if match.group(group_name):
            return (category, subtype)
    return None


def commit_matches_patterns(commit: Dict, compiled_pattern: re.Pattern, group_mapping: Dict[str, Tuple[str, str]]) -> Optional[Tuple[str, str]]:
    """Check if a commit's author or co-authors match any pattern."""
    # Create a list of all authors (main and co-authors)
    all_authors = extract_coauthors(commit['message'])
    all_authors.append((commit['author'], commit['email']))

    for name, email in all_authors:
        # Check name first
        result = find_matching_pattern(name, compiled_pattern, group_mapping)
        if result:
            return result
        # Then check email
        result = find_matching_pattern(email, compiled_pattern, group_mapping)
        if result:
            return result
    return None


# REFACTORED: Worker function for parallel processing
def classify_commit_worker(commit: Dict) -> Tuple[str, str, str]:
    """
    Worker function to classify a single commit.
    This function is executed by each parallel worker.
    """
    # Check AI patterns first
    ai_match = commit_matches_patterns(
        commit, compiled_ai_patterns, ai_group_mapping)
    if ai_match:
        return (commit["hash"], ai_match[0], ai_match[1])

    # Then check bot patterns
    bot_match = commit_matches_patterns(
        commit, compiled_bot_patterns, bot_group_mapping)
    if bot_match:
        return (commit["hash"], bot_match[0], bot_match[1])

    # Default if no patterns match
    return (commit["hash"], "human", "")


# REFACTORED: Streamlined analysis function
def analyze_repository(repo_path: str, main_branch_only: bool, max_workers: int) -> List[Dict]:
    """
    Analyze a repository to classify all of its commits in parallel.
    """
    repo = GitRepository(repo_path)
    commit_filter = CommitFilter()

    print(f"\n🔍 Getting commits for repo: {os.path.basename(repo_path)}")
    if main_branch_only:
        print("Analyzing main branch only.")

    # Get all commits, respecting the branch scope and filtering merges
    all_commits = repo.get_commit_info(
        all_branches=not main_branch_only, include_merges=False)

    # Further filter commits based on message patterns (e.g., "Merge branch...")
    filtered_commits = [
        c for c in all_commits if commit_filter.should_include_commit(c)]

    print(f"🚀 Processing {len(filtered_commits)} commits in parallel...")

    # Run the classification in parallel
    results = run_parallel(
        classify_commit_worker,
        filtered_commits,
        max_workers=max_workers,
        description="Classifying Commits"
    )

    # Convert list of tuples to list of dicts for CSV writing
    return [
        {'commit': commit_hash, 'type': commit_type, 'details': subtype}
        for commit_hash, commit_type, subtype in results if commit_hash
    ]


# REFACTORED: Uses aie.io.csv
def read_patterns_from_csv(file_path: str) -> List[Tuple[str, str, str]]:
    """Reads patterns from a 3-column CSV into a list of tuples."""
    try:
        rows = csv_utils.read_csv(file_path, expect_headers=False)
        patterns = []
        for row in rows:
            if len(row) == 3:
                patterns.append(
                    (row[0].strip(), row[1].strip(), row[2].strip()))
        return patterns
    except FileNotFoundError:
        print(f"Warning: Pattern file not found at {file_path}. Skipping.")
        return []
    except Exception as e:
        print(f"Error reading pattern file {file_path}: {e}")
        return []


def main():
    parser = argparse.ArgumentParser(
        description="Classify commits in a Git repository based on author patterns.")
    parser.add_argument("repo_path", type=str,
                        help="Path to the local Git repository to analyze.")
    parser.add_argument("--ai-patterns", type=str, required=True,
                        help="CSV file with AI patterns (pattern, category, subtype).")
    parser.add_argument("--bot-patterns", type=str, required=True,
                        help="CSV file with Bot patterns (pattern, category, subtype).")
    parser.add_argument("--output-csv", type=str, required=True,
                        help="Path to save the output CSV file.")
    # REFACTORED: Added for consistency with productivity.py
    parser.add_argument('--main-branch-only', action='store_true',
                        help='If set, only analyze the main branch (e.g., main/master).')
    parser.add_argument('--max-workers', type=int, default=4,
                        help='Maximum number of parallel workers for commit processing.')

    args = parser.parse_args()

    if not os.path.isdir(args.repo_path):
        raise FileNotFoundError(f"Repository path not found: {args.repo_path}")

    # --- Compile patterns and set as global for worker processes ---
    global compiled_ai_patterns, ai_group_mapping, compiled_bot_patterns, bot_group_mapping

    ai_patterns = read_patterns_from_csv(args.ai_patterns)
    bot_patterns = read_patterns_from_csv(args.bot_patterns)
    print(
        f"Read {len(ai_patterns)} AI patterns and {len(bot_patterns)} Bot patterns.")

    compiled_ai_patterns, ai_group_mapping = compile_patterns_with_names(
        ai_patterns)
    compiled_bot_patterns, bot_group_mapping = compile_patterns_with_names(
        bot_patterns)

    # --- Run Analysis ---
    classification_results = analyze_repository(
        args.repo_path,
        args.main_branch_only,
        args.max_workers
    )

    # --- Write Output ---
    if classification_results:
        headers = ["commit", "type", "details"]
        csv_utils.write_csv(
            args.output_csv, classification_results, headers=headers)
        print(
            f"\n✅ Classification complete. Output written to: {args.output_csv}")
    else:
        print("\n⚠️ No commits were classified.")


if __name__ == "__main__":
    main()