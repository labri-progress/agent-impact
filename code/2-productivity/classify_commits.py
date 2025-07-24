import os
import re
from typing import List, Dict, Tuple, Optional
from aie.git.repository import GitRepository
from common import CommitFilter
import argparse
import csv


def extract_coauthors(commit_message: str) -> List[Tuple[str, str]]:
    """Extract co-authors from commit message."""
    coauthors = []
    # Look for "Co-authored-by: Name <email>" pattern
    coauthor_pattern = r'Co-authored-by:\s*([^<]+)<([^>]+)>'
    matches = re.finditer(coauthor_pattern, commit_message, re.IGNORECASE)

    for match in matches:
        name = match.group(1).strip()
        email = match.group(2).strip()
        coauthors.append((name, email))

    return coauthors


def compile_patterns_with_names(patterns: List[Tuple[str, str, str]]) -> Tuple[re.Pattern, Dict[str, Tuple[str, str]]]:
    """
    Compile patterns with named groups to identify which matched.
    Returns compiled regex and mapping from group names to (category, subtype).
    """
    if not patterns:
        # Return a regex that never matches anything
        return re.compile(r'(?!.*)', re.IGNORECASE), {}

    try:
        escaped_patterns = []
        group_mapping = {}

        for i, (pattern, category, subtype) in enumerate(patterns):
            group_name = f"pattern_{i}"
            escaped_patterns.append(f"(?P<{group_name}>{re.escape(pattern)})")
            group_mapping[group_name] = (category, subtype)

        combined = "|".join(escaped_patterns)
        compiled_regex = re.compile(combined, re.IGNORECASE)
        return compiled_regex, group_mapping
    except re.error as e:
        raise ValueError(f"Failed to compile patterns: {e}")


def find_matching_pattern(text: str, compiled_pattern: re.Pattern, group_mapping: Dict[str, Tuple[str, str]]) -> Optional[Tuple[str, str]]:
    """
    Return the (category, subtype) of the first pattern that matched, or None.
    """
    match = compiled_pattern.search(text)
    if match:
        for group_name, (category, subtype) in group_mapping.items():
            if match.group(group_name):
                return (category, subtype)
    return None


def commit_matches_patterns(commit, compiled_pattern: re.Pattern, group_mapping: Dict[str, Tuple[str, str]]) -> Optional[Tuple[str, str]]:
    """
    Check if commit matches any pattern and return (category, subtype) of first match.
    """
    author_name = commit['author']
    author_email = commit['email']
    coauthors = extract_coauthors(commit['message'])
    coauthors.append((author_name, author_email))

    # Check if any co-author matches any pattern
    for coauthor_name, coauthor_email in coauthors:
        # Check name first
        result = find_matching_pattern(
            coauthor_name, compiled_pattern, group_mapping)
        if result:
            return result

        # Check email
        result = find_matching_pattern(
            coauthor_email, compiled_pattern, group_mapping)
        if result:
            return result

    return None


def analyze_repository(repo_path: str, ai_patterns: List[Tuple[str, str, str]], bot_patterns: List[Tuple[str, str, str]]) -> List[Tuple[str, str, str]]:
    """Analyze a single repository for commit statistics."""
    repo_name = os.path.basename(repo_path)
    repo = GitRepository(repo_path)
    commits = repo.get_commit_info()
    github_url = repo.get_github_url()
    print(f"\n🔍 Processing commits for repo: {repo_name}")
    commit_filter = CommitFilter()

    # Compile patterns once for better performance
    compiled_ai_patterns, ai_group_mapping = compile_patterns_with_names(
        ai_patterns)
    compiled_bot_patterns, bot_group_mapping = compile_patterns_with_names(
        bot_patterns)

    result = []

    # Analyze each commit
    for commit in commits:
        commit_type = "human"  # default decision
        subtype = ""  # default subtype

        # Check AI patterns first
        ai_match = commit_matches_patterns(
            commit, compiled_ai_patterns, ai_group_mapping)
        if ai_match:
            commit_type, subtype = ai_match
        else:
            # Then check bot patterns
            bot_match = commit_matches_patterns(
                commit, compiled_bot_patterns, bot_group_mapping)
            if bot_match:
                commit_type, subtype = bot_match

        result.append((commit["hash"], commit_type, subtype))
    return result


def read_pattern_csv(file_path: str) -> List[Tuple[str, str, str]]:
    patterns = []
    with open(file_path, newline='', encoding='utf-8') as csvfile:
        reader = csv.reader(csvfile)
        for row in reader:
            if len(row) != 3:
                raise ValueError(f"Invalid row in {file_path}: {row}")
            patterns.append((row[0].strip(), row[1].strip(), row[2].strip()))
    return patterns


def read_pattern_csv_simple(file_path: str) -> List[str]:
    patterns = []
    with open(file_path, newline='', encoding='utf-8') as csvfile:
        reader = csv.reader(csvfile)
        for row in reader:
            if len(row) != 3:
                raise ValueError(f"Invalid row in {file_path}: {row}")
            patterns.append(row[0].strip())
    return patterns


def main():
    parser = argparse.ArgumentParser(
        description="Process AI and Bot pattern CSVs.")
    parser.add_argument("directory", type=str,
                        help="Path to the working directory")
    parser.add_argument("-a", "--ai_csv", type=str,
                        required=True, help="Input CSV file for AI patterns")
    parser.add_argument("-b", "--bot_csv", type=str,
                        required=True, help="Input CSV file for Bot patterns")
    parser.add_argument("-o", "--output_csv", type=str,
                        required=True, help="Name of the output CSV file")

    args = parser.parse_args()

    # Validate directory
    if not os.path.isdir(args.directory):
        raise FileNotFoundError(f"Directory not found: {args.directory}")

    # Read AI and Bot pattern files (using full CSV format)
    ai_patterns = read_pattern_csv(args.ai_csv)
    bot_patterns = read_pattern_csv(args.bot_csv)

    print(
        f"Read {len(ai_patterns)} AI patterns and {len(bot_patterns)} Bot patterns.")

    # Output path
    output_path = args.output_csv

    classification = analyze_repository(
        args.directory, ai_patterns, bot_patterns)

    # Write results to CSV with subtype column
    with open(output_path, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["commit", "type", "details"])
        for row in classification:
            writer.writerow(row)

    print(f"Output written to: {output_path}")


if __name__ == "__main__":
    main()
