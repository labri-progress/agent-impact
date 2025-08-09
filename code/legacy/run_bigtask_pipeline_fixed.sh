#!/bin/bash

# ==============================================================================
# Adoption Analysis Pipeline (Big Task Version) - FIXED
#
# This pipeline uses the consolidated `big_task_fixed.py` script to perform the
# main data gathering, and then runs the dedicated statistics generation
# script on its output.
#
# Usage:
#   ./run_bigtask_pipeline_fixed.sh <input_repos.csv> <output_directory> [--start-from-step-2]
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
IRRECOVERABLE_FAILURES_CSV="$OUTPUT_DIR/irrecoverable_failures.csv"

# --- Setup ---
echo "Setting up sub-directories in '$OUTPUT_DIR/'..."
mkdir -p "$BIG_TASK_OUTPUT_DIR" "$EXTRACTED_FILES_DIR" "$DETAILED_REPORTS_DIR" "$VISUALIZATIONS_DIR"
echo "Setup complete."
echo


# --- Pipeline Execution ---
if [ "$START_FROM_STEP" -le 1 ]; then
    # Clear previous summary file if starting from scratch
    if [ -f "$BIG_TASK_SUMMARY_CSV" ]; then
        echo "Removing previous summary file: $BIG_TASK_SUMMARY_CSV"
        rm "$BIG_TASK_SUMMARY_CSV"
    fi

    echo "===== STEP 1: Running the Consolidated Big Task (First Pass) ====="
    python adoption/big_task_fixed.py "$INPUT_REPOS_CSV" "$INPUT_PATTERNS_CSV" "$BIG_TASK_OUTPUT_DIR" "$BIG_TASK_SUMMARY_CSV" \
      --url-column "github_url" \
      --detailed-reports-dir "$DETAILED_REPORTS_DIR" \
      --extracted-files-dir "$EXTRACTED_FILES_DIR" \
      --clone-timeout 600 \
      --task-timeout 1200
    echo

    echo "===== STEP 1.5: Analyzing Failures and Preparing for Retry ====="
    python adoption/retry_failed_repos.py "$INPUT_REPOS_CSV" "$BIG_TASK_OUTPUT_DIR/repo_results" "$RETRY_CSV"
    echo

    # Check if the retry file has content (more than 0 lines)
    if [ -s "$RETRY_CSV" ]; then
        echo "===== STEP 1.6: Retrying Recoverable Failures (Second Pass) ====="
        python adoption/big_task_fixed.py "$RETRY_CSV" "$INPUT_PATTERNS_CSV" "$BIG_TASK_OUTPUT_DIR" "$BIG_TASK_SUMMARY_CSV" \
          --url-column "github_url" \
          --detailed-reports-dir "$DETAILED_REPORTS_DIR" \
          --extracted-files-dir "$EXTRACTED_FILES_DIR" \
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

if [ "$START_FROM_STEP" -le 4 ]; then
    echo "===== STEP 4: Calculating Final Statistics ====="
    # Calculate the correct denominator for statistics.
    # Start with the total number of repos in the initial input file.
    # The `tail -n +2` skips the header row. `wc -l` counts the lines.
    INITIAL_TOTAL=$(tail -n +2 "$INPUT_REPOS_CSV" | wc -l | tr -d ' ')
    
    # Find irrecoverable errors: repos that were retried but still failed.
    # We need to check the final status of repos listed in RETRY_CSV.
    # This is a bit complex in bash, so we can use a simple Python script or awk.
    # Let's find which URLs from RETRY_CSV are marked as 'Failed' in the final summary.
    if [ -s "$RETRY_CSV" ]; then
        # Get header from summary to find column index
        HEADER=$(head -n 1 "$BIG_TASK_SUMMARY_CSV")
        URL_COL_NUM=$(echo "$HEADER" | tr ',' '\n' | nl | grep -w 'url' | awk '{print $1}')
        STATUS_COL_NUM=$(echo "$HEADER" | tr ',' '\n' | nl | grep -w 'pipeline_status' | awk '{print $1}')

        # Extract failed URLs from the summary that are also in the retry list
        grep ",Failed," "$BIG_TASK_SUMMARY_CSV" | \
        awk -F, -v url_col="$URL_COL_NUM" '{print $url_col}' | \
        grep -f - "$RETRY_CSV" > "$IRRECOVERABLE_FAILURES_CSV" || true # `true` prevents exit on no match
        
        IRRECOVERABLE_COUNT=$(wc -l < "$IRRECOVERABLE_FAILURES_CSV" | tr -d ' ')
    else
        IRRECOVERABLE_COUNT=0
    fi

    FINAL_TOTAL_FOR_STATS=$((INITIAL_TOTAL - IRRECOVERABLE_COUNT))

    echo "Initial repository count: $INITIAL_TOTAL"
    echo "Irrecoverable failures: $IRRECOVERABLE_COUNT"
    echo "Final total for statistics: $FINAL_TOTAL_FOR_STATS"

    python adoption/generate_final_statistics.py "$BIG_TASK_SUMMARY_CSV" "$INPUT_PATTERNS_CSV" "$ADOPTION_STATS_CSV" \
        --total-repos "$FINAL_TOTAL_FOR_STATS"
    echo
fi


# --- Done ---
echo "✅ Big Task Pipeline finished successfully!"
echo "Results are in: $OUTPUT_DIR"
