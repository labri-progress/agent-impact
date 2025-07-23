#!/bin/bash

# ==============================================================================
# Adoption Analysis Pipeline
#
# This script executes the full data analysis pipeline for the 1-adoption
# study. It chains together the necessary Python scripts, passing the output
# of each step as the input to the next.
#
# Usage:
#   ./run_pipeline.sh <input_repos.csv> <input_patterns.csv> <output_directory>
#
# Arguments:
#   - <input_repos.csv>: Path to the CSV file containing a 'github_url' column.
#   - <input_patterns.csv>: Path to the CSV file with 'tool_name' and 'file_pattern'.
#   - <output_directory>: The base directory where all results will be stored.
# ==============================================================================

set -e
set -o pipefail

# --- Argument Validation ---
if [ "$#" -ne 3 ]; then
    echo "Usage: $0 <input_repos.csv> <input_patterns.csv> <output_directory>"
    exit 1
fi

# --- Configuration from Arguments ---
INPUT_REPOS_CSV="$1"
INPUT_PATTERNS_CSV="$2"
OUTPUT_DIR="$3"

# --- Environment Setup ---
# Get the absolute path of the directory where this script is located
SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
# The project's source root is the parent directory of the script's directory
PROJECT_ROOT=$( dirname -- "$SCRIPT_DIR" )

# Add the project root to the PYTHONPATH. This allows the scripts to find the 'aie' module.
export PYTHONPATH="$PROJECT_ROOT"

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
# Sub-directories for different types of output
FILE_LISTS_DIR="$OUTPUT_DIR/file_lists"
MATCHED_FILE_LISTS_DIR="$OUTPUT_DIR/matched_file_lists"
REPOS_DIR="$OUTPUT_DIR/repos"
EXTRACTED_FILES_DIR="$OUTPUT_DIR/extracted_files"
DETAILED_REPORTS_DIR="$OUTPUT_DIR/detailed_reports"
DETAILED_REPORTS_DIR0="$OUTPUT_DIR/detailed_reports_1"
VISUALIZATIONS_DIR="$OUTPUT_DIR/visualizations"

# Intermediate and final CSV files
STEP1_OUTPUT_CSV="$OUTPUT_DIR/1_file_lists.csv"
STEP2_OUTPUT_CSV="$OUTPUT_DIR/2_tools_found.csv"
STEP3_OUTPUT_CSV="$OUTPUT_DIR/3_cloned.csv"
STEP4_OUTPUT_CSV="$OUTPUT_DIR/4_metadata_extracted.csv"
STEP5_OUTPUT_CSV="$OUTPUT_DIR/5_files_extracted.csv"

# --- Setup ---
echo "Setting up output directories in '$OUTPUT_DIR'..."
mkdir -p "$OUTPUT_DIR"
mkdir -p "$FILE_LISTS_DIR"
mkdir -p "$MATCHED_FILE_LISTS_DIR"
mkdir -p "$REPOS_DIR"
mkdir -p "$EXTRACTED_FILES_DIR"
mkdir -p "$DETAILED_REPORTS_DIR"
mkdir -p "$VISUALIZATIONS_DIR"
echo "Setup complete."
echo

# --- Pipeline Execution ---

echo "===== STEP 1: Generating File Lists ====="
python3 "$SCRIPT_DIR/generate-file-lists.py" "$INPUT_REPOS_CSV" \
    --output_dir "$FILE_LISTS_DIR" \
    --output_csv "$STEP1_OUTPUT_CSV" \
    --url_column "github_url"
echo "Step 1 complete."
echo

echo "===== STEP 2: Finding Tools in Repositories ====="
python3 "$SCRIPT_DIR/find-tools.py" "$STEP1_OUTPUT_CSV" "$INPUT_PATTERNS_CSV" "$STEP2_OUTPUT_CSV" \
    --detailed-reports-dir "$DETAILED_REPORTS_DIR0" \
    --matched-files-dir "$MATCHED_FILE_LISTS_DIR"
echo "Step 2 complete."
echo

echo "===== STEP 3: Partially Cloning Tool-Adopting Repositories ====="
python3 "$SCRIPT_DIR/partial-clone-repos.py" "$STEP2_OUTPUT_CSV" "$REPOS_DIR" "$STEP3_OUTPUT_CSV" --only-adopters
echo "Step 3 complete."
echo

echo "===== STEP 4: Extracting Metadata for Matched Files ====="
python3 "$SCRIPT_DIR/extract-pattern-metadata.py" "$STEP3_OUTPUT_CSV" "$INPUT_PATTERNS_CSV" "$STEP4_OUTPUT_CSV" \
    --detailed-reports-dir "$DETAILED_REPORTS_DIR"
echo "Step 4 complete."
echo

echo "===== STEP 5: Extracting Matched Files Content ====="
python3 "$SCRIPT_DIR/extract-pattern-files.py" "$STEP3_OUTPUT_CSV" "$INPUT_PATTERNS_CSV" "$EXTRACTED_FILES_DIR" "$STEP5_OUTPUT_CSV"
echo "Step 5 complete."
echo

echo "===== STEP 6: Generating Visualizations ====="
python3 "$SCRIPT_DIR/generate-visualizations.py" "$DETAILED_REPORTS_DIR" --output-dir "$VISUALIZATIONS_DIR"
echo "Step 6 complete."
echo

# --- Done ---
echo "✅ Pipeline finished successfully!"
echo "Final enriched CSVs are located in: $OUTPUT_DIR"
echo "Detailed reports are in: $DETAILED_REPORTS_DIR"
echo "Extracted file contents are in: $EXTRACTED_FILES_DIR"
echo "Partial clones are in: $REPOS_DIR"
echo "Visualizations are in: $VISUALIZATIONS_DIR"
