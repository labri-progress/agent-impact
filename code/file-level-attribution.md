# Plan: File-Level Code Attribution Analysis

This document outlines a plan to analyze code attribution at the file level. This approach serves as a more lightweight and scalable alternative to the full line-by-line lifecycle analysis, providing key insights into collaborative patterns within each file.

## 1. Goal

The primary goal is to produce a single CSV file for each repository, where every row represents a single source file. This row will contain aggregated metrics that describe the file's history and the nature of the contributions (Human, AI, Bot) that have shaped it. The analysis can be scoped to a specific date range.

This plan is based on the **"Original-Author" attribution model (Model B)**. A line's origin is determined by who first wrote it, and this identity is used to calculate the metrics below.

## 2. Proposed File-Level Metrics

For each file, we will calculate the following metrics:

### A. Basic File Information
-   `file_path`: The full path to the file within the repository.
-   `current_total_lines`: The number of lines in the file at the end of the analysis period.
-   `creation_timestamp`: The timestamp of the commit that first created the file.
-   `last_modification_timestamp`: The timestamp of the last commit that touched the file.

### B. Contribution & Churn Metrics
-   `total_commits`: The total number of distinct commits that have modified this file.
-   `unique_authors`: The number of unique authors (by email) who have contributed to this file.
-   `lines_added`: Total count of lines ever added to this file.
-   `lines_deleted`: Total count of lines ever deleted from this file.

### C. "Original Author" Attribution Metrics
This section describes the composition of the *current* file content.
-   `lines_human_originated`: Number of lines in the current file that were originally written by a human.
-   `lines_ai_originated`: Number of lines in the current file that were originally written by an AI.
-   `lines_bot_originated`: Number of lines in the current file that were originally written by a bot.
-   `pct_human_originated`: The percentage of the current file originally written by humans (`lines_human_originated / current_total_lines`).
-   `pct_ai_originated`: The percentage of the current file originally written by AI.
-   `pct_bot_originated`: The percentage of the current file originally written by bots.

### D. Cross-Category Interaction Metrics (The "Churn" between categories)
This section provides insight into how different types of contributors interact with code from other categories.
-   `ai_lines_deleted_by_human`: Count of lines originally written by an **AI** that were later deleted by a **Human**.
-   `ai_lines_deleted_by_bot`: Count of lines originally written by an **AI** that were later deleted by a **Bot**.
-   `human_lines_deleted_by_ai`: Count of lines originally written by a **Human** that were later deleted by an **AI**.
-   `human_lines_deleted_by_bot`: Count of lines originally written by a **Human** that were later deleted by a **Bot**.
-   `bot_lines_deleted_by_human`: Count of lines originally written by a **Bot** that were later deleted by a **Human**.
-   `bot_lines_deleted_by_ai`: Count of lines originally written by a **Bot** that were later deleted by an **AI**.

## 3. Proposed Final CSV Format

The final output for each repository (`{repo_name}_file_attribution.csv`) would have the following columns:

| Column Name                 | Description                                                              |
| --------------------------- | ------------------------------------------------------------------------ |
| `file_path`                 | Path to the source file.                                                 |
| `current_total_lines`       | Total lines in the final version of the file.                            |
| `creation_timestamp`        | When the file was first created.                                         |
| `last_modification_timestamp`| When the file was last modified.                                         |
| `total_commits`             | Total number of commits touching the file.                               |
| `unique_authors`            | Number of unique authors for the file.                                   |
| `lines_added`               | Gross lines added over the file's lifetime.                              |
| `lines_deleted`             | Gross lines deleted over the file's lifetime.                            |
| `lines_human_originated`    | Current lines originally from a human.                                   |
| `lines_ai_originated`       | Current lines originally from an AI.                                     |
| `lines_bot_originated`      | Current lines originally from a bot.                                     |
| `pct_human_originated`      | Percentage of current file from humans.                                  |
| `pct_ai_originated`         | Percentage of current file from AI.                                      |
| `pct_bot_originated`        | Percentage of current file from bots.                                    |
| `ai_lines_deleted_by_human` | Lines created by AI, but deleted by a Human.                             |
| `ai_lines_deleted_by_bot`   | Lines created by AI, but deleted by a Bot.                               |
| `human_lines_deleted_by_ai` | Lines created by Human, but deleted by an AI.                            |
| `human_lines_deleted_by_bot`| Lines created by Human, but deleted by a Bot.                            |
| `bot_lines_deleted_by_human`| Lines created by Bot, but deleted by a Human.                            |
| `bot_lines_deleted_by_ai`   | Lines created by Bot, but deleted by an AI.                              |

## 4. Implementation Plan

### Step 1: Create a New `FileAttributionAnalyzer`
I will create a new analyzer class in `aie/analysis/productivity/analyzer.py`. This keeps the logic separate from the existing `GitProductivityAnalyzer`.

-   The analyzer will maintain two internal data structures:
    1.  `line_origins: Dict[str, str]`: A dictionary to track the original author category of every line ever created, mapping `content_hash` to `category`.
    2.  `file_metrics: Dict[str, Dict]`: A dictionary where each key is a `file_path` and the value is another dictionary holding all the metrics for that file as they are aggregated.

### Step 2: Implement the Aggregation Logic
The `FileAttributionAnalyzer` will process `LineChange` events from the `DiffProcessor`. Its main analysis method will accept `start_date` and `end_date` to filter the commits being processed.

-   **On Line Addition**:
    1.  Check if the `content_hash` is already in `line_origins`. If not, add it with the current commit's category. This establishes the line's permanent "original author".
    2.  Increment the appropriate `lines_{category}_originated` counter for the file.
    3.  Update basic metrics like `lines_added`, `total_commits`, `last_modification_timestamp`, etc.

-   **On Line Deletion**:
    1.  Look up the `content_hash` in `line_origins` to find its `original_category`.
    2.  Get the `deleter_category` from the current commit.
    3.  If `original_category` and `deleter_category` are different, increment the correct cross-category metric (e.g., `human_lines_deleted_by_ai`).
    4.  Decrement the appropriate `lines_{category}_originated` counter for the file, as this line is no longer in the current version.
    5.  Update basic metrics.

### Step 3: Update the Productivity Pipeline
I will modify `2-productivity/run_productivity_pipeline.py`:

1.  Add three new command-line flags: `--file-attribution` (to enable this analysis), `--start-date YYYY-MM-DD`, and `--end-date YYYY-MM-DD`.
2.  In the `pipeline_worker`, if `--file-attribution` is present, it will instantiate and run the `FileAttributionAnalyzer`, passing the date range.
3.  The results will be written to a new CSV file for each repository, e.g., `{repo_name}_file_attribution.csv`.

This plan provides a clear path to achieving a powerful file-level analysis while managing data complexity.

## 5. Next Steps
This plan is approved. I will now begin the implementation.