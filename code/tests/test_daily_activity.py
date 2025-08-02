# tests/test_daily_activity.py
import pytest
import os
import shutil
import tempfile

from tests.util.scenario_parser import ScenarioParser
from tests.harnesses.daily_activity import DailyActivityHarness
from tests.util.scenario_types import TestScenario

# --- Constants ---
SCENARIO_DIR = os.path.join(os.path.dirname(__file__), "scenarios/daily_activity")
TEST_REPO_BASE_DIR = os.path.abspath("tests/generated_repos/daily_activity")

# --- Test Setup: Load Scenarios ---
parser = ScenarioParser()
scenarios, scenario_ids = parser.load_scenarios(SCENARIO_DIR)

# --- Fixtures ---
@pytest.fixture(scope="function")
def test_repo_path(request):
    repo_path = os.path.join(TEST_REPO_BASE_DIR, request.node.name)
    if os.path.exists(repo_path):
        shutil.rmtree(repo_path)
    os.makedirs(repo_path, exist_ok=True)
    yield repo_path
    if not request.config.getoption("--keep-test-repo", default=False):
        shutil.rmtree(repo_path)

# --- Test Cases ---
@pytest.mark.parametrize("scenario", scenarios, ids=scenario_ids)
def test_daily_activity_scenarios(scenario: TestScenario, test_repo_path: str):
    """
    Runs a single daily activity test scenario using the new harness.
    """
    harness = DailyActivityHarness(scenario, test_repo_path)
    harness.run_test()
