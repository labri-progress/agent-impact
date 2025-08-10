# Plan Summary

This document summarizes all the planning documents in the `plans-gemini/` directory.

## New Feature Analysis

### adoption_classification.md
This plan details the creation of a new analysis pipeline to classify projects into specific AI adoption levels, from "No Adoption" to "Pervasive". The classification is sophisticated, using a combination of file-based metrics (like tool configuration files) and commit-based metrics (like the count and ratio of AI-authored commits). The implementation involves a two-step process orchestrated by a shell script: first cloning the necessary repositories, and then running a Python script to perform the analysis and generate a CSV with the detailed classification and all underlying metrics preserved.

### code-attribution.md
This document proposes a plan to implement line-level code attribution to track the origin of every line of code to a "Human", "AI", or "Bot". It recommends "Model B: Original-Author Attribution", where a line's origin is permanent, and subsequent modifications by other author types are recorded as lifecycle events. The implementation involves creating a new `LineLifecycle` dataclass to store this history, a new `LineAttributionAnalyzer` to process diffs and build the lifecycle data, and updating the main productivity pipeline to output a detailed `line_attribution.csv` for each repository.

### daily-activity-visualization.md
This plan outlines adding a visualization step to the daily activity analysis pipeline to better understand author productivity. The goal is to create a new script that generates a multi-page PDF report for each project, featuring grouped violin plots that show the distribution of daily lines added, removed, and total for each author. The visualizations will use a logarithmic scale, distinguish between AI and Human contributions with different color hues, and handle authors who have both types of contributions, with the entire process being integrated into the main pipeline script with flags to control its execution.

### file-level-attribution.md
This plan details a more lightweight alternative to line-level attribution by focusing on file-level metrics. The goal is to produce a CSV for each repository where each row represents a file and contains aggregated metrics about its history, contribution patterns, and cross-category interactions (e.g., how many AI-originated lines were deleted by humans). The implementation involves a new `FileAttributionAnalyzer` that tracks line origins and aggregates metrics on a per-file basis, which can be optionally enabled in the main productivity pipeline via a `--file-attribution` flag.

### sharing_cloned_repos.md
This document evaluates two strategies for reusing already cloned repositories between different analysis pipelines to avoid redundant cloning. Option 1 is a simple "analysis-only" mode where a pipeline skips cloning and assumes the input manifest already contains paths to the clones. Option 2 is a more robust "shared clone directory" approach where all pipelines use a central location and cloning scripts are idempotent. The user has decided to proceed with Option 1 for its simplicity and directness.

### simple-daily-productivity.md
This plan outlines the implementation of a new analysis to calculate daily lines added and removed for each author in a repository. The implementation is divided into creating a new `DailyActivityAnalyzer` for the core logic, a new pipeline script `run_daily_activity_analysis.py` to orchestrate the process in parallel, and a comprehensive test suite with its own scenarios and harness. The final output will be a CSV file per repository detailing daily activity, with an option to add a 'before'/'after' period column for comparison against a specific date.

## Performance Evaluation

### performance-evaluation-plan.md
This plan details a performance benchmark to compare the existing `subprocess`-based Git interaction library against the `GitPython` library. The objective is to measure execution time and peak memory usage for fetching commit history from small, medium, and large repositories. The methodology involves creating a dedicated script, `benchmark_performance.py`, to run both implementations on the same task and average the results to provide a quantitative basis for choosing the best Git interaction strategy for the project.

## Refactoring

### block-pipeline-refactoring.md
This plan addresses the problem of hitting GitHub API rate limits in the adoption pipeline by refactoring it to process repositories in smaller, sequential "blocks". The number of blocks is dynamically determined by the number of available GitHub tokens, ensuring API usage stays within safe limits for each block. The plan involves a new orchestrator script that splits the input, runs the first four pipeline steps in a loop for each block into isolated output directories, and then adds a final aggregation phase to merge the results and generate global summary reports.

### caching-test-repos.md
This plan aims to significantly speed up the test suite by implementing a caching mechanism for the Git repositories generated during tests. It proposes creating a centralized `pytest` fixture that computes a hash of a test scenario's file content to use as a cache key. If a cached version of the repository exists, the expensive build step is skipped; otherwise, the repository is built and stored in a cache directory for future runs, with tests always running on a fresh, fast copy of the cached repo.

### fixing-churn.md
This document outlines a plan to fix two major flaws in the churn analysis logic: an incorrect definition of churn that only counted self-churn, and a fragile line-tracking method that couldn't handle identical lines or significant whitespace. The refactoring involves correcting the churn definition to track line stability regardless of author, and implementing a more robust "Closest Predecessor" matching algorithm that uses file location and content to accurately match additions and deletions. This will enable the system to correctly measure cross-author churn (e.g., humans deleting AI code) and handle real-world codebases more accurately.

### fixing-processor-harness.md
This plan addresses a bug in the `ProcessorHarness` where a file's status was unreliably inferred from line counts. The solution is to make the `DiffProcessor`'s output more explicit by having it return a `FileDiffResult` object for each file, which includes a clear status like `ADDED`, `DELETED`, or `MODIFIED`. The plan also involves updating all consumers of the `DiffProcessor` and enhancing the test harness to validate exact line numbers, making the entire testing framework more robust and accurate.

### fixing-shallow-clone-analysis.md
This plan details a fix for a bug where analysis of shallow clones produced incorrect metrics due to filtered-out merge commits causing the `DiffProcessor` to miscalculate diffs. The architectural solution is to decouple the analyzer's filtering from the processor by adding a new method to `GitRepository` that can fetch the raw `diff-tree` for any single commit directly. This makes the `DiffProcessor` independent and robust, allowing the inefficient `--deepen=10` workaround to be reverted to a more efficient `--deepen=1`.

### moving-churn.md
This plan details how to implement a "move-aware" churn calculation that can intelligently handle lines of code being moved within the same file. The proposed approach is to add a pre-processing step to the `ChurnAnalyzer` that identifies and filters out line moves within the same commit, preventing them from being incorrectly classified as churn. This new logic will be controlled by a `--move-aware-churn` flag, and the test suite will be extended with specific scenarios to validate the correct identification of moved lines.

### multiple-churn-refactor.md
This document outlines a plan to enhance the productivity analysis to calculate code churn across multiple time periods (e.g., 7, 14, and 28 days) simultaneously. The implementation involves modifying the `ProductivityMetrics` dataclass to store churn results in a dictionary keyed by the period length and updating its `to_dict()` method to flatten these results into unique columns (e.g., `lines_churned_7d`). The `ChurnAnalyzer` and `GitProductivityAnalyzer` will be updated to accept a list of periods and perform the calculations for each, with the desired periods being passed via a new `--churn-periods` command-line argument.

### refactoring-cloning-adoption.md
This plan outlines the refactoring of various cloning scripts to consolidate duplicated logic and create a unified, robust tool for generating repository file lists. The core idea is to implement a single script that uses an "API-first, clone-as-fallback" strategy, where it first tries to get the file list via the GitHub API and only falls back to a shallow clone if the API fails (e.g., for very large repositories). This involves enhancing the `aie.utils.cloning` and `aie.api.github` modules with superior retry logic and token management, and deprecating the old, separate scripts.

### refactoring-cloning-updating-repos.md
This document provides an analysis of several scripts for cloning and updating Git repositories, identifying significant code duplication in areas like PAT injection, retry logic, and parallel execution. The refactoring plan is to consolidate all this functionality into a single user-facing script, `manage_repos.py`, powered by an enhanced `aie` library. This involves moving robust update logic into `aie.utils.cloning`, abstracting parallel execution into `aie.utils.parallel`, and making `manage_repos.py` an all-in-one tool that can intelligently clone or update repositories concurrently.

### refactoring-rq2-alternative.md
This document proposes an alternative refactoring plan that embraces `GitPython` as a core dependency of the `aie` toolkit instead of removing it. The goal is to leverage `GitPython`'s high-level API to improve developer experience and robustness, at the cost of some performance. The plan involves refactoring `aie.git.repository` to be a wrapper around `GitPython`, moving reusable analysis classes from the `productivity.py` script into new `aie` modules, and simplifying the main script into a lean orchestrator that consumes rich objects from the toolkit.

### refactoring-rq2-refined.md
This plan presents a refined strategy to refactor the `productivity.py` script by replacing `GitPython` with the project's standard `aie.git.repository` for better performance and consistency. The plan details enhancing the `aie` Git wrapper to fetch parent hashes, rewriting the `DiffProcessor` to parse raw `git diff-tree` output, and parallelizing the commit analysis using `aie.utils.parallel` to dramatically speed up runtime. A key part of the plan is a rigorous verification step to ensure the new implementation produces identical results to the original script.

### refactoring-rq2.md
This document analyzes the `2-productivity/productivity.py` script and proposes a refactoring plan to better integrate it with the shared `aie` toolkit. The plan identifies three main opportunities: replacing the `GitPython` dependency with the more performant, `subprocess`-based `aie.git.repository`; parallelizing the slow, sequential processing of commits using `aie.utils.parallel`; and standardizing all CSV I/O with `aie.io.csv`. The core challenge identified is the need to carefully rewrite the `DiffProcessor` to parse raw `git diff-tree` output instead of relying on `GitPython`'s object model.

### refactoring-test-harnesses-1-A.md
This document outlines the first step in refactoring the test harness infrastructure: unifying the data model. It proposes creating a new file, `tests/util/scenario_types.py`, to house a single, canonical set of data classes (`FileState`, `CommitSpec`, `Expectation`, `TestScenario`). These generic structures are designed to eliminate duplicated and inconsistent data models, providing a solid foundation for all types of scenario-based tests.

### refactoring-test-harnesses-1-C.md
This plan details the creation of a new, unified `ScenarioParser` that can read a single, consistent, and extensible scenario format. The plan is to completely overhaul `tests/util/scenario_parser.py`, replacing the multiple existing parsing methods with a single `load_scenarios` entry point that uses a state machine to parse a more structured, YAML-like format. This step is foundational, building the new parser without yet modifying any existing scenario files or test runners, which will be migrated in a later phase.

### refactoring-test-harnesses-2-A.md
This plan focuses on eliminating duplicated logic in the test harnesses by creating a generic test runner framework. It proposes creating a new `ScenarioHarness` base class in `tests/util/harness.py` that handles the common tasks of setting up a Git repository from a scenario and orchestrating the test execution. Subclasses will only need to implement the specific `run_analysis` and `assert_expectations` logic, making the framework highly extensible and maintainable.

### refactoring-test-harnesses-3-A.md
This document outlines the final implementation phase of the test harness refactoring. The plan is to create concrete harness subclasses (`ChurnHarness`, `AttributionHarness`) that inherit from the generic `ScenarioHarness`, migrate all existing test scenarios to the new unified format, and update the test runner files to use the new framework. The final step is to implement the new `DiffProcessor` test that motivated the refactoring, demonstrating the power and simplicity of the new architecture before cleaning up all legacy code.

### refactoring-test-harnesses.md
This document provides a high-level overview of a plan to refactor the entire test harness infrastructure to address code duplication, poor extensibility, and divergent scenario formats. The proposed solution is a three-phase approach: first, unify the data models and scenario file format; second, create a generic `ScenarioHarness` base class to handle common test execution logic; and third, migrate all existing tests to the new framework and implement the new `DiffProcessor` tests. This will result in a DRY, maintainable, and easily extensible testing framework.

## Testing

### DiffProcessor_Testing_Plan.md
This plan outlines an enhancement of the test suite for the `DiffProcessor` class by adding several new scenarios to cover edge cases. The new tests will verify the processor's handling of whitespace-only modifications, root commits that add multiple files, file moves combined with content changes, and modifications that span multiple diff hunks. These scenarios will be added to the existing `processor_scenarios` directory and will use the existing test harness to ensure the `DiffProcessor` is robust and accurate.

### churn-attribution-testing-plan.md
This document details the testing strategy for verifying the churn *attribution* logic, ensuring that churn is credited to the original author of a line. It proposes creating a separate `attribution_sandbox_repo` to isolate attribution tests from core calculation tests. The test harness will run the full `GitProductivityAnalyzer` with a generated `commit_classifications.csv` and assert that the resulting metrics correctly attribute churn to the line's originator, not the deleter, across various cross-author and cross-category scenarios.

### churn-testing-plan.md
This plan outlines the testing strategy for the core churn *calculation* logic, independent of author attribution. It involves creating a dedicated, programmatically-built `churn_sandbox_repo` with a series of files that represent specific test cases (e.g., simple churn, boundary cases, identical lines, re-added lines). A `pytest` harness will then run the `ChurnAnalyzer` on this sandbox and assert that the calculated `lines_churned` and `lines_stable` metrics match the expected hardcoded values for each scenario.

### daily-activity-expansion.md
This plan aims to expand the test suite for the `DailyActivityAnalyzer` to cover a wider range of scenarios involving different author types (AI, bot, human) and branching strategies. It proposes creating over a half-dozen new, complex scenarios, such as mixed-author commits on the same day, AI modifying human code, and activity on feature branches. The key implementation detail is modifying the `DailyActivityHarness` to dynamically generate an accurate `classifications.csv` based on metadata in the scenario files, enabling realistic and comprehensive testing.

### positional-churn-tests.md
This plan details the addition of new test cases to verify the `ChurnAnalyzer`'s "Closest Predecessor" algorithm, specifically its use of positional information to resolve ambiguity with identical lines. The new scenarios include deleting the middle of three identical lines and swapping two distinct lines to ensure the analyzer correctly matches additions and deletions based on their location in the file. The implementation involves adding these scenarios to the existing `churn_sandbox_repo` and updating the expected results in the test file.

### super-churn-tests.md
This document outlines a plan to create a comprehensive test suite for the `ChurnAnalyzer` by adding a large number of new test cases to the existing framework. The new scenarios cover a wide range of complex lifecycles and edge cases, including boundary conditions for stability, rapid modification chains, undoing changes, and file renames. The methodology is to simply expand the existing data-driven test by adding new commit sequences to the `churn_sandbox_repo` and defining their expected outcomes in the `EXPECTED_RESULTS` dictionary.
