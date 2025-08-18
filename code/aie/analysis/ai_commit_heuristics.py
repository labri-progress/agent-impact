import re
from typing import Dict

emoji_pattern = re.compile(
    "["
    "\U0001f600-\U0001f64f"  # emoticons
    "\U0001f300-\U0001f5ff"  # symbols & pictographs
    "\U0001f680-\U0001f6ff"  # transport & map
    "\U0001f1e0-\U0001f1ff"  # flags
    "\U00002700-\U000027bf"  # dingbats
    "\U00002600-\U000026ff"  # misc symbols
    "]+",
    flags=re.UNICODE,
)


def emoji_score(text: str) -> float:
    """Return a score based on number of emojis in the string."""
    emojis = emoji_pattern.findall(text)
    count = len(emojis)

    if count >= 3:
        return 1.0
    elif count == 2:
        return 0.9
    elif count == 1:
        return 0.7
    else:
        return 0.0
    

def message_length_score(text: str) -> float:
    """Return a score based on message length."""
    count = len(text)

    return min(1, count * count / 20000)

def lines_added_score(count: int) -> float:
    """Return a score based on message length."""
    return min(1, count * count / 250000)


def lines_removed_score(count: int) -> float:
    """Return a score based on message length."""
    return min(1, count * count / 40000)


def guess_ai_commit_match(commit: Dict) -> tuple[str, str] | None:
    message = commit.get("message", "")
    lines_added = int(commit.get("lines_added", 0))
    lines_removed = int(commit.get("lines_deleted", 0))
    reasons = []
    reasons.append((emoji_score(message), "emojis"))
    reasons.append((message_length_score(message), "message length"))
    reasons.append((lines_added_score(lines_added), "lines added"))
    reasons.append((lines_removed_score(lines_removed), "lines removed"))
    true_reasons = [x for x in reasons.sort(reverse=True)[:3] if x[0] > 0.2]
    score = sum(x[0] for x in reasons)
    return ("AI-guess", ";".join(true_reasons)) if score >= 1 else None
