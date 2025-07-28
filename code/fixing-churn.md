# Refactoring Plan: Fixing Churn Analysis

This document outlines the plan to refactor the churn analysis logic in `aie/analysis/productivity/churn.py`. The current implementation has two significant flaws that lead to inaccurate metrics: an incorrect definition of churn and a fragile method for tracking line history.

## 1. The Problems

### Problem 1: Incorrect Definition of Churn

The current `ChurnAnalyzer` filters line changes by `author` and `category` before checking for churn. This means it only detects churn if the *same author*, acting in the *same category*, deletes a line they previously added.

**Why this is wrong:** Code churn is a measure of code stability. It should track the lifecycle of a line of code, regardless of who wrote it or who deleted it. The most valuable insights come from cross-author and cross-category interactions (e.g., a human developer deleting AI-generated code).

**Example of a Missed Scenario:**
1.  An **AI** commit adds a line of code.
2.  A **human** commit later deletes that same line.
3.  **Current Result:** This is **not** counted as churn because the author and category of the addition and deletion do not match.
4.  **Correct Result:** This **should** be counted as churn and attributed to the AI-generated code.

### Problem 2: Identical Line Collision & Whitespace Handling

The system uses an MD5 hash of a line's content to track it. This creates two issues:

1.  **Hash Collisions:** If the same line of code (e.g., a closing brace `}`) appears multiple times, all instances share the same hash. Without the incorrect author/category filter, it becomes impossible to know which addition corresponds to a specific deletion.
2.  **Whitespace Stripping:** The current code uses `content.strip()` before hashing. While this correctly ignores empty lines, it is destructive for languages where indentation is syntactically significant, like Python. It would treat `  return x` and `    return x` as identical, which is incorrect.

## 2. The Refactoring Plan

This plan addresses these issues by implementing a more robust and accurate churn analysis methodology.

### Phase 1: Refine Line Content Processing

**Goal:** Improve the accuracy of the content hash by preserving significant whitespace.

**File to Modify:** `aie/analysis/productivity/processor.py`

**Action:**
In the `_parse_diff_lines` method, the logic for creating `LineChange` objects will be updated. We will stop stripping whitespace from the content being hashed but will continue to ignore lines that are purely whitespace.

**Current Logic:**
```python
content = line[1:].strip()
if content:
    changes.append(self._create_line_change(..., content=content, ...))
```

**New Logic:**
```python
raw_content = line[1:]
# Only process lines that have non-whitespace characters
if raw_content.strip():
    # Create the LineChange using the raw content to preserve indentation
    changes.append(self._create_line_change(..., content=raw_content, ...))
```
The `_create_line_change` method will also be updated to hash the raw content without stripping.

### Phase 2: Overhaul `ChurnAnalyzer` with Positional Matching

**Goal:** Replace the flawed churn detection algorithm with a robust one that correctly identifies churned lines using file location as a primary heuristic.

**File to Modify:** `aie/analysis/productivity/churn.py`

**Actions:**

1.  **Redesign `line_history` Data Structure:** The central data store will be changed.
    *   **From:** A `defaultdict(list)` keyed only by `content_hash`.
    *   **To:** A dictionary where the key is a tuple of `(file_path, content_hash)`. The value will be a list of `LineChange` objects, sorted by line number. This partitions the search space, so we only match additions and deletions that occur in the same file and have the same content.

2.  **Implement "Closest Predecessor" Matching Algorithm:** The `calculate_churn_metrics` method will be completely rewritten.
    *   **Step A: Segregate Changes:** Ingest the full list of `LineChange` objects for a repository. Populate an `additions_map` (keyed by `(file_path, content_hash)`) and a simple `deletions_list`.
    *   **Step B: Match Deletions to Additions:**
        *   Iterate through every `deletion` in the `deletions_list`.
        *   For each deletion, find the list of candidate additions from the `additions_map` using the key `(deletion.file_path, deletion.content_hash)`.
        *   If candidates exist, find the best match: the addition with the **closest `line_number`** that occurred **before** the deletion's timestamp.
        *   Once the best match is found, calculate the `time_survived`. If it's within a given churn threshold, it's a churn event.
        *   **Crucially, the matched addition must be removed from the `additions_map`** to prevent it from being matched with another deletion (i.e., preventing double-counting).
    *   **Step C: Identify Stable Lines:** After the matching loop, any `LineChange` objects remaining in the `additions_map` are lines that were never deleted. Iterate through these survivors and, if their age (`now - addition.timestamp`) exceeds the churn threshold, count them as "stable".

### Phase 3: Correctly Attribute Churn Metrics

**Goal:** Ensure that churn, once detected, is attributed to the author and category of the **original commit that added the line**.

**Files to Modify:** `aie/analysis/productivity/churn.py` and `aie/analysis/productivity/analyzer.py`

**Action:**
The `ChurnAnalyzer` will no longer accept pre-filtered lists of changes. It will process all changes and, when a churn event is detected (a matched addition/deletion pair), it will use the `author` and `category` from the **addition's `LineChange` object** to attribute the churn. The final output will be a dictionary of metrics, aggregated by author and category, but based on a globally correct churn calculation.

## 3. Expected Outcome

*   **Accurate Metrics:** The churn calculation will align with the standard industry definition.
*   **Deeper Insights:** The system will be able to measure cross-author and cross-category churn, such as how often human developers rework AI-generated code.
*   **Robustness:** The new positional matching algorithm will be far more resilient to hash collisions from identical lines, correctly handling real-world codebases.
