# `adoption` Package Documentation

> _This document was last updated on August 9, 2025._

This document provides a detailed overview of the scripts within the `adoption` directory. These tools are designed to measure the adoption of specific development tools and practices across a large number of software projects.

## Overview

The `adoption` scripts form two primary data analysis pipelines. The main pipeline is a sequential, multi-stage process that starts with a list of repository URLs and ends with detailed reports and visualizations. A second, more specialized pipeline focuses on classifying repositories into specific levels of AI adoption.

---

## Core Workflows

### 1. Main Adoption Pipeline (`run_pipeline.sh`)

This is the primary workflow for gathering adoption data. It is orchestrated by the `run_pipeline.sh` script, which executes a series of Python scripts in sequence. Each script takes the CSV output from the previous step, enriches it with new data, and passes it to the next step.

The pipeline consists of the following automated steps:

1.  **`generate-file-lists.py`**:
    *   **Input**: A CSV file containing repository URLs.
    *   **Action**: Uses an "API-first, clone-as-fallback" strategy to get a complete list of all files for each repository.
    *   **Output**: An enriched CSV (`1_file_lists.csv`) containing the status and the path to a text file containing the file list for each repository.

2.  **`find-tools.py`**:
    *   **Input**: The manifest from the previous step (`1_file_lists.csv`) and a patterns file.
    *   **Action**: Scans the file lists to identify which repositories use specific tools based on file path patterns (e.g., finding a `.github/workflows/` directory indicates GitHub Actions).
    *   **Output**: An enriched CSV (`2_tools_found.csv`) with boolean flags and match counts for each tool. It also generates a new, filtered file list for each repository containing only the paths of the files that matched the patterns.

3.  **`partial_clone_repos.py`**:
    *   **Input**: The manifest from the previous step (`2_tools_found.csv`).
    *   **Action**: Performs a partial clone (`--filter=blob:none`) of the repositories. It has an `--only-adopters` flag to efficiently clone only those repos identified as using at least one tool.
    *   **Output**: An enriched CSV (`3_cloned.csv`) with the status and local path of each clone.

4.  **`extract_pattern_metadata.py`**:
    *   **Input**: The manifest from the cloning step (`3_cloned.csv`).
    *   **Action**: For the files that matched the patterns, it extracts Git history metadata (e.g., creation date, modification count) and the full file content.
    *   **Output**: The final, fully enriched data manifest (`4_metadata_extracted.csv`). It can also generate a directory of detailed reports and save the extracted file contents.

5.  **`generate_visualizations.py`**:
    *   **Input**: The detailed reports directory generated in the previous step.
    *   **Action**: Creates a series of plots, including per-tool adoption timelines and a summary stacked-area chart.
    *   **Output**: A set of PDF files containing the visualizations.

6.  **`create_comparison_report.py`**:
    *   **Input**: The final data manifest (`4_metadata_extracted.csv`) and a separate, richer CSV of repository metrics (e.g., stars, forks).
    *   **Action**: Produces a detailed statistical comparison of projects that adopt the target tools versus those that do not.
    *   **Output**: A detailed PDF report (`comparison_report.pdf`) and a summary CSV of all statistical results.

### 2. Adoption Classification Pipeline (`run_adoption_classification_pipeline.sh`)

This is a more specialized workflow for classifying repositories into detailed AI adoption levels. It combines file-based metrics with a deep analysis of commit history.

The pipeline is orchestrated as follows:

1.  **Prepare Initial Manifest**: The pipeline starts with a manifest of repositories. It can either run `productivity/clone_repos.py` to perform an initial clone or, in `--analysis-only` mode, merge existing manifests.

2.  **Ensure Clones (Optional)**: If the `--ensure-clones` flag is provided, the pipeline executes `adoption/ensure_repos_cloned.py`. This script iterates through the manifest, checks if each repository has a valid local clone, and clones any that are missing, making the pipeline highly resilient.

3.  **Run Classification Analysis**: The final step runs `adoption/run_adoption_classification.py`. This script analyzes the commit history of each cloned repository, identifies AI-authored commits, and combines this data with the file-based metrics from the manifest to assign a final adoption level (e.g., "Pervasive", "Commit-Driven", "Experimental").
