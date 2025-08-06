# Plan: Reusing Existing Cloned Repositories

The goal is to leverage the repositories already cloned by the `daily_activity` pipeline for the new `adoption_classification` pipeline, avoiding redundant cloning. This document evaluates two primary strategies for achieving this.

---

### **Option 1: The "Analysis-Only" Approach (Simple & Direct)**

This approach modifies the new pipeline to skip its own cloning step and directly use the output manifest from a previous pipeline run.

*   **Concept:** The `run_adoption_classification_pipeline.sh` script will be given a new `--analysis-only` flag. When this flag is used, the script will bypass its cloning step entirely and proceed directly to the analysis step. It assumes the provided input manifest already contains the necessary `clone_path` for each repository.

*   **Implementation Steps:**
    1.  Modify `run_adoption_classification_pipeline.sh` to accept an `--analysis-only` flag.
    2.  Wrap the "Step 1: Clone Repositories" block in an `if` condition that checks if the flag is present.
    3.  When running the pipeline in this mode, the user would provide the manifest from the daily activity pipeline (e.g., `daily_activity_output/selected_projects/cloned_repos.csv`) as the main input.
    4.  The analysis script (`run_adoption_classification.py`) will then read this manifest and use the `clone_path` column directly.

*   **Pros:**
    *   **Very simple to implement:** Requires only minor changes to the shell script.
    *   **No changes to Python code:** The core analysis logic remains untouched.

*   **Cons:**
    *   **Tightly coupled:** The new pipeline becomes dependent on the daily activity pipeline having been run first.
    *   **Inflexible:** It can only analyze the *exact subset* of repositories that were selected and cloned for the daily activity analysis. If the main adoption manifest contains repos not in that subset, they will be ignored.

---

### **Option 2: The "Shared Clone Directory" Approach (Recommended & Most Robust)**

This approach enhances the existing `clone_repos.py` script to make it aware of a shared, central directory for all cloned repositories, regardless of which pipeline initiated the clone.

*   **Concept:** The `clone_repos.py` script will be modified to check a central location for an existing clone *before* attempting to clone it anew. This makes the cloning process idempotent and shareable across pipelines.

*   **Implementation Steps:**
    1.  **Standardize Clone Location:** Both the `run_daily_activity_pipeline.sh` and the new `run_adoption_classification_pipeline.sh` would be configured to use the *same* base directory for cloning (e.g., `output/shared_clones/`).
    2.  **Enhance `clone_repos.py`:** The `clone_or_update_worker` function would be confirmed to robustly check if a repository already exists at the target `clone_path` before initiating a clone. If it exists, it should immediately return a success status.
    3.  **Update Pipelines:** The shell scripts would be updated to point to this new shared directory.

*   **Pros:**
    *   **Decoupled and Flexible:** Each pipeline can run independently. If the adoption classification pipeline is run on a manifest containing 100 repos, it will reuse the 50 that already exist from the daily activity run and will only clone the 50 new ones.
    *   **Efficient:** Avoids all redundant cloning.
    *   **Centralized Data:** All cloned repositories are stored in one predictable location.

*   **Cons:**
    *   **Requires a convention:** All team members and pipelines must adhere to using the same shared clone directory for the benefit to be realized.

---

### **Decision**

The user has chosen to proceed with **Option 1** for its simplicity and directness.
