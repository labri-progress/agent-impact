#!/bin/bash

# ==============================================================================
# Productivity Analysis Pipeline
#
# This script executes the full data analysis pipeline for the 2-productivity
# study. It selects projects from a manifest, clones them, and runs a
# productivity analysis on each one in parallel.
#
# Usage:
#   ./run_pipeline.sh <input_manifest.csv> <output_directory>
#
# Arguments:
#   - <input_manifest.csv>: Path to the main manifest CSV file containing a 'url' column.
#   - <output_directory>: The base directory where all results will be stored.
# ==============================================================================

set -e
set -o pipefail

# --- Argument Validation ---
if [ "$#" -lt 2 ]; then
    echo "Usage: $0 <input_manifest.csv> <output_directory> [optional arguments...]"
    exit 1
fi

# --- Configuration from Arguments ---
INPUT_MANIFEST_CSV="$1"
OUTPUT_DIR="$2"
shift 2 # Removes the first two arguments, leaving only optional ones in $@


# --- Environment Setup ---
# Get the absolute path of the directory where this script is located
SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
# The project's source root is the parent directory of the script's directory
PROJECT_ROOT=$( dirname -- "$SCRIPT_DIR" )
# The config directory is at the same level as the script's directory
CONFIG_DIR="$PROJECT_ROOT/config"

# Add the project root to the PYTHONPATH. This allows the scripts to find the 'aie' module.


# --- Pre-flight Checks ---
if [ ! -f "$INPUT_MANIFEST_CSV" ]; then
    echo "Error: Input manifest file not found at '$INPUT_MANIFEST_CSV'"
    exit 1
fi

AI_PATTERNS_CSV="$CONFIG_DIR/ai_authors.csv"
BOT_PATTERNS_CSV="$CONFIG_DIR/bots.csv"

if [ ! -f "$AI_PATTERNS_CSV" ]; then
    echo "Error: AI patterns file not found at '$AI_PATTERNS_CSV'"
    exit 1
fi

if [ ! -f "$BOT_PATTERNS_CSV" ]; then
    echo "Error: Bot patterns file not found at '$BOT_PATTERNS_CSV'"
    exit 1
fi

# --- Pipeline Configuration ---
SELECTED_PROJECTS_DIR="$OUTPUT_DIR/selected_projects"
SELECTED_REPOS_CSV="$SELECTED_PROJECTS_DIR/selected_repos.csv"

# --- Pipeline Execution ---
echo "===== Starting Productivity Analysis Pipeline ===="

# --- Step 1: Select Projects ---
echo "--- Step 1: Selecting projects from manifest ---"
python3 "$SCRIPT_DIR/select_projects.py" "$INPUT_MANIFEST_CSV" "$SELECTED_REPOS_CSV"
echo "--- Step 1 complete. Selected repos list at $SELECTED_REPOS_CSV ---"


# --- Step 2: Run Productivity Analysis ---
echo "--- Step 2: Running main productivity analysis ---"
python3 "$SCRIPT_DIR/run_productivity_pipeline.py" "$SELECTED_REPOS_CSV" "$OUTPUT_DIR" \
    --ai-patterns "$AI_PATTERNS_CSV" \
    --bot-patterns "$BOT_PATTERNS_CSV" \
    "$@" # Pass through any additional arguments like --main-branch-only

# --- Done ---
echo "✅ Pipeline finished successfully!"
echo "Final analysis files are located in: $OUTPUT_DIR"
