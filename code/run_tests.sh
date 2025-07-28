#!/bin/bash

# ==============================================================================
# Test Suite Runner
#
# This script executes the project's test suite using pytest. It handles
# setting up the correct PYTHONPATH so that tests can be run from anywhere.
#
# All arguments passed to this script are forwarded directly to pytest.
#
# Usage:
#   ./run_tests.sh
#   ./run_tests.sh -v tests/test_churn_calculation.py
#   ./run_tests.sh -k "simple_churn"
#   ./run_tests.sh --test-repo-path /tmp/my_test_dir
#   ./run_tests.sh --keep-test-repo
# ==============================================================================

set -e
set -o pipefail

# --- Environment Setup ---
# Get the absolute path of the directory where this script is located.
# This script is expected to be in the project root.
PROJECT_ROOT=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )

# Add the project root to the PYTHONPATH. This allows pytest to find the 'aie'
# and 'tests' modules.
export PYTHONPATH="$PROJECT_ROOT"

echo "Running tests with PYTHONPATH=$PYTHONPATH"
echo "---"

# --- Run Tests ---
# Execute pytest, passing all script arguments ($@) to it.
# We explicitly add the 'tests' directory to ensure conftest.py is found.
# --cache-clear is added to prevent stale results from influencing test runs.
python3 -m pytest --cache-clear tests "$@"
