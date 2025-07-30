#!/bin/bash

# ==============================================================================
# Adoption Analysis Pipeline (Big Task Version)
#
# This pipeline uses the consolidated `big_task.py` script to perform the
# main data gathering, and then runs the existing visualization and reporting
# scripts on its output.
#
# Usage:
#   ./run_bigtask_pipeline.sh <input_repos.csv> <output_directory> [--start-from-step-2]
# ==============================================================================

set -e
set -o pipefail

# --- Argument Parsing ---
START_FROM_STEP=1
ARGS=()
for arg in "$@"; do
  if [[ "$arg" == "--start-from-step-2" ]]; then
    START_FROM_STEP=2
  else
    ARGS+=("$arg")
  fi
done

# --- Argument Validation ---
if [ "${#ARGS[@]}" -ne 2 ]; then
    echo "Usage: $0 <input_repos.csv> <output_directory> [--start-from-step-2]"
    exit 1
fi

INPUT_REPOS_CSV="${ARGS[0]}"
OUTPUT_DIR="${ARGS[1]}"
INPUT_PATTERNS_CSV="config/file-patterns.csv"

# This file contains richer repository metadata (e.g., stars, forks, etc.)
# TODO: Replace this placeholder with the actual path to your metrics file.
REPO_METRICS_CSV="/Users/rrobbes/Projects/agent-impact/project_lists/gh-repos-10ksample-10stars-100commits-5kloc-active2025.csv"

# --- Setup and Pre-flight Checks ---
echo "Setting up output directory in '$OUTPUT_DIR'..."
mkdir -p "$OUTPUT_DIR"

if [ ! -f "$INPUT_REPOS_CSV" ]; then
    echo "Error: Input repos file not found at '$INPUT_REPOS_CSV'"
    exit 1
fi

if [ ! -f "$INPUT_PATTERNS_CSV" ]; then
    echo "Error: Input patterns file not found at '$INPUT_PATTERNS_CSV'"
    exit 1
fi

if [ ! -f "$REPO_METRICS_CSV" ]; then
    echo "Warning: Repo metrics file not found at '$REPO_METRICS_CSV'. Distribution plots will have limited data."
    # To make the script runnable without this file, we create a dummy file with just a header.
    cat <<EOF > "$OUTPUT_DIR/dummy_metrics.csv"
url
EOF
    REPO_METRICS_CSV="$OUTPUT_DIR/dummy_metrics.csv"
fi

# --- Derived Paths ---
BIG_TASK_OUTPUT_DIR="$OUTPUT_DIR/big_task"
BIG_TASK_SUMMARY_CSV="$OUTPUT_DIR/big_task_summary.csv"
EXTRACTED_FILES_DIR="$OUTPUT_DIR/extracted_files"
DETAILED_REPORTS_DIR="$OUTPUT_DIR/detailed_reports"
VISUALIZATIONS_DIR="$OUTPUT_DIR/visualizations"
ADOPTION_STATS_CSV="$OUTPUT_DIR/adoption_statistics.csv"
RETRY_CSV="$OUTPUT_DIR/retries.csv"

# --- Setup ---
echo "Setting up sub-directories in '$OUTPUT_DIR/'..."
mkdir -p "$BIG_TASK_OUTPUT_DIR" "$EXTRACTED_FILES_DIR" "$DETAILED_REPORTS_DIR" "$VISUALIZATIONS_DIR"
echo "Setup complete."
echo


# --- Pipeline Execution ---
if [ "$START_FROM_STEP" -le 1 ]; then
    echo "===== STEP 1: Running the Consolidated Big Task (First Pass) ====="
    python adoption/big_task.py "$INPUT_REPOS_CSV" "$INPUT_PATTERNS_CSV" "$BIG_TASK_OUTPUT_DIR" "$BIG_TASK_SUMMARY_CSV" \
      --url-column "github_url" \
      --detailed-reports-dir "$DETAILED_REPORTS_DIR" \
      --extracted-files-dir "$EXTRACTED_FILES_DIR" \
      --adoption-stats-csv "$ADOPTION_STATS_CSV" \
      --clone-timeout 600 \
      --task-timeout 1200
    echo

    echo "===== STEP 1.5: Analyzing Failures and Preparing for Retry ====="
    python adoption/retry_failed_repos.py "$INPUT_REPOS_CSV" "$BIG_TASK_OUTPUT_DIR/repo_results" "$RETRY_CSV"
    echo

    # Check if the retry file has content (more than 0 lines)
    if [ -s "$RETRY_CSV" ]; then
        echo "===== STEP 1.6: Retrying Recoverable Failures (Second Pass) ====="
        python adoption/big_task.py "$RETRY_CSV" "$INPUT_PATTERNS_CSV" "$BIG_TASK_OUTPUT_DIR" "$BIG_TASK_SUMMARY_CSV" \
          --url-column "github_url" \
          --detailed-reports-dir "$DETAILED_REPORTS_DIR" \
          --extracted-files-dir "$EXTRACTED_FILES_DIR" \
          --adoption-stats-csv "$ADOPTION_STATS_CSV" \
          --clone-timeout 600 \
          --task-timeout 1200
        echo
    else
        echo "No recoverable failures to retry. Skipping second pass."
        echo
    fi
fi

if [ "$START_FROM_STEP" -le 2 ]; then
    if [ "$START_FROM_STEP" -eq 2 ]; then
        echo "---"
        echo "Starting from Step 2. Cleaning previous visualization results..."
        # Clean the directory where visualizations are stored.
        rm -rf "${VISUALIZATIONS_DIR:?}/"*
        echo "Cleaned up $VISUALIZATIONS_DIR."
        echo "---"
    fi
    echo "===== STEP 2: Generating Adoption Timeline Visualizations ====="
    generate-visualizations "$DETAILED_REPORTS_DIR" --output-dir "$VISUALIZATIONS_DIR"
    echo
fi

if [ "$START_FROM_STEP" -le 3 ]; then
    echo "===== STEP 3: Generating Comparison Report ====="
    # Note: The big_task.py script produces a column named 'uses_any_tool' which is used here.
    create-comparison-report "$BIG_TASK_SUMMARY_CSV" "uses_any_tool" \
      --repo-metrics "$REPO_METRICS_CSV" \
      --output-pdf "$VISUALIZATIONS_DIR/comparison_report.pdf" \
      --output-csv "$VISUALIZATIONS_DIR/comparison_summary.csv"
    echo
fi

# --- Done ---
echo "✅ Big Task Pipeline finished successfully!"
echo "Results are in: $OUTPUT_DIR"
