# tests/test_churn_calculation.py
import pytest
import os
import shutil
import tempfile

from tests.util.scenario_parser import ScenarioParser
from tests.harnesses.churn import ChurnHarness

# --- Test Setup ---
SCENARIO_DIR = os.path.join(os.path.dirname(__file__), "churn_scenarios")
parser = ScenarioParser()
all_scenarios, scenario_ids = parser.load_scenarios(SCENARIO_DIR)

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
    ids=scenario_ids
)
def test_churn_from_file(scenario, temp_repo_path):
    """
    This single test function is parameterized by every scenario file found
    in the churn_scenarios directory. It uses the ChurnHarness to execute
    the test defined in the loaded scenario.
    """
    harness = ChurnHarness(scenario, temp_repo_path)
    harness.run_test()
