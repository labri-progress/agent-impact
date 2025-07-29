#!/bin/bash

# ==============================================================================
# Test Suite Runner
#
# Executes the project's test suite using pytest.
#
# Usage:
#   ./run_tests.sh
#   ./run_tests.sh -v tests/test_churn_calculation.py
#   ./run_tests.sh -k "simple_churn"
# ==============================================================================

set -e
set -o pipefail

# --- Environment Check ---
if ! command -v pytest &> /dev/null; then
  echo "Error: pytest not found. Did you activate the virtual environment?"
  exit 1
fi

echo "Running tests from project root: $(pwd)"
echo "---"

# --- Run Tests ---
python3 -m pytest --cache-clear tests "$@"
