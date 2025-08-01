# Phase 1, Step A: Unify the Data Model

This step focuses on creating a single, canonical set of data structures to represent test scenarios. This will eliminate the duplicated and slightly inconsistent data models currently spread across `churn_types.py` and `attribution_types.py`.

## Plan

1.  **Create `tests/util/scenario_types.py`**: A new file will be created to house the unified data models.

2.  **Define Unified Data Classes**: The following classes will be defined in the new file. They are designed to be generic enough to handle churn, attribution, and future test types like the `DiffProcessor` tests.

    *   **`FileState(NamedTuple)`**: Replaces the existing `FileChange` classes. It will represent the state of a single file within a commit.
        - `file_name: str`
        - `content: str`

    *   **`CommitSpec(NamedTuple)`**: A generic representation of a commit.
        - `message: str`
        - `author: str`
        - `days_offset: int`
        - `changes: List[FileState]`
        - `metadata: Dict[str, Any]`: An optional dictionary to hold any extra, test-specific information, such as the `category` for attribution tests.

    *   **`Expectation(NamedTuple)`**: A flexible container for any type of expected outcome.
        - `type: str`: A string identifier like `'churn'`, `'attribution'`, or `'diff_lines'`.
        - `data: Dict[str, Any]`: A dictionary containing the specific key-value pairs for the expectation.

    *   **`TestScenario(NamedTuple)`**: The top-level object representing a full test case.
        - `name: str`
        - `description: str`
        - `history: List[CommitSpec]`
        - `expectations: List[Expectation]`

3.  **Keep Constants**: The date and author constants (`START_DATE`, `END_DATE`, `ALICE`, `BOB`) from `churn_types.py` will be moved into this new file to serve as a single source of truth.

4.  **Deprecation (Deferred)**: The old `churn_types.py` and `attribution_types.py` will be removed in a later step after all dependent code has been migrated to the new types.
