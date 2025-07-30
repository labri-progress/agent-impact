# Plan: Line-Level Code Attribution

This document outlines a plan to extend the productivity analysis to attribute every line of code to its origin (Human, AI, or Bot) and track its lifecycle.

## 1. Goal

The objective is to analyze the entire history of a repository and, for each line of code that ever existed, determine its original author category. Furthermore, we want to understand how these lines evolve—specifically, what happens when a line originally written by an AI is later modified or deleted by a human or a bot.

## 2. Core Concepts & Challenges

-   **Line Lifecycle**: A line of code is not static. It is created, it may be modified (which Git sees as a deletion of the old line and an addition of a new one), and it is eventually deleted.
-   **Content Hashing**: The existing `LineChange` object uses a `content_hash` (an MD5 hash of the stripped line content). This is the key to tracking a specific line's identity through its lifecycle.
-   **The Attribution Question**: The most critical challenge is defining ownership when a line is changed. If an AI writes a line and a human edits it, who gets credit? This is not a technical problem but a conceptual one that requires a clear definition.

## 3. Proposed Attribution Models (Clarification Needed)

To move forward, we must choose an attribution model. I propose two options:

### Model A: Last-Touch Attribution

This is the simplest model. The category of the **last commit to touch a line** determines its owner.

-   **Example**:
    1.  Commit 1 (AI): Adds `print("hello")`. The line is now `AI-written`.
    2.  Commit 2 (Human): Changes the line to `print("hello, world")`. The line is now considered `Human-written`.
-   **Pros**: Simple to implement.
-   **Cons**: It completely erases the history of the line's origin. We would lose the information that the line started as an AI contribution.

### Model B: Original-Author Attribution

This model attributes a line to its **original author forever**. Subsequent modifications or deletions by other categories are recorded as "events" in that line's lifecycle, but ownership does not change.

-   **Example**:
    1.  Commit 1 (AI): Adds `print("hello")`. The line's original author is `AI`.
    2.  Commit 2 (Human): Changes the line to `print("hello, world")`. The original line is now considered **modified by a human**. A new line (`print("hello, world")`) is created, with its original author being `Human`.
    3.  Commit 3 (Bot): Deletes the line. The line created by the human is now considered **deleted by a bot**.
-   **Pros**: Provides a much richer, more accurate history of a contribution's impact. We can track how many AI-generated lines are later modified by humans or survive untouched.
-   **Cons**: More complex to implement and requires a more detailed data structure and output format.

**Recommendation:** Model B seems far more powerful and aligned with the spirit of your request. It allows for a deeper analysis of the collaboration between AI, humans, and bots. **I will proceed assuming Model B, but please let me know if you prefer Model A.**

## 4. Implementation Plan (Based on Model B)

### Step 1: Create a New Dataclass for Line Lifecycles

In `aie/analysis/productivity/dataclasses.py`, I will create a new dataclass to track the full history of each unique line of code.

```python
from typing import Optional, List, Tuple

@dataclass
class LineLifecycle:
    """Tracks the complete history of a unique line of code."""
    content_hash: str
    line_content: str  # Store the actual content for context
    
    original_author: str
    original_category: str
    creation_commit: str
    creation_timestamp: datetime.datetime
    
    # Track who modified or deleted this specific line
    deleted_by_author: Optional[str] = None
    deleted_by_category: Optional[str] = None
    deletion_commit: Optional[str] = None
    deletion_timestamp: Optional[datetime.datetime] = None

    # Status can be 'Active', 'Deleted'
    status: str = 'Active'

    def to_dict(self):
        return asdict(self)
```

### Step 2: Create a New `LineAttributionAnalyzer`

In `aie/analysis/productivity/analyzer.py`, I will create a new analyzer class responsible for building the line lifecycle data.

-   It will have a central dictionary: `lifecycles: Dict[str, LineLifecycle]`. The key will be the `content_hash`.
-   It will process all `LineChange` events from the `DiffProcessor`.
    -   When a line is `added`, it creates a new `LineLifecycle` instance and adds it to the `lifecycles` dictionary.
    -   When a line is `deleted`, it finds the existing `LineLifecycle` for that `content_hash` and updates its status and deletion fields (`deleted_by_category`, `deletion_commit`, etc.).

### Step 3: Update the Productivity Pipeline

In `2-productivity/run_productivity_pipeline.py`:

1.  The `pipeline_worker` will instantiate the new `LineAttributionAnalyzer`.
2.  After processing all commits, the worker will call a new method on the analyzer, `get_lifecycle_metrics()`, which will return a list of `LineLifecycle` objects.
3.  A new output file, `line_attribution.csv`, will be created for each repository, storing the flattened dictionary output of each `LineLifecycle` object.

### Step 4: Define the Final Output

The new `line_attribution.csv` file for each repository will have the following columns, allowing for detailed analysis:

-   `content_hash`
-   `line_content`
-   `original_author`
-   `original_category`
-   `creation_commit`
-   `creation_timestamp`
-   `status` (e.g., 'Active', 'Deleted')
-   `deleted_by_author`
-   `deleted_by_category`
-   `deletion_commit`
-   `deletion_timestamp`

## 5. Next Steps

Please confirm which attribution model you would like me to implement (Model A or Model B). Once confirmed, I will begin executing this plan.
