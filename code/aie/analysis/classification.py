# code/aie/analysis/classification.py
import re
from typing import List, Dict, Tuple, Optional
import os

from aie.git.repository import GitRepository
from aie.analysis.filters import CommitFilter
from aie.utils.parallel import run_parallel

# --- Globals for worker processes ---
# These are initialized in the main process and inherited by workers.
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
    """Compile patterns with named groups for efficient matching."""
    if not patterns:
        return re.compile(r'(?!.*)'), {}  # Regex that never matches
    group_mapping = {}
    escaped_patterns = []
    for i, (pattern, category, subtype) in enumerate(patterns):
        group_name = f"pattern_{i}"
        escaped_patterns.append(f"(?P<{group_name}>{re.escape(pattern)})")
        group_mapping[group_name] = (category, subtype)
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


def classify_commit_worker(commit: Dict) -> Tuple[str, str, str]:
    """Worker function to classify a single commit."""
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


def classify_repository_commits(repo_path: str, ai_patterns_data: list, bot_patterns_data: list, main_branch_only: bool, max_workers: int) -> List[Dict]:
    """
    Analyzes and classifies all commits in a repository in parallel.
    """
    repo = GitRepository(repo_path)
    commit_filter = CommitFilter()

    # --- DEBUG ---
    repo_name = os.path.basename(repo_path)
    print(f"  [DEBUG] Classifying commits for {repo_name}")
    print(f"    - Main Branch Only: {main_branch_only}")
    # --- END DEBUG ---

    # Set globals for worker processes. This is safe with fork-based parallelism.
    global compiled_ai_patterns, ai_group_mapping, compiled_bot_patterns, bot_group_mapping
    compiled_ai_patterns, ai_group_mapping = compile_patterns_with_names(
        ai_patterns_data)
    compiled_bot_patterns, bot_group_mapping = compile_patterns_with_names(
        bot_patterns_data)

    all_commits = repo.get_commit_info(
        all_branches=not main_branch_only, include_merges=False)

    # --- DEBUG ---
    print(
        f"    - Step 1: `get_commit_info` returned {len(all_commits)} commits.")
    # --- END DEBUG ---

    filtered_commits = [
        c for c in all_commits if commit_filter.should_include_commit(c)]

    # --- DEBUG ---
    print(
        f"    - Step 2: After `commit_filter`, {len(filtered_commits)} commits remain.")
    # --- END DEBUG ---

    if not filtered_commits:
        return []

    results = run_parallel(
        classify_commit_worker,
        filtered_commits,
        max_workers=max_workers,
        description=f"Classifying {len(filtered_commits)} commits for {repo_name}"
    )

    # --- DEBUG ---
    print(f"    - Step 3: `run_parallel` returned {len(results)} results.")
    # --- END DEBUG ---

    final_results = [
        {'commit': commit_hash, 'type': commit_type, 'details': subtype}
        for commit_hash, commit_type, subtype in results if commit_hash
    ]

    # --- DEBUG ---
    print(f"    - Step 4: Final classification count is {len(final_results)}.")
    # --- END DEBUG ---

    return final_results
