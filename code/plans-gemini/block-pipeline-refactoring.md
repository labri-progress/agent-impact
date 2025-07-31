# Refactoring Plan: Block-Based Adoption Pipeline (Final)

## 1. Overview

**Problem:** The current `run_pipeline.sh` script processes a large list of repositories in a single pass. Step 1, `generate-file-lists.py`, makes intensive use of the GitHub API and often hits the collective rate limit of all available tokens, causing the entire process to fail.

**Proposed Solution:** We will refactor the pipeline orchestration to process repositories in sequential "blocks." The number of blocks will be determined dynamically by the number of available GitHub tokens. This strategy segments the workload to keep API usage within safe limits for each block. Each block will run through the data collection and per-repo analysis steps. Summary reports, which require a global view, will be generated in a separate, final step after all blocks have been processed.

This approach enhances robustness by isolating failures to smaller chunks and directly addresses the rate-limiting issue by tying the workload to the available API capacity.

## 2. Phase 1: New Orchestrator and Input Splitting

1.  **Create New Orchestrator Script:** A new script, `run_block_pipeline.sh`, will be created to manage the block-based workflow.

2.  **Determine Block Count:** The orchestrator will begin by determining the number of available GitHub tokens (`T`). This will be done by executing a short Python command: `python -c "from aie.api.github import GitHubAPI; print(len(GitHubAPI().token_pool.tokens))"`. The number of blocks will be set to `T`.

3.  **Split Input CSV:** The orchestrator will split the main `input_repos.csv` into `T` smaller, roughly equal-sized CSV files (e.g., `chunk_01.csv`, `chunk_02.csv`, etc.). A utility script will handle the splitting, ensuring the CSV header is preserved in each chunk.

## 3. Phase 2: Block Processing Loop

The new orchestrator will loop from `i = 1 to T`, processing one chunk in each iteration.

1.  **Isolate Block Outputs:** To prevent blocks from overwriting each other's results, all intermediate files and reports for a given block will be stored in a dedicated subdirectory, e.g., `$OUTPUT_DIR/block_01/`.

2.  **Execute Pipeline Steps 1-4 per Block:** Inside the loop, the script will execute the first four pipeline scripts for the current chunk.

    *   **Step 1: `generate-file-lists.py`**
        *   Input: `chunk_XX.csv`
        *   Output: `$OUTPUT_DIR/block_XX/1_file_lists.csv`
        *   File lists dir: `$OUTPUT_DIR/block_XX/file_lists/`

    *   **Step 2: `find-tools.py`**
        *   Input: `$OUTPUT_DIR/block_XX/1_file_lists.csv`
        *   Output: `$OUTPUT_DIR/block_XX/2_tools_found.csv`
        *   Matched file lists dir: `$OUTPUT_DIR/block_XX/matched_file_lists/`
        *   Detailed reports (transient): `$OUTPUT_DIR/block_XX/detailed_reports_0/`

    *   **Step 3: `partial-clone-repos.py`**
        *   Input: `$OUTPUT_DIR/block_XX/2_tools_found.csv`
        *   Output: `$OUTPUT_DIR/block_XX/3_cloned.csv`
        *   Cloned repos dir (shared): `$OUTPUT_DIR/repos/`

    *   **Step 4: `extract-pattern-metadata.py` (Modified)**
        *   **Modification:** This script will be updated to accept a `--no-summaries` flag.
        *   When called with this flag, it will **only** generate the per-repository metric files (e.g., `projects/{repo_name}_metrics.csv`) and will **skip** generating `global_summary.csv` and `tools/*_adoption.csv`.
        *   Input: `$OUTPUT_DIR/block_XX/3_cloned.csv`
        *   Output: `$OUTPUT_DIR/block_XX/4_metadata_extracted.csv`
        *   Detailed reports dir: `$OUTPUT_DIR/block_XX/detailed_reports/` (will contain only the `projects/` subdirectory)

## 4. Phase 3: Aggregation and Final Summarization

After the block processing loop is complete, a new aggregation phase will combine the results.

1.  **Merge Final CSVs:** Concatenate all block-specific metadata CSVs (`$OUTPUT_DIR/block_*/4_metadata_extracted.csv`) into a single, final manifest: `$OUTPUT_DIR/4_metadata_extracted_combined.csv`.

2.  **Generate Global Summaries (New Script):**
    *   A new script, `generate_summary_reports.py`, will be created.
    *   It will take the top-level `$OUTPUT_DIR` as input.
    *   It will scan all `$OUTPUT_DIR/block_*/detailed_reports/projects/` subdirectories to find every per-repository metric file.
    *   It will aggregate this data to generate the final, globally accurate `global_summary.csv` and per-tool `*_adoption.csv` files.
    *   These final summary reports will be saved in the top-level `$OUTPUT_DIR/detailed_reports/` directory.

## 5. Phase 4: Final Analysis and Visualization

With the aggregated data and summary reports in place, the final two steps can run on the complete dataset.

1.  **Step 5: `generate-visualizations.py`**
    *   This script will be pointed to the final `$OUTPUT_DIR/detailed_reports/` directory, which now contains the correct global summaries.

2.  **Step 6: `create-comparison-report.py`**
    *   This script will use the combined `$OUTPUT_DIR/4_metadata_extracted_combined.csv` as its primary input.
