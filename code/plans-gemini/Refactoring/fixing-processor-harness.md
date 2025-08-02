### Plan: Refactor `DiffProcessor` for Accuracy and Testability

The root cause of the test failures is that the `ProcessorHarness` uses unreliable logic (line counts) to determine a file's status (new, deleted). The fix is to make the `DiffProcessor`'s output more explicit. This plan also incorporates enhancing the test harness to validate exact line numbers, making it more robust.

---

#### **Phase 1: Enhance Core Data Structures and `DiffProcessor`**

The goal is to change `DiffProcessor.process_commit` to return a structured result for each file, including its status and a list of line changes, instead of a flat list of all line changes.

1.  **Create New Dataclasses (`aie/analysis/productivity/dataclasses.py`):**
    *   Introduce a `FileChangeStatus` enum: `ADDED`, `DELETED`, `MODIFIED`.
    *   Introduce a `FileDiffResult` dataclass containing:
        *   `file_path: str`
        *   `status: FileChangeStatus`
        *   `line_changes: List[LineChange]`
        *   `old_path: Optional[str] = None` (for future rename detection)

2.  **Refactor `DiffProcessor` (`aie/analysis/productivity/processor.py`):**
    *   The `_parse_single_file_diff` method will be updated to determine the `FileChangeStatus` by inspecting `a_path` and `b_path`.
    *   The `process_commit` method's return signature will change from `List[LineChange]` to `List[FileDiffResult]`. It will now orchestrate the parsing and return the structured `FileDiffResult` objects.

---

#### **Phase 2: Update Consumers of `DiffProcessor`**

All modules that currently call `process_commit` must be updated to handle the new `List[FileDiffResult]` return type.

1.  **`GitProductivityAnalyzer` (`aie/analysis/productivity/analyzer.py`):**
    *   In `analyze_repository`, the loop that calls `process_commit` will be modified. It will now iterate through the `List[FileDiffResult]` and then access the `line_changes` attribute of each result to populate its `all_changes` list.

2.  **`DailyActivityAnalyzer` (`aie/analysis/productivity/daily_analyzer.py`):**
    *   Similarly, in `analyze_repository`, the loop processing `line_changes` will be nested to first iterate over `FileDiffResult` objects.

3.  **`FileAttributionAnalyzer` (`aie/analysis/attribution/analyzer.py`):**
    *   The `analyze_repository_files` method will be updated to correctly unpack the `FileDiffResult` objects and process the `line_changes` within them.

---

#### **Phase 3: Update Test Harnesses and Scenarios**

This phase fixes the immediate bug and enhances the testing framework.

1.  **`ProcessorHarness` (`tests/harnesses/processor.py`):**
    *   **Fix Status Logic:** The `run_analysis` method will be updated to use the explicit `status` from each `FileDiffResult`. The flawed logic (`is_new = counts['removed'] == 0`) will be replaced with a direct mapping:
        *   `is_new_file = result.status == FileChangeStatus.ADDED`
        *   `is_deleted_file = result.status == FileChangeStatus.DELETED`
    *   **Enhance for Line Number Testing:**
        *   The `ProcessorExpectedRow` named tuple will be extended to include `added_line_numbers: List[int]` and `removed_line_numbers: List[int]`.
        *   The `run_analysis` method will be updated to aggregate not just the counts but also the `line_number` from each `LineChange` object.
        *   The `assert_expectations` method will be updated to compare these lists of line numbers, providing much more precise validation.

2.  **Processor Scenarios (`tests/processor_scenarios/*.txt`):**
    *   The `13_large_block_addition.txt` and `14_large_block_deletion.txt` scenarios will be updated.
    *   The `is_new_file` and `is_deleted_file` flags will be corrected to `False`, as these are modifications to an existing file.
    *   The new `added_line_numbers` and `removed_line_numbers` fields will be added to the `expected_output` to match the enhanced harness.

3.  **Other Harnesses (`churn.py`, `attribution.py`):**
    *   The `ChurnHarness` calls `process_commit` directly and will be updated to handle the new `FileDiffResult` structure.
    *   The `AttributionHarness` and `DailyActivityHarness` use the analyzers, which will be updated in Phase 2. No direct changes should be needed in these harnesses, but they will be reviewed to confirm.
