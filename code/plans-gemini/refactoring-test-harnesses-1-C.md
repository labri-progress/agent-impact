# Phase 1, Step C: Unify the Scenario Parser (Revised)

This step focuses on creating a new, unified `ScenarioParser` capable of reading a single, consistent format. This new parser will replace the multiple, redundant parsing methods currently in use.

**Crucially, this step only involves creating the new parser logic. No existing scenario files will be modified, and the test runners will not use this new parser until Phase 3.**

## Plan

### 1. Define the Target Unified Scenario Format

To build the parser, we must first define the exact format it will parse. This format is designed to be extensible and more structured than the previous formats.

**Example 1: A Churn Scenario in the New Format**
```ini
# --- HEADER ---
name: Simple Churn
description: A line is added and deleted within the 7-day window.

# --- COMMIT 1 ---
message: feat: add line
author: Alice <alice@example.com>
days_offset: 1
--- file: case_simple_churn.txt ---
short_lived_line

# --- COMMIT 2 ---
message: fix: remove line
author: Alice <alice@example.com>
days_offset: 5
--- file: case_simple_churn.txt ---
(empty)

# --- EXPECTATIONS ---
- type: churn
  file: case_simple_churn.txt
  window: 7
  churned: 1
  stable: 0
- type: churn
  file: case_simple_churn.txt
  window: 14
  churned: 1
  stable: 0
```

**Example 2: An Attribution Scenario in the New Format**
```ini
# --- HEADER ---
name: Human Deletes AI Code
description: A human deletes a file created by an AI agent.

# --- COMMIT 1 ---
message: feat: add ai code
author: "AI-Agent <ai@example.com>"
days_offset: 2
metadata:
  category: ai
--- file: case_human_deletes_ai.txt ---
ai_feature_code

# --- COMMIT 2 ---
message: refactor: delete ai file
author: "Alice <human@example.com>"
days_offset: 7
metadata:
  category: human
--- file: case_human_deletes_ai.txt ---
(empty)

# --- EXPECTATIONS ---
- type: attribution
  window: 14
  author: "AI-Agent <ai@example.com>"
  category: ai
  lines_churned: 1
  lines_stable: 0
  lines_deleted: 0
- type: attribution
  window: 14
  author: "Alice <human@example.com>"
  category: human
  lines_churned: 0
  lines_stable: 0
  lines_deleted: 1
```

### 2. Rebuild `tests/util/scenario_parser.py`

The existing `ScenarioParser` will be completely overhauled.

-   **Deletion**: The current public methods (`load_scenarios`, `load_attribution_scenarios`, `load_daily_activity_scenarios`) and all their private helper methods (`_parse_file`, etc.) will be removed.
-   **Creation**:
    -   A new public method `load_scenarios(directory_path: str) -> List[TestScenario]` will be the primary entry point. It will iterate through a directory and call the parser for each file.
    -   A new private method `_parse_scenario_file(content: str, file_name: str) -> TestScenario` will contain the core logic for parsing the unified format shown above. This method will be responsible for constructing and returning a single `TestScenario` object.

### 3. Implementation Details for the Parser

-   The parser will use a state-machine approach, moving between sections (`HEADER`, `COMMIT`, `EXPECTATIONS`).
-   It will use regular expressions to find section headers like `[COMMIT 1]` and `[EXPECTATIONS]`.
-   Key-value pairs within sections will be parsed line-by-line.
-   The `[EXPECTATIONS]` block will be treated as a simple, YAML-like list of dictionaries, making it easy to parse and flexible for future expectation types.

### 4. Scope and Next Steps

-   This step is **foundational**. We are building the tool but not yet using it.
-   The mass migration of all existing `.txt` files to this new format is deferred to **Phase 3**.
-   The test runners (`test_churn_calculation.py`, etc.) will continue to use the old, soon-to-be-deleted parser methods for now. They will be updated in **Phase 3**.
