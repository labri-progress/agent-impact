# tests/test_churn_attribution.py
import pytest
import os
import shutil
import re

from tests.util.scenario_parser import ScenarioParser
from tests.util.attribution_harness import run_attribution_test_scenario
from tests.util.attribution_types import AttributionScenario

# --- Constants ---
SCENARIO_DIR = os.path.join(os.path.dirname(__file__), "attribution_scenarios")
# A base directory for generated test repos to avoid cluttering the project root
TEST_REPO_BASE_DIR = os.path.abspath("tests/generated_repos/attribution")

# --- Test Setup: Load Scenarios ---
parser = ScenarioParser()
scenarios = parser.load_attribution_scenarios(SCENARIO_DIR)
if not scenarios:
    raise ImportError(f"No attribution scenarios found in {SCENARIO_DIR}. Check the path and scenario files.")

# Sanitize scenario names to be valid pytest IDs
scenario_ids = [
    re.sub(r'[^a-zA-Z0-9_-]', '_', s.name.lower()) for s in scenarios
]

# --- Fixtures ---

@pytest.fixture(scope="function")
def test_repo_path(request):
    """
    Creates a unique, temporary directory for a test repo for each scenario.
    The directory is created under tests/generated_repos/attribution/ and named
    after the test function, ensuring isolation.
    """
    # Use the sanitized scenario name (from the test ID) for the directory
    repo_path = os.path.join(TEST_REPO_BASE_DIR, request.node.name)
    
    if os.path.exists(repo_path):
        shutil.rmtree(repo_path)
    os.makedirs(repo_path, exist_ok=True)
    
    yield repo_path
    
    # Use a command-line flag to optionally keep the repo for debugging
    if not request.config.getoption("--keep-test-repo", default=False):
        shutil.rmtree(repo_path)

# --- Test Cases ---

@pytest.mark.parametrize("scenario", scenarios, ids=scenario_ids)
def test_attribution_scenarios(scenario: AttributionScenario, test_repo_path: str):
    """
    Runs a single attribution test scenario.
    
    This test is parameterized to run for every scenario loaded from the
    `attribution_scenarios` directory. The `test_repo_path` fixture provides a
    clean, isolated directory for each test run.
    """
    __tracebackhide__ = True  # Hide this function from pytest's traceback
    run_attribution_test_scenario(scenario, test_repo_path)