### Plan: Implement Caching for Test Repositories

**Goal:** To significantly improve the performance of the test suite by caching the generated Git repositories and only rebuilding them when their corresponding scenario files change.

1.  **Data Model Enhancement:**
    *   The `TestScenario` object in `tests/util/scenario_types.py` will be updated to include the `file_path` of the scenario file it was loaded from. This is crucial for the caching mechanism to access the file's content for hashing.

2.  **Parser Update:**
    *   The `ScenarioParser` in `tests/util/scenario_parser.py` will be modified to populate the new `file_path` attribute when it creates `TestScenario` objects.

3.  **Centralized `pytest` Fixture (`tests/conftest.py`):**
    *   A new, centralized, and parameterized fixture named `scenario_repo` will be created in `tests/conftest.py`. This will replace the individual `test_repo_path` fixtures in each test file.
    *   **Fixture Logic:**
        a.  The fixture will be responsible for discovering and loading all test scenarios using the `ScenarioParser`. `pytest` will then parameterize the fixture, running it once for each scenario.
        b.  For a given scenario, it will read the content of its `file_path`.
        c.  It will compute a **SHA256 hash** of the file content to serve as a unique and deterministic cache key.
        d.  It will determine the `cache_path` within a new `tests/generated_repos/.cache/` directory.
        e.  **Cache Check:** If the `cache_path` for the hash already exists, the expensive repo-building step is skipped. If not, it uses the `GitRepoBuilder` to construct the repository and stores it in the `cache_path`.
        f.  **Test Isolation:** It will create a fresh, temporary directory and perform a fast copy (`shutil.copytree`) of the cached repository into it.
        g.  **Yield & Teardown:** The fixture will yield both the `TestScenario` object and the path to the temporary copy. After the test finishes, it will automatically and safely delete the temporary copy.

4.  **`.gitignore` Update:**
    *   The `tests/generated_repos/.cache/` directory will be added to the project's `.gitignore` file.

5.  **Test File Refactoring:**
    *   All test files (e.g., `test_processor.py`, `test_churn_calculation.py`) will be updated to use the new, centralized `scenario_repo` fixture. The old, repetitive scenario-loading and fixture-definition code will be removed from each file.
