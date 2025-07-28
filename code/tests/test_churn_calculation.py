import pytest
import os
import shutil
from datetime import datetime, timedelta
import pytz
from collections import namedtuple, defaultdict

from tests.util.git_builder import GitRepoBuilder
from aie.analysis.productivity.analyzer import GitProductivityAnalyzer
from aie.git.repository import GitRepository
from aie.analysis.productivity.churn import ChurnAnalyzer

# Define authors for consistency
ALICE = "Alice <alice@example.com>"
BOB = "Bob <bob@example.com>"
START_DATE = datetime(2025, 1, 1, tzinfo=pytz.UTC)
END_DATE = datetime(2025, 2, 28, tzinfo=pytz.UTC)

# A simple structure to hold the expected outcome of a test case
ExpectedMetrics = namedtuple('ExpectedMetrics', ['churned', 'stable'])

# This dictionary maps each test case file to its expected metrics for both
# 7-day and 14-day churn windows.
EXPECTED_RESULTS = {
    "case_simple_churn.txt": {7: ExpectedMetrics(1, 0), 14: ExpectedMetrics(1, 0)},
    "case_simple_stability.txt": {7: ExpectedMetrics(0, 1), 14: ExpectedMetrics(0, 1)},
    "case_boundary_churn.txt": {7: ExpectedMetrics(0, 1), 14: ExpectedMetrics(1, 0)},
    "case_multiple_churn_events.txt": {7: ExpectedMetrics(1, 2), 14: ExpectedMetrics(2, 1)},
    "case_interleaved_changes.py": {7: ExpectedMetrics(1, 1), 14: ExpectedMetrics(1, 1)},
    "edge_case_identical_lines.py": {7: ExpectedMetrics(1, 3), 14: ExpectedMetrics(1, 3)},
    "edge_case_re_add.txt": {7: ExpectedMetrics(1, 1), 14: ExpectedMetrics(1, 1)},
    "edge_case_indentation.py": {7: ExpectedMetrics(1, 1), 14: ExpectedMetrics(1, 1)},
    "edge_case_modification.txt": {7: ExpectedMetrics(1, 1), 14: ExpectedMetrics(1, 1)},
    "case_cross_author_churn.txt": {7: ExpectedMetrics(1, 0), 14: ExpectedMetrics(1, 0)},
    "edge_case_no_changes.txt": {7: ExpectedMetrics(0, 1), 14: ExpectedMetrics(0, 1)},
    "edge_case_empty_and_whitespace.txt": {7: ExpectedMetrics(0, 0), 14: ExpectedMetrics(0, 0)},
    # --- New Test Cases from super-churn-tests.md ---
    "case_boundary_stability.txt": {7: ExpectedMetrics(0, 1), 14: ExpectedMetrics(0, 1)},
    "case_churn_and_re_add.txt": {7: ExpectedMetrics(2, 0), 14: ExpectedMetrics(2, 0)},
    "case_modification_rapid.txt": {7: ExpectedMetrics(2, 1), 14: ExpectedMetrics(2, 1)},
    "case_undo_change.txt": {7: ExpectedMetrics(2, 1), 14: ExpectedMetrics(2, 1)},
    "old_name.txt": {7: ExpectedMetrics(0, 1), 14: ExpectedMetrics(1, 0)},
    "new_name.txt": {7: ExpectedMetrics(0, 1), 14: ExpectedMetrics(0, 1)},
    # --- New Test Cases from positional-churn-tests.md ---
    "case_delete_middle_identical.txt": {7: ExpectedMetrics(1, 2), 14: ExpectedMetrics(1, 2)},
    "case_swap_lines.txt": {7: ExpectedMetrics(2, 2), 14: ExpectedMetrics(2, 2)},
    "case_delete_first_add_last.txt": {7: ExpectedMetrics(1, 2), 14: ExpectedMetrics(1, 2)},
}


@pytest.fixture(scope="session")
def churn_sandbox_repo(request) -> str:
    base_path = request.config.getoption("--test-repo-path")
    repo_path = os.path.abspath(
        os.path.join(base_path, "churn_sandbox_repo")
    ) if base_path else os.path.abspath("tests/churn_sandbox_repo")

    if os.path.exists(repo_path):
        shutil.rmtree(repo_path)

    builder = GitRepoBuilder(repo_path)

    # --- Build Repo History (Existing Cases) ---
    builder.make_commit("case_simple_churn.txt", "short_lived_line",
                        ALICE, START_DATE, "feat: add initial line")
    builder.delete_file_and_commit(
        "case_simple_churn.txt", ALICE, START_DATE + timedelta(days=4), "fix: remove line")

    builder.make_commit("case_simple_stability.txt",
                        "very_stable_line", BOB, START_DATE, "feat: add stable line")

    builder.make_commit("case_boundary_churn.txt", "churn_at_boundary",
                        ALICE, START_DATE, "feat: add boundary line")
    builder.delete_file_and_commit("case_boundary_churn.txt", ALICE,
                                   START_DATE + timedelta(days=14), "fix: remove boundary line")

    builder.make_commit("case_multiple_churn_events.txt", "line_a\nline_b\nline_c",
                        ALICE, START_DATE + timedelta(days=1), "feat: add 3 lines")
    builder.make_commit("case_multiple_churn_events.txt", "line_b\nline_c",
                        ALICE, START_DATE + timedelta(days=5), "refactor: remove line_a")
    builder.make_commit("case_multiple_churn_events.txt", "line_b",
                        ALICE, START_DATE + timedelta(days=9), "refactor: remove line_c")

    builder.make_commit("case_interleaved_changes.py", 'print("one")',
                        ALICE, START_DATE + timedelta(days=2), "feat: add one")
    builder.make_commit("case_interleaved_changes.py", 'print("one")\nprint("two")',
                        ALICE, START_DATE + timedelta(days=4), "feat: add two")
    builder.make_commit("case_interleaved_changes.py", 'print("two")',
                        ALICE, START_DATE + timedelta(days=7), "fix: remove one")

    builder.make_commit("edge_case_identical_lines.py", "def fn():\n    return 0",
                        ALICE, START_DATE + timedelta(days=3), "feat: add func")
    builder.make_commit("edge_case_identical_lines.py", "def fn():\n    return 0\n\ndef fn2():\n    return 0",
                        ALICE, START_DATE + timedelta(days=4), "feat: add second func")
    builder.make_commit("edge_case_identical_lines.py", "def fn():\n\ndef fn2():\n    return 0",
                        ALICE, START_DATE + timedelta(days=8), "refactor: remove first return")

    builder.make_commit("edge_case_re_add.txt", "recycled_line",
                        ALICE, START_DATE + timedelta(days=1), "feat: add line")
    builder.delete_file_and_commit(
        "edge_case_re_add.txt", ALICE, START_DATE + timedelta(days=4), "fix: remove line")
    builder.make_commit("edge_case_re_add.txt", "recycled_line",
                        ALICE, START_DATE + timedelta(days=19), "feat: add line back")

    builder.make_commit("edge_case_indentation.py",
                        "  indented_line", ALICE, START_DATE, "feat: add indented")
    builder.make_commit("edge_case_indentation.py", "  indented_line\n    indented_line",
                        ALICE, START_DATE + timedelta(days=2), "feat: add more indented")
    builder.make_commit("edge_case_indentation.py", "    indented_line",
                        ALICE, START_DATE + timedelta(days=7), "fix: remove less indented")

    builder.make_commit("edge_case_modification.txt",
                        "original_line", ALICE, START_DATE, "feat: add original")
    builder.make_commit("edge_case_modification.txt", "modified_line",
                        ALICE, START_DATE + timedelta(days=3), "fix: modify line")

    builder.make_commit("case_cross_author_churn.txt",
                        "line_added_by_alice", ALICE, START_DATE, "feat(alice): add line")
    builder.delete_file_and_commit("case_cross_author_churn.txt", BOB,
                                   START_DATE + timedelta(days=5), "fix(bob): remove alice's line")

    builder.make_commit("edge_case_no_changes.txt", "content",
                        ALICE, START_DATE, "feat: add content")
    builder.make_commit("another_file.txt", "other stuff", BOB,
                        START_DATE + timedelta(days=4), "feat: unrelated change")

    builder.make_commit("edge_case_empty_and_whitespace.txt",
                        "\n\n    \t\n", ALICE, START_DATE, "feat: add empty lines")

    # --- Build Repo History (New Cases from super-churn-tests.md) ---

    # TC-04: Boundary Stability
    builder.make_commit("case_boundary_stability.txt", "stable_at_boundary",
                        ALICE, START_DATE, "feat: add boundary stable line")
    builder.delete_file_and_commit("case_boundary_stability.txt", ALICE,
                                   START_DATE + timedelta(days=15), "fix: remove boundary stable line")

    # TC-07: Rapid Re-add and Churn
    builder.make_commit("case_churn_and_re_add.txt", "a",
                        ALICE, START_DATE + timedelta(days=1), "feat: add a")
    builder.delete_file_and_commit(
        "case_churn_and_re_add.txt", ALICE, START_DATE + timedelta(days=2), "fix: remove a")
    builder.make_commit("case_churn_and_re_add.txt", "a",
                        ALICE, START_DATE + timedelta(days=3), "feat: add a back")
    builder.delete_file_and_commit(
        "case_churn_and_re_add.txt", ALICE, START_DATE + timedelta(days=4), "fix: remove a again")

    # TC-09: Rapid Modification Chain
    builder.make_commit("case_modification_rapid.txt", "v1",
                        ALICE, START_DATE, "feat: add v1")
    builder.make_commit("case_modification_rapid.txt", "v2",
                        ALICE, START_DATE + timedelta(days=2), "fix: modify to v2")
    builder.make_commit("case_modification_rapid.txt", "v3",
                        ALICE, START_DATE + timedelta(days=4), "fix: modify to v3")

    # TC-10: Undo a Change
    builder.make_commit("case_undo_change.txt", "v1",
                        ALICE, START_DATE + timedelta(days=1), "feat: add v1")
    builder.make_commit("case_undo_change.txt", "v2",
                        ALICE, START_DATE + timedelta(days=5), "feat: modify to v2")
    builder.make_commit("case_undo_change.txt", "v1",
                        ALICE, START_DATE + timedelta(days=10), "feat: revert to v1")

    # TC-16: File Rename
    builder.make_commit("old_name.txt", "line in old file",
                        ALICE, START_DATE + timedelta(days=2), "feat: add line to be renamed")
    # A rename is a deletion of the old path and an addition to the new path
    builder.delete_file_and_commit(
        "old_name.txt", ALICE, START_DATE + timedelta(days=10), "refactor: remove old file")
    builder.make_commit("new_name.txt", "line in old file",
                        ALICE, START_DATE + timedelta(days=10), "refactor: add new file")

    # --- Build Repo History (New Cases from positional-churn-tests.md) ---

    # TC-18: Delete Middle Identical
    builder.make_commit("case_delete_middle_identical.txt", "line\nline\nline",
                        ALICE, START_DATE + timedelta(days=1), "feat: add three identical lines")
    builder.make_commit("case_delete_middle_identical.txt", "line\nline",
                        ALICE, START_DATE + timedelta(days=5), "fix: remove middle line")

    # TC-19: Swap Distinct Lines
    builder.make_commit("case_swap_lines.txt", "line_A\nline_B",
                        ALICE, START_DATE + timedelta(days=2), "feat: add A and B")
    builder.make_commit("case_swap_lines.txt", "line_B\nline_A",
                        ALICE, START_DATE + timedelta(days=6), "refactor: swap A and B")

    # TC-20: Delete First, Add Last
    builder.make_commit("case_delete_first_add_last.txt", "line\nline",
                        ALICE, START_DATE + timedelta(days=3), "feat: add two lines")
    builder.make_commit("case_delete_first_add_last.txt", "line",
                        ALICE, START_DATE + timedelta(days=7), "fix: remove first line")
    builder.make_commit("case_delete_first_add_last.txt", "line\nline",
                        ALICE, START_DATE + timedelta(days=11), "feat: add line at the end")

    yield repo_path

    if not request.config.getoption("--keep-test-repo"):
        shutil.rmtree(repo_path)


@pytest.fixture(scope="session")
def all_line_changes(churn_sandbox_repo: str):
    """Fixture to process the repo and provide all line changes, grouped by file."""
    repo = GitRepository(churn_sandbox_repo)
    # We create a temporary analyzer just to use its diff_processor
    analyzer = GitProductivityAnalyzer(
        repo, categories_csv=None, churn_thresholds_days=[7, 14])

    all_commits = repo.get_commit_info(
        all_branches=True, include_merges=False, start_date=START_DATE, end_date=END_DATE
    )

    changes_by_file = defaultdict(list)
    for commit in all_commits:
        changes = analyzer.diff_processor.process_commit(
            commit, repo, 'default')
        for change in changes:
            changes_by_file[change.file_path].append(change)
    return changes_by_file


#  comprehensive approach with detailed reporting
def test_churn_calculation(all_line_changes):
    """
    Testing: detailed version with structured failure reporting.
    """
    churn_analyzer = ChurnAnalyzer(survival_thresholds_days=[7, 14])

    results = {}
    total_checks = 0
    failed_checks = 0

    for file_path, expected in EXPECTED_RESULTS.items():
        file_specific_changes = all_line_changes.get(file_path, [])
        churn_metrics = churn_analyzer.calculate_churn_metrics(
            changes=file_specific_changes,
            start_date=START_DATE,
            end_date=END_DATE
        )

        results[file_path] = {}

        for window, metrics in expected.items():
            actual_churned = churn_metrics[window].lines_churned
            actual_stable = churn_metrics[window].lines_stable

            churn_passed = actual_churned == metrics.churned
            stable_passed = actual_stable == metrics.stable

            results[file_path][window] = {
                'churn_passed': churn_passed,
                'stable_passed': stable_passed,
                'expected_churned': metrics.churned,
                'actual_churned': actual_churned,
                'expected_stable': metrics.stable,
                'actual_stable': actual_stable
            }

            total_checks += 2  # churn + stable
            if not churn_passed:
                failed_checks += 1
            if not stable_passed:
                failed_checks += 1

            if churn_passed and stable_passed:
                print(f"✓ {file_path} [{window}d] all checks passed")

    # Generate detailed failure report
    if failed_checks > 0:
        failure_report = [
            f"\nTest Summary: {failed_checks}/{total_checks} checks failed\n"]

        for file_path, file_results in results.items():
            file_failures = []
            for window, window_results in file_results.items():
                if not window_results['churn_passed']:
                    file_failures.append(
                        f"    [{window}d] Churn: expected {window_results['expected_churned']}, "
                        f"got {window_results['actual_churned']}"
                    )
                if not window_results['stable_passed']:
                    file_failures.append(
                        f"    [{window}d] Stable: expected {window_results['expected_stable']}, "
                        f"got {window_results['actual_stable']}"
                    )

            if file_failures:
                failure_report.append(f"  {file_path}:")
                failure_report.extend(file_failures)

        pytest.fail("\n".join(failure_report))
