#!/bin/bash

# ==============================================================================
# Refactoring Verification Script for productivity.py
#
# This script runs both the legacy and the refactored versions of the
# productivity analysis script and compares their outputs to ensure
# that the refactoring did not change the final results.
#
# Usage:
#   ./verify_refactoring.sh <path_to_repo> <output_directory>
#
# Arguments:
#   - <path_to_repo>: The absolute path to a local Git repository for analysis.
#   - <output_directory>: The base directory where all verification
#     results and logs will be stored.
# ==============================================================================

set -e
set -o pipefail

# --- Argument Validation ---
if [ "$#" -ne 3 ]; then
    echo "Usage: $0 <path_to_repo> <output_directory> <categorized_commit_csv>"
    exit 1
fi

# --- Configuration from Arguments ---
REPO_PATH="$1"
OUTPUT_DIR="$2"
CAT_CSV="$3"

# --- Environment Setup ---
# Get the absolute path of the directory where this script is located
SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
# The 'code' directory is the parent of the script's directory
CODE_ROOT=$( dirname -- "$SCRIPT_DIR" )
# The project root is the parent of the 'code' directory
PROJECT_ROOT=$( dirname -- "$CODE_ROOT" )

# --- Pre-flight Checks ---
if [ ! -d "$REPO_PATH" ] || [ ! -d "$REPO_PATH/.git" ]; then
    echo "Error: Invalid repository path provided: '$REPO_PATH'"
    exit 1
fi

# --- Derived Paths ---
LEGACY_SCRIPT_PATH="$SCRIPT_DIR/legacy/productivity.py"
REFACTORED_SCRIPT_PATH="$SCRIPT_DIR/productivity.py"

LEGACY_OUTPUT_DIR="$OUTPUT_DIR/legacy_output"
REFACTORED_OUTPUT_DIR="$OUTPUT_DIR/refactored_output"

LEGACY_CSV="$LEGACY_OUTPUT_DIR/productivity.csv"
LEGACY_JSON="$LEGACY_OUTPUT_DIR/productivity.json"
LEGACY_LOG="$LEGACY_OUTPUT_DIR/run.log"

REFACTORED_CSV="$REFACTORED_OUTPUT_DIR/productivity.csv"
REFACTORED_JSON="$REFACTORED_OUTPUT_DIR/productivity.json"
REFACTORED_LOG="$REFACTORED_OUTPUT_DIR/run.log"

# --- Hardcoded Script Arguments for Consistent Runs ---
# Using a fixed date range and parameters for a deterministic comparison.
START_DATE="2025-01-01"
END_DATE="2025-07-31"
PERIOD_DAYS=30
CHURN_DAYS=14

# --- Setup ---
echo
echo "Setting up output directories in '$OUTPUT_DIR'..."
mkdir -p "$LEGACY_OUTPUT_DIR"
mkdir -p "$REFACTORED_OUTPUT_DIR"
echo "Setup complete."
echo

# --- Pipeline Execution ---


echo "===== RUNNING REFACTORED SCRIPT ====="
echo "Script: $REFACTORED_SCRIPT_PATH"
echo "Setting PYTHONPATH for refactored script: $CODE_ROOT"
# The refactored script needs the 'code' dir in PYTHONPATH to handle 'from aie...'
PYTHONPATH="$CODE_ROOT" python3 "$REFACTORED_SCRIPT_PATH" "$REPO_PATH" \
    --start-date "$START_DATE" \
    --end-date "$END_DATE" \
    --period-days "$PERIOD_DAYS" \
    --churn-days "$CHURN_DAYS" \
    --output-csv "$REFACTORED_CSV" \
    --categories-csv "$CAT_CSV" \
    --main-branch-only \
    --output-json "$REFACTORED_JSON" > "$REFACTORED_LOG" 2>&1
echo "Refactored run complete. Log available at: $REFACTORED_LOG"
echo


echo "===== RUNNING LEGACY SCRIPT ====="
echo "Script: $LEGACY_SCRIPT_PATH"
echo "Setting PYTHONPATH for legacy script: $PROJECT_ROOT"
# The legacy script needs the project root in PYTHONPATH to handle 'from code.aie...'
PYTHONPATH="$PROJECT_ROOT" python3 "$LEGACY_SCRIPT_PATH" "$REPO_PATH" \
    --start-date "$START_DATE" \
    --end-date "$END_DATE" \
    --period-days "$PERIOD_DAYS" \
    --churn-days "$CHURN_DAYS" \
    --output-csv "$LEGACY_CSV" \
    --categories-csv "$CAT_CSV" \
    --output-json "$LEGACY_JSON" > "$LEGACY_LOG" 2>&1
echo "Legacy run complete. Log available at: $LEGACY_LOG"
echo

# --- Verification ---
echo "===== VERIFYING OUTPUTS ====="
verification_passed=true

# Compare CSV files
echo -n "Comparing CSV files... "
if diff -q "$LEGACY_CSV" "$REFACTORED_CSV" >/dev/null; then
    echo "✅ PASS: CSV outputs are identical."
else
    echo "❌ FAIL: CSV outputs differ."
    verification_passed=false
    # On failure, show the detailed diff
    diff --color=always "$LEGACY_CSV" "$REFACTORED_CSV" || true
fi

# Compare JSON files
echo -n "Comparing JSON files... "
if diff -q "$LEGACY_JSON" "$REFACTORED_JSON" >/dev/null; then
    echo "✅ PASS: JSON outputs are identical."
else
    echo "❌ FAIL: JSON outputs differ."
    verification_passed=false
    # On failure, show the detailed diff
    diff --color=always "$LEGACY_JSON" "$REFACTORED_JSON" || true
fi
echo

# --- Final Result ---
if [ "$verification_passed" = true ]; then
    echo "🎉 ✅ 🎉 Verification Successful! The refactoring produced identical results."
    exit 0
else
    echo "🔥 ❌ 🔥 Verification Failed! The outputs do not match. Check logs and diffs above."
    exit 1
fi
