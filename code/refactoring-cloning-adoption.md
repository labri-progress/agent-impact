# Refactoring Cloning and Adoption Scripts (Revised)

This document outlines a plan to refactor the various scripts responsible for cloning and interacting with GitHub repositories. The goal is to consolidate duplicated logic, improve maintainability, and create a more robust and reusable set of tools within the `aie` package.

**Revision:** This plan has been updated to account for the existing `aie/utils/cloning.py` module and the intended use of `shallow-clone.py` as a fallback for the API-based `shallow-clone-multi.py`.

## 1. Functionality Summary

### `aie/git/repository.py`
- **Purpose:** A Pythonic wrapper for an *existing* local Git repository.
- **Cloning:** Does not handle cloning.

### `aie/api/github.py`
- **Purpose:** A client for the GitHub REST API.
- **Cloning:** Does not handle cloning.

### `aie/utils/cloning.py`
- **Purpose:** Provides functions to clone and update repositories.
- **Key Functions:**
    - `clone_repo`: A generic clone function that already supports shallow and partial clones. It has basic retry logic.
    - `update_repo`: Pulls the latest changes for an existing repository.
    - `_inject_pat`: A helper to add a PAT to a URL.

### `scripts/manage_repos.py`
- **Purpose:** A high-level tool to clone or update repositories in parallel, using the `aie.utils.cloning` module.

### `1-adoption/partial-clone-repos.py`
- **Purpose:** Performs a partial clone (`--filter=blob:none`).
- **Redundancy:** Its functionality is a specific use case of the existing `aie.utils.cloning.clone_repo` function. It contains superior, but duplicated, retry logic that checks `stderr`.

### `1-adoption/shallow-clone-multi.py` (Primary Method)
- **Purpose:** Fetches a repository's file list using the GitHub API. This is the fast, primary method.
- **Key Feature:** Fails on very large repositories where the API response is truncated. It also has a sophisticated, but duplicated, token pooling and rate-limiting mechanism.

### `1-adoption/shallow-clone.py` (Fallback Method)
- **Purpose:** Fetches a repository's file list by performing a temporary shallow clone.
- **Intended Use:** To be run as a second pass on repositories that failed with the primary API method (e.g., due to size). The integration between the two scripts is currently manual.

## 2. Refactoring Analysis

- **Core Duplication:** The main duplication lies in:
    1.  **Cloning Logic:** The `clone_repo` function in `aie/utils/cloning.py` is a good base, but the retry and error handling logic in `partial-clone-repos.py` is more robust.
    2.  **File List Generation:** Logic for getting file lists is scattered. The API method is in `shallow-clone-multi.py`, and the clone-based method is in `shallow-clone.py`.
    3.  **API Rate Limiting:** The `TokenPool` in `shallow-clone-multi.py` is superior to the basic handling in `aie/api/github.py`.
    4.  **Parallel Execution:** Multiple scripts implement their own `ThreadPoolExecutor` logic.

- **Key Insight:** The process of generating a file list should be a single, unified operation that internally handles the "API-first, clone-as-fallback" strategy. Users should not have to run two separate scripts.

## 3. Revised Refactoring Plan

The goal is to create a single, intelligent script for file list generation and to consolidate all underlying logic into the `aie` package.

### Step 1: Enhance `aie.utils.cloning`

- **Improve `clone_repo`:**
    - **Merge Retry Logic:** Replace the current retry loop with the more robust implementation from `partial-clone-repos.py`. This includes checking `stderr` for specific error messages (like rate limiting) and using exponential backoff.
    - **Return Value:** The function should return `True` on success and `False` on failure, rather than just printing messages.

- **Create `get_file_list_by_clone`:**
    - **New Function:** `def get_file_list_by_clone(repo_url: str, token: str = None) -> List[str]:`
    - **Purpose:** This function will contain the logic from `1-adoption/shallow-clone.py`.
    - **Implementation:**
        1.  Create a temporary directory.
        2.  Call the enhanced `clone_repo` function to perform a shallow clone (`shallow=True`, `no_checkout=True`) into the temp directory.
        3.  If cloning succeeds, run `git ls-tree -r --name-only HEAD` to get the file list.
        4.  Clean up the temporary directory.
        5.  Return the list of file paths. If any step fails, it should raise an exception or return `None`.

### Step 2: Enhance `aie.api.github`

- **Integrate Token Pool:** Move the `TokenPool` class from `shallow-clone-multi.py` into this module. The `GitHubAPI` client should be initialized with a list of tokens and use the pool to manage them.
- **Improve Rate Limiting:** The client's request methods should use the `TokenPool` and proactively check rate limit headers, as implemented in `shallow-clone-multi.py`.
- **Create `get_file_list_by_api`:**
    - **New Function:** `def get_file_list_by_api(owner: str, repo: str) -> List[str]:`
    - **Purpose:** This function will encapsulate the API call logic from `shallow-clone-multi.py`.
    - **Error Handling:** It must handle the `truncated` response case specifically, raising a custom exception like `RepositoryTooLargeError` that the calling script can catch.

### Step 3: Create a Unified File List Generator Script

- **New Script:** Create `scripts/generate-file-lists.py`.
- **Deprecate Old Scripts:** `1-adoption/shallow-clone.py` and `1-adoption/shallow-clone-multi.py` will be deleted.
- **Functionality:**
    1.  The script will take a CSV of repo URLs as input.
    2.  It will use `aie.utils.parallel.run_parallel` to process the list of URLs.
    3.  The worker function for the parallel runner will implement the **API-first, clone-as-fallback** strategy:
        ```python
        # Pseudocode for the worker function
        def process_url(repo_url, token_pool):
            try:
                # Attempt 1: Use the fast API method
                owner, repo = parse_url(repo_url)
                api_client = GitHubAPI(tokens=token_pool)
                file_list = api_client.get_file_list_by_api(owner, repo)
                return (repo_url, "Success (API)", len(file_list))
            except RepositoryTooLargeError:
                # Attempt 2: Fallback to shallow clone
                print(f"API failed for {repo_url} (too large), falling back to shallow clone...")
                try:
                    file_list = aie.utils.cloning.get_file_list_by_clone(repo_url, token)
                    return (repo_url, "Success (Clone Fallback)", len(file_list))
                except Exception as e:
                    return (repo_url, "Failed (Clone)", str(e))
            except Exception as e:
                return (repo_url, "Failed (API)", str(e))
        ```
    4.  The script will write all results to a single CSV file, with the status column clearly indicating how the file list was obtained.

### Step 4: Refactor `1-adoption/partial-clone-repos.py`

- **Simplify:** This script's custom `partial_clone_repo` function will be removed.
- **Refactor:** The main body will be simplified to parse arguments, read the CSV, and call `aie.utils.parallel.run_parallel` with the enhanced `aie.utils.cloning.clone_repo` function, passing `partial=True`.

By executing this revised plan, we will achieve a much more robust and maintainable system with a superior user experience, eliminating manual two-pass processing and consolidating all core logic within the `aie` package.