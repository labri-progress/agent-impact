# Plan: AI Adoption Level Classification (V4.3)

**Objective:** To create a new, standalone analysis pipeline that classifies projects into nuanced AI adoption levels. This classification will be based on a synthesis of file-based tool integration metrics from the existing adoption pipeline and new commit-based activity metrics. The final output will preserve all underlying metrics for detailed analysis.

---

### **Finalized Adoption Levels & Thresholds (V4)**

This model uses precise metric definitions to create a granular classification system.

| Level | Name | Criteria | Interpretation |
| :--- | :--- | :--- | :--- |
| **0** | **No Adoption** | `matched_files_count == 0` AND `ai_commit_count == 0`. | No evidence of AI tool use. |
| **1** | **Experimental** | `matched_files_count == 0` AND `0 < ai_commit_count < 5` AND `ai_commit_ratio < 0.01`. | Sporadic, individual use of a tool not configured at the project level. |
| **2** | **Superficial** | `matched_files_count > 0` AND `matched_files_mods == 0` AND `ai_commit_count == 0`. Sub-divided: | A tool was configured once but shows no signs of being actively managed or used. |
| | **2a. Drive-by** | `matched_files_count == 1` AND `matched_files_lines < 10`. | A single, minimal configuration file was added and likely forgotten. The lowest form of integration. |
| | **2b. Latent** | All other cases for Level 2. | A more substantial but still inactive configuration. Clearer initial intent than "Drive-by". |
| **3** | **Actively Managed** | `matched_files_mods > 0` BUT `ai_commit_count == 0`. | The team is actively maintaining the tool's configuration, signaling deliberate adoption, even if commit attribution is off. |
| **4** | **Commit-Driven** | `matched_files_count == 0` AND (`ai_commit_count >= 5` OR `ai_commit_ratio >= 0.01`). | AI tools are actively used for development, but this usage relies on developer-side configuration. |
| **5** | **Confirmed** | `matched_files_count > 0` AND `ai_commit_count > 0`. Sub-divided: | The gold standard: evidence from both sources confirms the tool is integrated and contributing to the codebase. |
| | **5a. Passive** | `matched_files_mods == 0`. | The configuration is present and the tool is used, but the configuration itself is not being actively maintained. |
| | **5b. Active** | `matched_files_mods > 0`. | The strongest signal of healthy adoption. The configuration is managed *and* the tool is actively used. |
| **6** | **Pervasive** | Meets **Confirmed-Active (5b)** criteria AND `ai_commit_ratio > 0.10`. | The most advanced stage: the tool is a central, actively managed, and highly impactful part of the development workflow. |

---

### **Detailed Implementation Plan**

The pipeline will be orchestrated by a shell script, ensuring modularity and consistency with project conventions.

#### **Part 1: Create the Main Orchestration Script (Shell)**

**File:** `productivity/run_adoption_classification_pipeline.sh`

*   **Purpose:** This script will manage the two-step workflow: cloning, then analysis.
*   **Structure & Logic:**
    1.  **Argument Parsing:** It will accept the `input_manifest.csv` and `output_dir`, along with optional flags like `--shallow-since` and `--max-workers`.
    2.  **Path Definitions:** It will define paths for intermediate (`cloned_repos_for_classification.csv`) and final (`adoption_classification.csv`) files.
    3.  **Step 1: Clone Repositories:**
        *   It will call the existing `productivity/clone_repos.py` script.
        *   It will pass the input manifest and specify the intermediate manifest as the output.
        *   It will use the `--shallow-since` and `--deepen-for-analysis` flags to ensure efficient cloning suitable for commit analysis.
    4.  **Step 2: Run Classification Analysis:**
        *   It will call the new `productivity/run_adoption_classification.py` script.
        *   It will use the intermediate manifest of successfully cloned repos as input and specify the final output path.

#### **Part 2: Create the Analysis Script (Python)**

**File:** `productivity/run_adoption_classification.py`

*   **Purpose:** This script will perform the core analysis on the set of *already cloned* repositories.
*   **Structure:**
    1.  **Argument Parsing:** It will accept the path to the intermediate manifest from the cloning step, the final output path, and paths to the AI/bot pattern files.
    2.  **Main Function:** It will load the manifest, prepare tasks for each repository, run the analysis in parallel using `aie.utils.parallel.run_parallel`, and write the final, enriched results to a CSV.

#### **Part 3: Implement the Core Logic (Refined for Data Preservation)**

This logic will reside within `productivity/run_adoption_classification.py`.

1.  **Classification Function (`get_adoption_level`):**
    *   **Signature:** `def get_adoption_level(manifest_row: dict, commit_metrics: dict) -> tuple[str, str]:`
    *   **Logic:** It will implement the full `if/elif/else` logic from the V4 table.
    *   **Return Value:** It will return a tuple containing a level ID and a descriptive name (e.g., `("5b", "Confirmed-Active")`).

2.  **Worker Function (`analyze_repository_adoption`):**
    *   **Signature:** `def analyze_repository_adoption(task: dict) -> dict:`
    *   **Logic:**
        a.  Extract the `clone_path` and the original `manifest_row` from the task dictionary.
        b.  Instantiate `GitRepository(clone_path)`.
        c.  Call `aie.analysis.classification.classify_repository_commits` to get commit data.
        d.  Calculate a `commit_metrics` dictionary containing `total_commits`, `ai_commit_count`, and `ai_commit_ratio`.
        e.  Call `level_id, level_name = get_adoption_level(manifest_row, commit_metrics)`.
        f.  **Create the final, enriched result dictionary:**
            *   Start with a copy of the original `manifest_row`.
            *   Add the new, detailed metrics as separate columns to this dictionary:
                *   `result['total_commits'] = commit_metrics['total_commits']`
                *   `result['ai_commit_count'] = commit_metrics['ai_commit_count']`
                *   `result['ai_commit_ratio'] = commit_metrics['ai_commit_ratio']`
                *   `result['ai_adoption_level_id'] = level_id`
                *   `result['ai_adoption_level_name'] = level_name`
        g.  Return the complete, enriched `result` dictionary.

3.  **Final Aggregation:**
    *   The main function in the analysis script will collect the list of enriched dictionaries from the parallel workers.
    *   It will then call `aie.io.csv.write_csv`, which will dynamically create a header from all keys present in the dictionaries. This ensures that all original data from the adoption manifest is preserved alongside the newly generated classification and its underlying metrics.