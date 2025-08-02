# Plan: Expand Daily Activity Tests (Comprehensive)

**Objective:** Enhance the test suite for the `DailyActivityAnalyzer` to include a wide range of simple and complex scenarios covering different author types, branching strategies, and filtering logic.

## 1. Analysis

- The `DailyActivityAnalyzer` relies on a `categories_csv` file to correctly attribute activity to `human`, `ai`, or `bot` authors. It defaults to `human` if a commit is not found in the file.
- The current test harness (`DailyActivityHarness`) hardcodes all commits as `human`, limiting test coverage.
- The existing scenarios do not specify author types, preventing more realistic testing.

## 2. Proposed Scenarios

I will create a series of new scenario files in `tests/daily_activity_scenarios/`.

### Foundational Scenarios

**Scenario `06_ai_author.txt`:**
- **Description:** A single commit is made by an AI author.
- **Commit:** An AI author adds a new file with 2 lines.
- **Metadata:** `author_type: ai`
- **Expectation:** Output shows 2 lines added by an `ai` author.

**Scenario `07_bot_author.txt`:**
- **Description:** A commit is made by a bot, modifying an existing file.
- **History:** A human creates a file, then a bot modifies it.
- **Metadata:** `author_type: bot` for the second commit.
- **Expectation:** Output shows the initial human contribution, followed by the bot's modification on a subsequent day.

### Complex Scenarios

**Scenario `08_mixed_authors_same_day.txt`:**
- **Description:** Three separate commits are made on the same day by a human, an AI, and a bot.
- **Commits:** All on `days_offset: 0`, each adding a new file.
- **Expectation:** The output contains three distinct rows for the same date, one for each author type, with the correct line counts.

**Scenario `09_ai_modifies_human_code.txt`:**
- **Description:** An AI agent modifies code previously created by a human developer.
- **History:** Commit 1 (Human) creates a file. Commit 2 (AI) modifies that same file.
- **Expectation:** Activity is correctly attributed to the human on day 1 and the AI on day 2.

**Scenario `10_activity_on_feature_branch.txt`:**
- **Description:** Commits are made on `main` and a feature branch to test the `main_branch_only` parameter.
- **History:** A commit is made to `main`. A new branch `feature-x` is created. Two more commits (one AI, one human) are made to `feature-x`.
- **Expectations:**
    1.  With `main_branch_only: true`, only the activity from the first commit on `main` is reported.
    2.  With `main_branch_only: false`, activity from all three commits across both branches is reported.

**Scenario `11_commit_and_file_filtering.txt`:**
- **Description:** Tests the `CommitFilter` and `FileFilter` logic.
- **History:**
    - Commit 1 (Human): Adds `script.py` and `logo.png`.
    - Commit 2 (Bot): A commit with a message like "Merge pull request..." that modifies `script.py`.
    - Commit 3 (AI): Adds a new feature.
- **Expectation:**
    - Activity from Commit 1 only includes lines from `script.py`.
    - Commit 2 is ignored entirely due to its message.
    - Activity from Commit 3 is fully included.

**Scenario `12_complex_daily_aggregation.txt`:**
- **Description:** Multiple commits from the same author type on the same day, mixed with other authors.
- **History (all on `days_offset: 0`):**
    - Human: Makes two separate commits modifying two different files.
    - AI: Makes one commit adding a new file.
    - Bot: Makes one commit deleting a file.
- **Expectation:** The final output for that single day has exactly three rows (one for each author type), with the lines added/removed correctly aggregated from all their respective commits.

## 3. Harness Modification

The `DailyActivityHarness` is the key to enabling these tests.

- **File to Modify:** `tests/harnesses/daily_activity.py`
- **Change:**
    - The `run_analysis` method will be updated. Instead of creating a dummy classification file that marks all commits as `human`, it will now build an accurate one.
    - The process:
        1. Get the full commit log from the generated test repo.
        2. Create a mapping from commit *message* to the `author_type` specified in the scenario's `CommitSpec.metadata`.
        3. Iterate through the real commit log. For each commit, use its message to look up the correct `author_type` from the map.
        4. Write the `(commit_hash, author_type)` pair to the `classifications.csv`.
    - This ensures the `DailyActivityAnalyzer` receives the correct author types as defined in each test scenario.

## 4. Validation

- After implementing the harness changes and adding the new scenario files, I will run the test suite via `pytest tests/test_daily_activity.py`.
- Success is defined as all tests passing, which will confirm that the analyzer and the test infrastructure correctly handle complex, multi-author activity.
