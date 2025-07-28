import pytest
import os
import shutil
import csv
from datetime import datetime, timedelta
import pytz
from collections import defaultdict

from tests.util.git_builder import GitRepoBuilder
from aie.analysis.productivity.analyzer import GitProductivityAnalyzer
from aie.git.repository import GitRepository

# --- Test Configuration ---

# Define authors and categories for clarity and consistency
AI_AGENT = "AI-Agent <ai@example.com>"
ALICE = "Alice <human@example.com>"
BOB = "Bob <human@example.com>"
CAROL = "Carol <human@example.com>"
LINT_BOT = "LintBot <bot@example.com>"

START_DATE = datetime(2025, 1, 1, tzinfo=pytz.UTC)
END_DATE = datetime(2025, 2, 28, tzinfo=pytz.UTC)
CHURN_WINDOW = 14  # All attribution tests will use a 14-day window for simplicity

# --- Fixtures ---

@pytest.fixture(scope="session")
def attribution_sandbox(request):
    """
    A session-scoped fixture that builds the attribution sandbox repo and a
    corresponding commit classification CSV file.
    
    Yields:
        A tuple containing the path to the repo and the path to the CSV file.
    """
    base_path = request.config.getoption("--test-repo-path")
    repo_path = os.path.abspath(
        os.path.join(base_path, "attribution_sandbox_repo")
    ) if base_path else os.path.abspath("tests/attribution_sandbox_repo")

    if os.path.exists(repo_path):
        shutil.rmtree(repo_path)

    builder = GitRepoBuilder(repo_path)
    
    # Use unique commit messages to map to commit hashes later
    commit_map = {}

    def commit(file_name, content, author, date, msg_key, category):
        """Helper to make a commit and store its message key for later hash lookup."""
        message = f"[{msg_key}] {file_name}"
        builder.make_commit(file_name, content, author, date, message)
        commit_map[msg_key] = {"category": category}

    def delete(file_name, author, date, msg_key, category):
        """Helper to delete a file and commit."""
        message = f"[{msg_key}] delete {file_name}"
        builder.delete_file_and_commit(file_name, author, date, message)
        commit_map[msg_key] = {"category": category}

    # --- Build Repo History based on churn-attribution-testing-plan.md ---

    # 1. case_human_deletes_ai.txt
    commit("case_human_deletes_ai.txt", "ai_feature_code", AI_AGENT, START_DATE + timedelta(days=2), "hda_1", "ai")
    delete("case_human_deletes_ai.txt", ALICE, START_DATE + timedelta(days=7), "hda_2", "human")

    # 2. case_ai_deletes_human.txt
    commit("case_ai_deletes_human.txt", "manual_implementation", ALICE, START_DATE + timedelta(days=3), "adh_1", "human")
    delete("case_ai_deletes_human.txt", AI_AGENT, START_DATE + timedelta(days=8), "adh_2", "ai")

    # 3. case_bot_deletes_human.txt
    commit("case_bot_deletes_human.txt", "code_to_be_linted", ALICE, START_DATE + timedelta(days=4), "bdh_1", "human")
    delete("case_bot_deletes_human.txt", LINT_BOT, START_DATE + timedelta(days=5), "bdh_2", "bot")

    # 4. case_ai_stable_code.txt
    commit("case_ai_stable_code.txt", "stable_ai_code", AI_AGENT, START_DATE + timedelta(days=1), "asc_1", "ai")
    commit("unrelated_file.txt", "foo", ALICE, START_DATE + timedelta(days=30), "asc_2", "human")

    # 5. case_mixed_authorship_stability.txt
    commit("case_mixed_authorship_stability.txt", "stable_line_from_ai", AI_AGENT, START_DATE + timedelta(days=5), "mas_1", "ai")
    commit("case_mixed_authorship_stability.txt", "stable_line_from_ai\nstable_line_from_human", ALICE, START_DATE + timedelta(days=6), "mas_2", "human")

    # 6. edge_case_self_churn.txt
    commit("edge_case_self_churn.txt", "mistake", ALICE, START_DATE + timedelta(days=1), "esc_1", "human")
    delete("edge_case_self_churn.txt", ALICE, START_DATE + timedelta(days=3), "esc_2", "human")

    # 7. edge_case_multi_author_churn.txt
    commit("edge_case_multi_author_churn.txt", "shared_line", ALICE, START_DATE + timedelta(days=2), "mac_1", "human")
    delete("edge_case_multi_author_churn.txt", BOB, START_DATE + timedelta(days=6), "mac_2", "human")
    commit("edge_case_multi_author_churn.txt", "shared_line", AI_AGENT, START_DATE + timedelta(days=10), "mac_3", "ai")
    delete("edge_case_multi_author_churn.txt", CAROL, START_DATE + timedelta(days=12), "mac_4", "human")

    # --- Generate the classifications CSV ---
    repo = GitRepository(repo_path)
    log = repo.get_commit_info(all_branches=True, include_merges=False)
    
    csv_path = os.path.join(repo_path, "commit_classifications.csv")
    with open(csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["commit_hash", "category"])
        for commit_data in log:
            msg = commit_data["message"]
            key = msg.split("]")[0][1:]
            if key in commit_map:
                writer.writerow([commit_data["hash"], commit_map[key]["category"]])

    yield repo_path, csv_path

    if not request.config.getoption("--keep-test-repo"):
        shutil.rmtree(repo_path)


@pytest.fixture(scope="session")
def analyzed_attribution_data(attribution_sandbox):
    """
    A session-scoped fixture that runs the productivity analyzer on the
    attribution sandbox repo and returns the metrics, keyed for easy access.
    """
    repo_path, csv_path = attribution_sandbox
    repo = GitRepository(repo_path)
    analyzer = GitProductivityAnalyzer(
        repo,
        categories_csv=csv_path,
        churn_thresholds_days=[CHURN_WINDOW]
    )
    metrics = analyzer.analyze_repository(
        start_date=START_DATE,
        end_date=END_DATE,
        main_branch_only=True
    )
    
    # Key metrics by (author, category) for easy lookup in tests
    return {(m.author, m.category): m for m in metrics}


# --- Test Cases ---

def test_human_deletes_ai(analyzed_attribution_data):
    """Verify churn is attributed to AI when a human deletes AI's code."""
    ai_metrics = analyzed_attribution_data[(AI_AGENT, "ai")].churn_metrics[CHURN_WINDOW]
    human_metrics = analyzed_attribution_data[(ALICE, "human")].churn_metrics[CHURN_WINDOW]

    assert ai_metrics.lines_churned == 1
    assert human_metrics.lines_churned == 0
    assert human_metrics.lines_deleted == 1

def test_ai_deletes_human(analyzed_attribution_data):
    """Verify churn is attributed to Human when AI deletes Human's code."""
    human_metrics = analyzed_attribution_data[(ALICE, "human")].churn_metrics[CHURN_WINDOW]
    ai_metrics = analyzed_attribution_data[(AI_AGENT, "ai")].churn_metrics[CHURN_WINDOW]

    assert human_metrics.lines_churned >= 1 # >= because Alice is in other tests
    assert ai_metrics.lines_churned == 0
    assert ai_metrics.lines_deleted == 1

def test_bot_deletes_human(analyzed_attribution_data):
    """Verify churn is attributed to Human when a Bot deletes Human's code."""
    human_metrics = analyzed_attribution_data[(ALICE, "human")].churn_metrics[CHURN_WINDOW]
    bot_metrics = analyzed_attribution_data[(LINT_BOT, "bot")].churn_metrics[CHURN_WINDOW]

    assert human_metrics.lines_churned >= 1
    assert bot_metrics.lines_churned == 0
    assert bot_metrics.lines_deleted == 1

def test_ai_stable_code(analyzed_attribution_data):
    """Verify stability is correctly attributed to the original AI author."""
    ai_metrics = analyzed_attribution_data[(AI_AGENT, "ai")].churn_metrics[CHURN_WINDOW]
    assert ai_metrics.lines_stable >= 1

def test_mixed_authorship_stability(analyzed_attribution_data):
    """Verify stability is attributed to both authors in a mixed-author file."""
    ai_metrics = analyzed_attribution_data[(AI_AGENT, "ai")].churn_metrics[CHURN_WINDOW]
    human_metrics = analyzed_attribution_data[(ALICE, "human")].churn_metrics[CHURN_WINDOW]

    assert ai_metrics.lines_stable >= 1
    assert human_metrics.lines_stable >= 1

def test_self_churn(analyzed_attribution_data):
    """Verify that churn is still correctly attributed in the simple self-churn case."""
    human_metrics = analyzed_attribution_data[(ALICE, "human")].churn_metrics[CHURN_WINDOW]
    assert human_metrics.lines_churned >= 1

def test_multi_author_churn(analyzed_attribution_data):
    """Verify churn is attributed correctly in a multi-step, multi-author scenario."""
    alice_metrics = analyzed_attribution_data[(ALICE, "human")].churn_metrics[CHURN_WINDOW]
    ai_metrics = analyzed_attribution_data[(AI_AGENT, "ai")].churn_metrics[CHURN_WINDOW]
    bob_metrics = analyzed_attribution_data[(BOB, "human")].churn_metrics[CHURN_WINDOW]
    carol_metrics = analyzed_attribution_data[(CAROL, "human")].churn_metrics[CHURN_WINDOW]

    # Alice's line was deleted by Bob within the window
    assert alice_metrics.lines_churned >= 1
    # AI's line was deleted by Carol within the window
    assert ai_metrics.lines_churned >= 1
    
    # Bob and Carol only deleted lines, they should have no churn attributed to them.
    assert bob_metrics.lines_churned == 0
    assert carol_metrics.lines_churned == 0
