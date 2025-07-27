#!/bin/bash

# ==============================================================================
# Productivity Analysis Pipeline
#
# This script executes the full data analysis pipeline for the 2-productivity
# study. It clones a list of repositories and runs a productivity analysis
# on each one in parallel.
#
# Usage:
#   ./run_pipeline.sh <input_repos.csv> <output_directory>
#
# Arguments:
#   - <input_repos.csv>: Path to the CSV file containing a 'github_url' column.
#   - <output_directory>: The base directory where all results will be stored.
# ==============================================================================

set -e
set -o pipefail

# --- Argument Validation ---
if [ "$#" -lt 2 ]; then
    echo "Usage: $0 <input_repos.csv> <output_directory> [optional arguments...]"
    exit 1
fi

# --- Configuration from Arguments ---
INPUT_REPOS_CSV="$1"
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
export PYTHONPATH="$PROJECT_ROOT"

# --- Pre-flight Checks ---
if [ ! -f "$INPUT_REPOS_CSV" ]; then
    echo "Error: Input repos file not found at '$INPUT_REPOS_CSV'"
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

# --- Pipeline Execution ---
echo "===== Starting Productivity Analysis Pipeline ====="
python3 "$SCRIPT_DIR/run_productivity_pipeline.py" "$INPUT_REPOS_CSV" "$OUTPUT_DIR" \
    --ai-patterns "$AI_PATTERNS_CSV" \
    --bot-patterns "$BOT_PATTERNS_CSV" \
    "$@" # Pass through any additional arguments like --main-branch-only

# --- Done ---
echo "✅ Pipeline finished successfully!"
echo "Final analysis files are located in: $OUTPUT_DIR"
