import pytest
import os
import shutil
import tempfile
from tests.legacy.legacy_scenario_parser import ScenarioParser
from tests.legacy.daily_activity_harness import run_daily_activity_test_scenario

# --- Test Setup ---

# Define the path to the scenario files, relative to this test file.
SCENARIO_DIR = os.path.join(os.path.dirname(__file__), "daily_activity_scenarios")

# Create a parser instance and load all scenarios.
# This is done once when pytest collects the tests.
parser = ScenarioParser()
all_scenarios = parser.load_daily_activity_scenarios(SCENARIO_DIR)

@pytest.fixture
def temp_repo_path():
    """Creates a temporary directory for a test repo and cleans it up afterward."""
    path = tempfile.mkdtemp()
    yield path
    shutil.rmtree(path)

# --- Dynamic Test Generation ---

@pytest.mark.parametrize(
    "scenario",
    all_scenarios,
    ids=[s.name for s in all_scenarios]  # Use scenario names from files for clear test IDs
)
def test_daily_activity_from_file(scenario, temp_repo_path):
    """
    This single test function is parameterized by every scenario file found
    in the daily_activity_scenarios directory. It calls the test harness to execute
    the test defined in the loaded scenario.
    """
    run_daily_activity_test_scenario(scenario, temp_repo_path)
