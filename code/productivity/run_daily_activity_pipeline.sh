#!/bin/bash
#
# Orchestrates the daily developer activity analysis pipeline.
#
# This script runs the main Python script to analyze commit activity, classify authors,
# and generate daily statistics for lines added and removed.
#
# Usage:
#   ./run_daily_activity_pipeline.sh [path_to_repo_list] [output_directory]
#
# The script requires a CSV file containing a 'github_url' column as input.
# If no path is provided, it defaults to 'inputs/repositories.csv'.
# The output directory can also be specified. If not, it defaults to 'results/daily_activity'.

set -e

# --- Configuration ---
# The input file containing a list of repository URLs.
# It can be overridden by providing a command-line argument.
INPUT_REPOS_CSV="${1:-inputs/repositories.csv}"

# Base directory for all outputs. Can be overridden by the second argument.
OUTPUT_DIR="${2:-results/daily_activity}"

# Pattern files for classifying commits.
AI_PATTERNS="config/ai_authors.csv"
BOT_PATTERNS="config/bots.csv"

# Analysis parameters.
START_DATE="2021-01-01"
END_DATE="2024-07-01"
COMPARISON_DATE="2023-01-01" # A key date for before/after analysis, e.g., a tool's release.
MAX_WORKERS=8 # Number of repositories to process in parallel.

# --- Argument Validation ---
if [ ! -f "$INPUT_REPOS_CSV" ]; then
    echo "Error: Input file not found at '$INPUT_REPOS_CSV'"
    echo "Usage: $0 [path_to_repo_list] [output_directory]"
    exit 1
fi

# --- Pipeline Execution ---
echo "Starting Daily Activity Analysis Pipeline..."
echo "Input repositories: $INPUT_REPOS_CSV"
echo "Output directory:   $OUTPUT_DIR"
echo "-------------------------------------------"

# Ensure the output directory exists
mkdir -p "$OUTPUT_DIR"

# Run the main analysis script
python3 productivity/run_daily_activity_analysis.py \
    "$INPUT_REPOS_CSV" \
    "$OUTPUT_DIR" \
    --ai-patterns "$AI_PATTERNS" \
    --bot-patterns "$BOT_PATTERNS" \
    --start-date "$START_DATE" \
    --end-date "$END_DATE" \
    --comparison-date "$COMPARISON_DATE" \
    --max-workers "$MAX_WORKERS" \
    --main-branch-only

echo "-------------------------------------------"
echo "✅ Daily Activity Analysis Pipeline finished successfully."
echo "Results are in '$OUTPUT_DIR'."
