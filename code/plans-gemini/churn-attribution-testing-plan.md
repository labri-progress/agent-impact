# Testing Plan: Churn Attribution

This document details the testing strategy for verifying the churn *attribution* logic. It assumes the core churn calculation (as tested by `churn-testing-plan.md`) is correct. The goal here is to ensure that once a churn event is identified, it is correctly attributed to the author and category of the **original commit that added the line**.

## 1. Testing Strategy: The "Attribution Sandbox" Repository

We will create a second, independent test repository: `tests/attribution_sandbox_repo`. This separation ensures that attribution tests are not complicated by the edge cases of churn calculation, and vice-versa.

### 1.1. Test Harness (`tests/test_churn_attribution.py`)

This `pytest` file will be similar in structure to the calculation test harness but will focus on author and category data.

1.  **Setup (`setup_attribution_repo` function):**
    *   Builds the `attribution_sandbox_repo` if it doesn't exist.
    *   This builder will create commits with different authors and will generate a corresponding `commit_classifications.csv` file that maps commit hashes to categories (`human`, `ai`, `bot`). This CSV will be used by the `CommitCategoryManager`.
    *   Authors will be clearly defined (e.g., `Alice <human@example.com>`, `AI-Agent <ai@example.com>`).

2.  **Test Execution:**
    *   The test will run the full `GitProductivityAnalyzer` on the sandbox repo, providing it with the path to the generated `commit_classifications.csv`.
    *   The analysis will produce metrics aggregated by author and category.

3.  **Assertion:**
    *   The test will check the aggregated output. For a given churn event, it will assert that the `lines_churned` metric is correctly assigned to the **original author and category**, not the author/category of the commit that performed the deletion.

---

## 2. Detailed Test Cases for Churn Attribution

The following scenarios will be implemented in the `attribution_sandbox_repo`. All tests assume a 14-day churn window for simplicity.

### 2.1. Core Attribution Scenarios

**File: `case_human_deletes_ai.txt`**
*   **Commit 1 (Author: AI-Agent, Category: ai, Day 2):** Adds line `"ai_feature_code"`.
*   **Commit 2 (Author: Alice, Category: human, Day 7):** Deletes `"ai_feature_code"`.
*   **Expected Metrics:**
    *   **For AI-Agent (ai):** 1 `lines_churned`.
    *   **For Alice (human):** 0 `lines_churned`.

**File: `case_ai_deletes_human.txt`**
*   **Commit 1 (Author: Alice, Category: human, Day 3):** Adds line `"manual_implementation"`.
*   **Commit 2 (Author: AI-Agent, Category: ai, Day 8):** Deletes `"manual_implementation"`.
*   **Expected Metrics:**
    *   **For Alice (human):** 1 `lines_churned`.
    *   **For AI-Agent (ai):** 0 `lines_churned`.

**File: `case_bot_deletes_human.txt`**
*   **Commit 1 (Author: Alice, Category: human, Day 4):** Adds line `"code_to_be_linted"`.
*   **Commit 2 (Author: LintBot, Category: bot, Day 5):** Deletes `"code_to_be_linted"` (as part of a reformatting commit).
*   **Expected Metrics:**
    *   **For Alice (human):** 1 `lines_churned`.
    *   **For LintBot (bot):** 0 `lines_churned`.

### 2.2. Stability Attribution Scenarios

**File: `case_ai_stable_code.txt`**
*   **Commit 1 (Author: AI-Agent, Category: ai, Day 1):** Adds line `"stable_ai_code"`.
*   **Commit 2 (Author: Alice, Category: human, Day 30):** Makes unrelated changes in another file.
*   **Expected Metrics:**
    *   **For AI-Agent (ai):** 1 `lines_stable`, 0 `lines_churned`.
    *   **For Alice (human):** 0 `lines_stable`, 0 `lines_churned` (for this file).

**File: `case_mixed_authorship_stability.txt`**
*   **Commit 1 (Author: AI-Agent, Category: ai, Day 5):** Adds line `"stable_line_from_ai"`.
*   **Commit 2 (Author: Alice, Category: human, Day 6):** Adds line `"stable_line_from_human"`.
*   **Expected Metrics:**
    *   **For AI-Agent (ai):** 1 `lines_stable`.
    *   **For Alice (human):** 1 `lines_stable`.

### 2.3. Complex and Edge Case Attribution

**File: `edge_case_self_churn.txt`**
*   **Commit 1 (Author: Alice, Category: human, Day 1):** Adds line `"mistake"`.
*   **Commit 2 (Author: Alice, Category: human, Day 3):** Deletes `"mistake"`.
*   **Expected Metrics:**
    *   **For Alice (human):** 1 `lines_churned`. This confirms the logic still works for the simple case.

**File: `edge_case_multi_author_churn.txt`**
*   **Commit 1 (Author: Alice, Category: human, Day 2):** Adds `"shared_line"`.
*   **Commit 2 (Author: Bob, Category: human, Day 6):** Deletes `"shared_line"`.
*   **Commit 3 (Author: AI-Agent, Category: ai, Day 10):** Adds `"shared_line"` back.
*   **Commit 4 (Author: Carol, Category: human, Day 12):** Deletes `"shared_line"`.
*   **Expected Metrics:**
    *   **For Alice (human):** 1 `lines_churned`.
    *   **For AI-Agent (ai):** 1 `lines_churned`.
    *   **For Bob, Carol (human):** 0 `lines_churned`.

This two-pronged testing strategy will ensure that our refactored churn analysis is not only technically correct in its calculations but also semantically correct in its attribution, leading to high-quality, trustworthy metrics.
