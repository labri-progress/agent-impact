#!/bin/bash

# ==============================================================================
# Adoption Analysis Pipeline (Block-Based for Rate Limiting)
#
# Usage:
#   ./run_block_pipeline.sh <input_repos.csv> <input_patterns.csv> <output_directory>
#
# This script processes repositories in blocks to avoid hitting GitHub API
# rate limits. The size of each block is calculated based on the total
# hourly request capacity of all available GitHub tokens.
# ==============================================================================

set -e
set -o pipefail

# --- Argument Validation ---
if [ "$#" -ne 2 ]; then
    echo "Usage: $0 <input_repos.csv> <input_patterns.csv> <output_directory>"
    exit 1
fi

INPUT_REPOS_CSV="$1"
OUTPUT_DIR="$2"
INPUT_PATTERNS_CSV="config/file-patterns.csv"


# This file contains richer repository metadata (e.g., stars, forks, etc.)
# TODO: Replace this placeholder with the actual path to your metrics file.
REPO_METRICS_CSV="/Users/rrobbes/Projects/agent-impact/project_lists/repos-10stars-100commits-5kloc-active-jun25-date-07-25.csv"

# --- Setup and Pre-flight Checks ---
echo "Setting up output directory in '$OUTPUT_DIR/'..."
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

# --- Block Calculation and Input Splitting ---
echo "Determining chunk size based on available GitHub tokens..."
# The python script prints a log message, so we pipe to tail -n 1 to get the actual number.
NUM_TOKENS=$(python3 -c "from aie.api.github import GitHubAPI; print(len(GitHubAPI().token_pool.tokens))" 2>/dev/null | tail -n 1)

if ! [[ "$NUM_TOKENS" =~ ^[0-9]+$ ]] || [ -z "$NUM_TOKENS" ]; then
    echo "Warning: Could not determine a valid number of GitHub tokens. Defaulting to 1."
    NUM_TOKENS=1
fi

if [ "$NUM_TOKENS" -eq "0" ]; then
    echo "Warning: No GitHub tokens found. Assuming capacity for 1 token."
    NUM_TOKENS=1
fi

# Calculate chunk size: 5000 requests per token, with a 5% safety margin.
CHUNK_SIZE=$(( (5000 * NUM_TOKENS * 95) / 100 ))
echo "Found $NUM_TOKENS token(s). Setting chunk size to $CHUNK_SIZE repositories per block."

CHUNKS_DIR="$OUTPUT_DIR/chunks"
mkdir -p "$CHUNKS_DIR"

# Split the CSV into chunks of $CHUNK_SIZE, preserving the header
HEADER=$(head -n 1 "$INPUT_REPOS_CSV")
BODY_FILE=$(mktemp)
tail -n +2 "$INPUT_REPOS_CSV" > "$BODY_FILE"

split -l "$CHUNK_SIZE" "$BODY_FILE" "$CHUNKS_DIR/chunk_"
rm "$BODY_FILE"

NUM_CHUNKS=$(ls -1 "$CHUNKS_DIR"/chunk_* | wc -l)
echo "Input has been split into $NUM_CHUNKS chunk(s) in '$CHUNKS_DIR'."

for CHUNK_FILE in "$CHUNKS_DIR"/chunk_*; do
    # Prepend the header to each chunk
    TEMP_FILE=$(mktemp)
    echo "$HEADER" > "$TEMP_FILE"
    cat "$CHUNK_FILE" >> "$TEMP_FILE"
    mv "$TEMP_FILE" "$CHUNK_FILE"
done
echo

# --- Pipeline Execution ---
BLOCK_COUNT=0
for CHUNK_FILE in "$CHUNKS_DIR"/chunk_*; do
    BLOCK_COUNT=$((BLOCK_COUNT + 1))
    echo "=============================================================================="
    echo "===== PROCESSING BLOCK $BLOCK_COUNT / $NUM_CHUNKS ====="
    echo "=============================================================================="

    BLOCK_DIR="$OUTPUT_DIR/block_${BLOCK_COUNT}"
    mkdir -p "$BLOCK_DIR"

    # --- Derived Paths for the current block ---
    FILE_LISTS_DIR="$BLOCK_DIR/file_lists"
    MATCHED_FILE_LISTS_DIR="$BLOCK_DIR/matched_file_lists"
    REPOS_DIR="$OUTPUT_DIR/repos" # Shared across blocks
    EXTRACTED_FILES_DIR="$OUTPUT_DIR/extracted_files" # Shared across blocks
    DETAILED_REPORTS_DIR_0="$BLOCK_DIR/detailed_reports_0"
    DETAILED_REPORTS_DIR="$BLOCK_DIR/detailed_reports"
    VISUALIZATIONS_DIR="$OUTPUT_DIR/visualizations" # Final output

    STEP1_OUTPUT_CSV="$BLOCK_DIR/1_file_lists.csv"
    STEP2_OUTPUT_CSV="$BLOCK_DIR/2_tools_found.csv"
    STEP3_OUTPUT_CSV="$BLOCK_DIR/3_cloned.csv"
    STEP4_OUTPUT_CSV="$BLOCK_DIR/4_metadata_extracted.csv"

    # --- Setup block-specific directories ---
    mkdir -p "$FILE_LISTS_DIR" "$MATCHED_FILE_LISTS_DIR" "$REPOS_DIR" \
             "$EXTRACTED_FILES_DIR" "$DETAILED_REPORTS_DIR_0" "$DETAILED_REPORTS_DIR"

    echo "===== [Block $BLOCK_COUNT] STEP 1: Generating File Lists ====="
    generate-file-lists "$CHUNK_FILE" \
      --output_dir "$FILE_LISTS_DIR" \
      --output_csv "$STEP1_OUTPUT_CSV" \
      --url_column "github_url"
    echo

    echo "===== [Block $BLOCK_COUNT] STEP 2: Finding Tools in Repositories ====="
    find-tools "$STEP1_OUTPUT_CSV" "$INPUT_PATTERNS_CSV" "$STEP2_OUTPUT_CSV" \
      --detailed-reports-dir "$DETAILED_REPORTS_DIR_0" \
      --matched-files-dir "$MATCHED_FILE_LISTS_DIR"
    echo

    echo "===== [Block $BLOCK_COUNT] STEP 3: Partially Cloning Tool-Adopting Repositories ====="
    partial-clone-repos "$STEP2_OUTPUT_CSV" "$REPOS_DIR" "$STEP3_OUTPUT_CSV" --only-adopters
    echo

    echo "===== [Block $BLOCK_COUNT] STEP 4: Extracting Metadata (No Summaries) ====="
    extract-pattern-metadata "$STEP3_OUTPUT_CSV" "$INPUT_PATTERNS_CSV" "$STEP4_OUTPUT_CSV" \
      --detailed-reports-dir "$DETAILED_REPORTS_DIR" \
      --extracted-files-dir "$EXTRACTED_FILES_DIR" \
      --no-summaries # This flag needs to be implemented
    echo
done

echo "=============================================================================="
echo "===== ALL BLOCKS PROCESSED. STARTING AGGREGATION AND FINALIZATION. ====="
echo "=============================================================================="

# --- Aggregation ---
FINAL_METADATA_CSV="$OUTPUT_DIR/4_metadata_extracted_combined.csv"
echo "Merging final metadata CSVs into '$FINAL_METADATA_CSV/'..."
# Find all the final CSVs from the blocks, use awk to print the header from the first file
# and then the content (from line 2 onwards) from all files.
find "$OUTPUT_DIR" -path "*/block_*/4_metadata_extracted.csv" -print0 | \
  xargs -0 awk 'FNR==1 && NR!=1 {next} {print}' > "$FINAL_METADATA_CSV"
echo

# --- Final Steps ---
FINAL_DETAILED_REPORTS_DIR="$OUTPUT_DIR/detailed_reports"
FINAL_VISUALIZATIONS_DIR="$OUTPUT_DIR/visualizations"
mkdir -p "$FINAL_DETAILED_REPORTS_DIR" "$FINAL_VISUALIZATIONS_DIR"

echo "===== STEP 5: Generating Final Summary Reports ====="
# This script needs to be created
generate-summary-reports "$OUTPUT_DIR" \
  --output-dir "$FINAL_DETAILED_REPORTS_DIR" \
  --patterns-csv "$INPUT_PATTERNS_CSV" \
  --combined-csv "$FINAL_METADATA_CSV"
echo

echo "===== STEP 6: Generating Adoption Timeline Visualizations ====="
generate-visualizations "$FINAL_DETAILED_REPORTS_DIR" --output-dir "$FINAL_VISUALIZATIONS_DIR"
echo

echo "===== STEP 7: Generating Comparison Report ====="
create-comparison-report "$FINAL_METADATA_CSV" "uses_any_tool" \
  --repo-metrics "$REPO_METRICS_CSV" \
  --output-pdf "$FINAL_VISUALIZATIONS_DIR/comparison_report.pdf" \
  --output-csv "$FINAL_VISUALIZATIONS_DIR/comparison_summary.csv"
echo

# --- Done ---
echo "✅ Block-based pipeline finished successfully!"
echo "Results are in: $OUTPUT_DIR"
