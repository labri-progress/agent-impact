import pytest
import shutil
import tempfile
from typing import List, Dict, Tuple

from tests.util.churn_types import (
    ChurnScenario,
    Commit,
    FileChange,
    ALICE,
    BOB,
)
from tests.util.churn_harness import run_churn_test_scenario

# A concise way to define a commit's action on a single file
# (content, commit_message, days_offset)
SimpleCommitAction = Tuple[str, str, int]


def create_single_file_scenario(
    name: str,
    description: str,
    file_name: str,
    actions: List[SimpleCommitAction],
    expected_metrics: Dict[int, Tuple[int, int]],
    author: str = ALICE,
) -> ChurnScenario:
    """Builds a full ChurnScenario for the common case of evolving one file."""
    history = []
    for content, message, days_offset in actions:
        commit = Commit(
            message=message,
            days_offset=days_offset,
            changes=[FileChange(file_name, content)],
            author=author,
        )
        history.append(commit)
    # Wrap the metrics in the per-file structure
    return ChurnScenario(name, description, history, {file_name: expected_metrics})


@pytest.fixture
def temp_repo_path():
    """Creates a temporary directory for a test repo and cleans it up afterward."""
    path = tempfile.mkdtemp()
    yield path
    shutil.rmtree(path)


def test_simple_churn(temp_repo_path):
    """A line added and quickly deleted is counted as churn."""
    scenario = create_single_file_scenario(
        name="Simple Churn",
        description="A line is added and deleted within the 7-day window.",
        file_name="case_simple_churn.txt",
        actions=[
            ("short_lived_line", "feat: add line", 1),
            ("", "fix: remove line", 5),
        ],
        expected_metrics={7: (1, 0), 14: (1, 0)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_simple_stability(temp_repo_path):
    """A line that is never deleted is counted as stable."""
    scenario = create_single_file_scenario(
        name="Simple Stability",
        description="A line is added and remains for the entire analysis period.",
        file_name="case_simple_stability.txt",
        actions=[("very_stable_line", "feat: add stable line", 1)],
        expected_metrics={7: (0, 1), 14: (0, 1)},
        author=BOB,
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_boundary_churn(temp_repo_path):
    """A line deleted at the exact boundary of a window is churn."""
    scenario = create_single_file_scenario(
        name="Boundary Churn",
        description="A line is deleted on day 14, making it churn for the 14-day window.",
        file_name="case_boundary_churn.txt",
        actions=[
            ("churn_at_boundary", "feat: add boundary line", 0),
            ("", "fix: remove boundary line", 14),
        ],
        expected_metrics={7: (0, 1), 14: (1, 0)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_multiple_churn_events(temp_repo_path):
    """Tests a file with multiple lines that churn at different times."""
    scenario = create_single_file_scenario(
        name="Multiple Churn Events",
        description="Three lines are added, two are deleted at different times.",
        file_name="case_multiple_churn_events.txt",
        actions=[
            ("line_a\nline_b\nline_c", "feat: add 3 lines", 1),
            ("line_b\nline_c", "refactor: remove line_a", 5), # line_a churns in 7d window
            ("line_b", "refactor: remove line_c", 9),      # line_c churns in 14d window
        ],
        expected_metrics={7: (1, 2), 14: (2, 1)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_interleaved_changes(temp_repo_path):
    """Tests churn when new lines are added between existing ones."""
    scenario = create_single_file_scenario(
        name="Interleaved Changes",
        description="A line is added, then another, then the first is removed.",
        file_name="case_interleaved_changes.py",
        actions=[
            ('print("one")', "feat: add one", 2),
            ('print("one")\nprint("two")', "feat: add two", 4),
            ('print("two")', "fix: remove one", 7),
        ],
        expected_metrics={7: (1, 1), 14: (1, 1)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_identical_lines_churn(temp_repo_path):
    """Tests that the correct identical line is marked as churned."""
    scenario = create_single_file_scenario(
        name="Identical Lines Churn",
        description="When two identical lines exist, deleting one should not affect the other.",
        file_name="edge_case_identical_lines.py",
        actions=[
            ("def fn():\n    return 0", "feat: add func", 3),
            ("def fn():\n    return 0\n\ndef fn2():\n    return 0", "feat: add second func", 4),
            ("def fn():\n\ndef fn2():\n    return 0", "refactor: remove first return", 8),
        ],
        expected_metrics={7: (1, 3), 14: (1, 3)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_re_add_line(temp_repo_path):
    """Tests that a re-added line is treated as a new line."""
    scenario = create_single_file_scenario(
        name="Re-adding a Line",
        description="A line is added, deleted (churn), and then added again (stable).",
        file_name="edge_case_re_add.txt",
        actions=[
            ("recycled_line", "feat: add line", 1),
            ("", "fix: remove line", 4),
            ("recycled_line", "feat: add line back", 19),
        ],
        expected_metrics={7: (1, 1), 14: (1, 1)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_indentation_change_is_new_line(temp_repo_path):
    """Tests that changing a line's indentation marks it as a new line."""
    scenario = create_single_file_scenario(
        name="Indentation Change",
        description="A change in indentation should be treated as a deletion and an addition.",
        file_name="edge_case_indentation.py",
        actions=[
            ("  indented_line", "feat: add indented", 0),
            ("  indented_line\n    indented_line", "feat: add more indented", 2),
            ("    indented_line", "fix: remove less indented", 7),
        ],
        expected_metrics={7: (1, 1), 14: (1, 1)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_modification_is_churn_and_stable(temp_repo_path):
    """Tests that modifying a line counts as churn for the old line and stable for the new."""
    scenario = create_single_file_scenario(
        name="Line Modification",
        description="A line modification is a deletion and an addition.",
        file_name="edge_case_modification.txt",
        actions=[
            ("original_line", "feat: add original", 0),
            ("modified_line", "fix: modify line", 3),
        ],
        expected_metrics={7: (1, 1), 14: (1, 1)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_cross_author_churn(temp_repo_path):
    """Tests that churn is detected regardless of author."""
    scenario = ChurnScenario(
        name="Cross-Author Churn",
        description="Alice adds a line, and Bob deletes it. It should count as churn.",
        history=[
            Commit(
                message="feat(alice): add line",
                days_offset=0,
                author=ALICE,
                changes=[FileChange("case_cross_author_churn.txt", "line_added_by_alice")],
            ),
            Commit(
                message="fix(bob): remove alice's line",
                days_offset=5,
                author=BOB,
                changes=[FileChange("case_cross_author_churn.txt", "")],
            ),
        ],
        expected_metrics={"case_cross_author_churn.txt": {7: (1, 0), 14: (1, 0)}},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_no_changes_in_commit(temp_repo_path):
    """Tests that a file is not affected by commits that don't touch it."""
    scenario = ChurnScenario(
        name="No Changes to File",
        description="A file should remain stable if a commit does not modify it.",
        history=[
            Commit(
                message="feat: add content",
                days_offset=0,
                author=ALICE,
                changes=[FileChange("edge_case_no_changes.txt", "content")],
            ),
            Commit(
                message="feat: unrelated change",
                days_offset=4,
                author=BOB,
                changes=[FileChange("another_file.txt", "other stuff")],
            ),
        ],
        expected_metrics={"edge_case_no_changes.txt": {7: (0, 1), 14: (0, 1)}},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_empty_and_whitespace_file(temp_repo_path):
    """Tests that a file with only whitespace produces no churn metrics."""
    scenario = create_single_file_scenario(
        name="Empty and Whitespace File",
        description="Files with no countable lines should result in zero metrics.",
        file_name="edge_case_empty_and_whitespace.txt",
        actions=[("\n\n    \t\n", "feat: add empty lines", 0)],
        expected_metrics={7: (0, 0), 14: (0, 0)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_boundary_stability(temp_repo_path):
    """A line deleted just after a boundary is stable for that boundary."""
    scenario = create_single_file_scenario(
        name="Boundary Stability",
        description="A line deleted on day 15 is stable for the 14-day window.",
        file_name="case_boundary_stability.txt",
        actions=[
            ("stable_at_boundary", "feat: add boundary stable line", 0),
            ("", "fix: remove boundary stable line", 15),
        ],
        expected_metrics={7: (0, 1), 14: (0, 1)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_rapid_re_add_is_churn(temp_repo_path):
    """Tests that re-adding a line twice in rapid succession counts as two churn events."""
    scenario = create_single_file_scenario(
        name="Rapid Re-add Churn",
        description="A line is added and removed twice, resulting in two churned lines.",
        file_name="case_churn_and_re_add.txt",
        actions=[
            ("a", "feat: add a", 1),
            ("", "fix: remove a", 2),
            ("a", "feat: add a back", 3),
            ("", "fix: remove a again", 4),
        ],
        expected_metrics={7: (2, 0), 14: (2, 0)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_rapid_modification_chain(temp_repo_path):
    """Tests a quick series of modifications to the same line."""
    scenario = create_single_file_scenario(
        name="Rapid Modification Chain",
        description="v1 -> v2 -> v3. v1 and v2 are churned, v3 is stable.",
        file_name="case_modification_rapid.txt",
        actions=[
            ("v1", "feat: add v1", 0),
            ("v2", "fix: modify to v2", 2),
            ("v3", "fix: modify to v3", 4),
        ],
        expected_metrics={7: (2, 1), 14: (2, 1)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_undo_a_change(temp_repo_path):
    """Tests undoing a change by reverting to a previous version of a line."""
    scenario = create_single_file_scenario(
        name="Undo a Change",
        description="v1 -> v2 -> v1. The first v1 and v2 are churn. The final v1 is stable.",
        file_name="case_undo_change.txt",
        actions=[
            ("v1", "feat: add v1", 1),
            ("v2", "feat: modify to v2", 5),
            ("v1", "feat: revert to v1", 10),
        ],
        expected_metrics={7: (2, 1), 14: (2, 1)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_file_rename(temp_repo_path):
    """Tests file rename, which is a deletion and an addition."""
    scenario = ChurnScenario(
        name="File Rename",
        description="Renaming a file should count the line in the old file as churned and the new one as stable.",
        history=[
            Commit(
                message="feat: add line to be renamed",
                days_offset=2,
                changes=[FileChange("old_name.txt", "line in old file")],
            ),
            Commit(
                message="refactor: rename file",
                days_offset=10,
                changes=[
                    FileChange("old_name.txt", ""),
                    FileChange("new_name.txt", "line in old file"),
                ],
            ),
        ],
        expected_metrics={
            "old_name.txt": {7: (0, 1), 14: (1, 0)},
            "new_name.txt": {7: (0, 1), 14: (0, 1)},
        },
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_delete_middle_identical_line(temp_repo_path):
    """Tests deleting one of three identical lines."""
    scenario = create_single_file_scenario(
        name="Delete Middle Identical Line",
        description="Deleting the middle of 3 identical lines should count 1 churn, 2 stable.",
        file_name="case_delete_middle_identical.txt",
        actions=[
            ("line\nline\nline", "feat: add three identical lines", 1),
            ("line\nline", "fix: remove middle line", 5),
        ],
        expected_metrics={7: (1, 2), 14: (1, 2)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_swap_distinct_lines(temp_repo_path):
    """Tests that swapping two lines counts as two churned and two new stable lines."""
    scenario = create_single_file_scenario(
        name="Swap Distinct Lines",
        description="Swapping line_A and line_B is two deletions and two additions.",
        file_name="case_swap_lines.txt",
        actions=[
            ("line_A\nline_B", "feat: add A and B", 2),
            ("line_B\nline_A", "refactor: swap A and B", 6),
        ],
        expected_metrics={7: (2, 2), 14: (2, 2)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)


def test_delete_first_add_last(temp_repo_path):
    """Tests positional changes with identical lines."""
    scenario = create_single_file_scenario(
        name="Delete First, Add Last",
        description="Deleting a line from the top and adding an identical one to the bottom.",
        file_name="case_delete_first_add_last.txt",
        actions=[
            ("line\nline", "feat: add two lines", 3),
            ("line", "fix: remove first line", 7),
            ("line\nline", "feat: add line at the end", 11),
        ],
        expected_metrics={7: (1, 2), 14: (1, 2)},
    )
    run_churn_test_scenario(scenario, temp_repo_path)