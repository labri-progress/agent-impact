# Refactoring Plan: Accurate Analysis for Shallow Clones

## 1. Problem

The current shallow clone analysis suffers from a subtle bug. When a shallow clone (`--shallow-since`) is performed, the earliest commits in the date range may have parents that are merge commits. Our analysis pipeline (`DailyActivityAnalyzer` and `GitProductivityAnalyzer`) filters out these merge commits *before* passing data to the `DiffProcessor`.

This creates a situation where the `DiffProcessor` receives a commit but cannot find its parent in the provided data set. This can lead to the processor treating the commit as a root commit, incorrectly calculating the diff against an empty tree and resulting in massively inflated "lines added" metrics.

The temporary workaround of fetching more history (`--deepen=10`) is a heuristic that is both inefficient and not guaranteed to work for all repository histories.

## 2. The Architectural Solution

The root cause is the tight coupling between the analyzer's filtering logic and the processor's need for raw data. The solution is to decouple them. The `DiffProcessor` should be able to get the correct diff for any commit directly from the repository, without relying on a pre-filtered list of parent commits from the analyzer.

This plan outlines the steps to implement this robust, architectural fix.

## 3. Detailed Implementation Plan

### Step 1: Enhance `GitRepository` with a Targeted Diff Method

We will add a new method to `aie/git/repository.py` that provides the raw `diff-tree` output for a single commit, which is exactly what the `DiffProcessor` needs.

-   **File to Modify:** `aie/git/repository.py`
-   **Action:** Add a new method: `def get_raw_diff_tree(self, commit_hash: str, parent_hash: Optional[str] = None) -> str:`
-   **Implementation:**
    -   If `parent_hash` is provided, the command will be `git diff-tree --patch --no-commit-id -r {parent_hash} {commit_hash}`.
    -   If `parent_hash` is `None`, it's a root commit. The command will be `git diff-tree --patch --no-commit-id --root -r {commit_hash}`.
    -   The method will execute the command and return the raw string output.

### Step 2: Refactor `DiffProcessor` to be Independent

The `DiffProcessor` will be changed to use the new, direct method for getting diffs.

-   **File to Modify:** `aie/analysis/productivity/processor.py`
-   **Action:** Modify the `process_commit` method.
-   **Implementation:**
    -   The method signature will remain `process_commit(self, commit: Dict, repo: GitRepository, ...)`
    -   It will determine the parent hash to diff against from `commit['parents']`. For non-merges, this is `commit['parents'][0]`. If there are no parents, it's a root commit.
    -   It will call `raw_diff = repo.get_raw_diff_tree(commit['hash'], parent_hash=...)`.
    -   The rest of the method, which parses this raw diff, will remain largely the same. This isolates the change to how the diff is *obtained*, not how it's *parsed*.

### Step 3: Verify Analyzer Compatibility

The `DailyActivityAnalyzer` and other analyzers will be checked to ensure they work with the refactored `DiffProcessor`.

-   **File to Check:** `aie/analysis/productivity/daily_analyzer.py`
-   **Action:** No changes are expected. The analyzer will continue to filter commits and pass the ones it wants to analyze to the `DiffProcessor`. The processor will now handle its own diff data fetching correctly.

### Step 4: Revert the Inefficient Patch

With the architectural fix in place, the `--deepen=10` workaround is no longer needed.

-   **File to Modify:** `aie/git/repository.py`
-   **Action:** In the `deepen_shallow_history` method, revert the fetch command.
-   **Implementation:** Change `git fetch --deepen=10` back to `git fetch --deepen=1`. This makes the initial clone maximally efficient.

## 4. Expected Outcome

This refactoring will result in:
-   **Correctness:** The analysis will be accurate even for commits whose parents are merge commits that are filtered out by the analyzer.
-   **Efficiency:** The initial clone will be faster as we only need to fetch one level of parent history (`--deepen=1`).
-   **Robustness:** The architecture will be cleaner and less prone to subtle data-dependent bugs.
