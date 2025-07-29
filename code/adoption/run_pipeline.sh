#!/bin/bash

# ==============================================================================
# Adoption Analysis Pipeline (Modernized)
#
# Usage:
#   ./run_pipeline.sh <input_repos.csv> <input_patterns.csv> <output_directory>
# ==============================================================================

set -e
set -o pipefail

# --- Argument Validation ---
if [ "$#" -ne 3 ]; then
    echo "Usage: $0 <input_repos.csv> <input_patterns.csv> <output_directory>"
    exit 1
fi

INPUT_REPOS_CSV="$1"
INPUT_PATTERNS_CSV="$2"
OUTPUT_DIR="$3"

# --- Pre-flight Checks ---
if [ ! -f "$INPUT_REPOS_CSV" ]; then
    echo "Error: Input repos file not found at '$INPUT_REPOS_CSV'"
    exit 1
fi

if [ ! -f "$INPUT_PATTERNS_CSV" ]; then
    echo "Error: Input patterns file not found at '$INPUT_PATTERNS_CSV'"
    exit 1
fi

# --- Derived Paths ---
FILE_LISTS_DIR="$OUTPUT_DIR/file_lists"
MATCHED_FILE_LISTS_DIR="$OUTPUT_DIR/matched_file_lists"
REPOS_DIR="$OUTPUT_DIR/repos"
EXTRACTED_FILES_DIR="$OUTPUT_DIR/extracted_files"
DETAILED_REPORTS_DIR="$OUTPUT_DIR/detailed_reports"
DETAILED_REPORTS_DIR0="$OUTPUT_DIR/detailed_reports_1"
VISUALIZATIONS_DIR="$OUTPUT_DIR/visualizations"

STEP1_OUTPUT_CSV="$OUTPUT_DIR/1_file_lists.csv"
STEP2_OUTPUT_CSV="$OUTPUT_DIR/2_tools_found.csv"
STEP3_OUTPUT_CSV="$OUTPUT_DIR/3_cloned.csv"
STEP4_OUTPUT_CSV="$OUTPUT_DIR/4_metadata_extracted.csv"
STEP5_OUTPUT_CSV="$OUTPUT_DIR/5_files_extracted.csv"

# --- Setup ---
echo "Setting up output directories in '$OUTPUT_DIR'..."
mkdir -p "$FILE_LISTS_DIR" "$MATCHED_FILE_LISTS_DIR" "$REPOS_DIR" \
         "$EXTRACTED_FILES_DIR" "$DETAILED_REPORTS_DIR" "$VISUALIZATIONS_DIR"
echo "Setup complete."
echo

# --- Pipeline Execution ---
echo "===== STEP 1: Generating File Lists ====="
generate-file-lists "$INPUT_REPOS_CSV" \
  --output_dir "$FILE_LISTS_DIR" \
  --output_csv "$STEP1_OUTPUT_CSV" \
  --url_column "github_url"
echo

echo "===== STEP 2: Finding Tools in Repositories ====="
find-tools "$STEP1_OUTPUT_CSV" "$INPUT_PATTERNS_CSV" "$STEP2_OUTPUT_CSV" \
  --detailed-reports-dir "$DETAILED_REPORTS_DIR0" \
  --matched-files-dir "$MATCHED_FILE_LISTS_DIR"
echo

echo "===== STEP 3: Partially Cloning Tool-Adopting Repositories ====="
partial-clone-repos "$STEP2_OUTPUT_CSV" "$REPOS_DIR" "$STEP3_OUTPUT_CSV" --only-adopters
echo

echo "===== STEP 4: Extracting Metadata and Content for Matched Files ====="
extract-pattern-metadata "$STEP3_OUTPUT_CSV" "$INPUT_PATTERNS_CSV" "$STEP4_OUTPUT_CSV" \
  --detailed-reports-dir "$DETAILED_REPORTS_DIR" \
  --extracted-files-dir "$EXTRACTED_FILES_DIR"
echo

echo "===== STEP 5: Generating Visualizations ====="
generate-visualizations "$DETAILED_REPORTS_DIR" --output-dir "$VISUALIZATIONS_DIR"
echo

# --- Done ---
echo "✅ Pipeline finished successfully!"
echo "Results are in: $OUTPUT_DIR"
