#!/usr/bin/env python3
"""
Conventional commit type classifier.

Classifies commit messages according to conventional commit specification.
Supported types: feat, fix, chore, docs, refactor, style, test, build, ci, perf, revert
"""

import re
from typing import Optional

try:
    import emoji
    HAS_EMOJI = True
except ImportError:
    HAS_EMOJI = False


# Conventional commit types
COMMIT_TYPES = {
    "chore", "docs", "feat", "fix", "refactor", "style", "test",
    "build", "ci", "perf", "revert"
}

# Regex pattern for conventional commits: type(scope): message
COMMIT_TYPE_PATTERN = re.compile(r"^([\w-]+)(\([^)]+\))?:\s*")


def strip_emojis(s: str) -> str:
    """
    Remove emojis from string.
    
    Args:
        s: Input string
    
    Returns:
        String with emojis removed
    """
    if not HAS_EMOJI:
        return s
    return emoji.replace_emoji(s, "")


def extract_commit_type(message: Optional[str]) -> str:
    """
    Extract conventional commit type from a commit message.
    
    Parses the first line of the message and looks for a conventional
    commit pattern: type(scope): message
    
    Args:
        message: Commit message (may be multiline)
    
    Returns:
        Normalized commit type (lowercase), or empty string if no match
    """
    if not message or not isinstance(message, str):
        return ""
    
    # Get first line only
    first_line = message.split('\n')[0].strip()
    
    # Strip emojis
    first_line = strip_emojis(first_line).lstrip()
    
    # Try to match conventional commit pattern
    match = COMMIT_TYPE_PATTERN.match(first_line)
    if match:
        type_raw = match.group(1).lower()
        if type_raw in COMMIT_TYPES:
            return type_raw
    
    return ""


def get_commit_type_categories() -> dict[str, list[str]]:
    """
    Get commit type categories for visualization and analysis.
    
    Returns:
        Dict with 'types' (all conventional types) and 'all' (types + 'none')
    """
    return {
        'types': sorted(COMMIT_TYPES),
        'all': sorted(COMMIT_TYPES) + ['none']
    }
