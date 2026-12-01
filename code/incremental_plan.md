# Incremental refresh plan

Goal: stop re-running the whole study from scratch. Keep the results of a
previous run (data up to a *watermark* `W`, e.g. the September 2026 run) and
refresh with only the new data in the window `[W, T]`, where `T` is the start
timestamp of the current run. This must remain compatible with
`--discard-repos`.

## Why this is feasible today

- `--discard-repos` only deletes `clones/` (`repo_analyzer.py:568`). The
  durable per-repo state is the CSVs in each repo directory:
  `files.txt`, `tools/tool_files.csv`, `tools/tool_metrics.csv`,
  `pull_requests/pr_list.csv`, `pull_requests/pr_commits.csv`,
  `commit_list.csv`, `commit_stats_main.csv`, `commit_stats_files.csv`,
  `ratios.csv`, `adoption_dates.csv`.
- The commit-stats cache is already keyed by sha
  (`repo_analyzer.py:_read_commit_stats_from_cache` groups file stats by
  `commit_sha`), so it is merge-friendly.
- `clone_repo` already supports combining `--shallow-since` with
  `--filter=blob:none` (`utils/cloning.py:60-66`), so a *window clone* of just
  `[W, T]` is a one-liner.
- `get_pull_requests.py` already has `QUERY_DATE` with `filterBy: {since,
  until}` for bounded PR queries.
- `run.py` already has merge machinery at the experiment level:
  `--retry` + `save_combined_results` (dedup by `github_url`).
- Timestamp signals for inferring `W` already exist in the data:
  `ratios.csv.period_end` is set to `datetime.now()` at run time
  (`compute_metrics.py:284`), `pr_list.csv.updated_at`, `commit_list.csv.date`.

## Watermark semantics

`W` = "we have all data up to this time". Refresh fetches events with
timestamp in `[W, T]`. A watermark that is too early only costs duplicate
fetches; too late silently misses data. Therefore:

**Effective `W` = min(all available candidates).**

Candidates per repo (all present candidates are collected, then combined):

1. `state.json` in the repo dir (`{analysis_period, watermark}`) — written by
   successful refreshes; the most trustworthy candidate when present.
2. Inferred from the repo's own cached data: `max(period_end)` from its
   `ratios.csv`, cross-checked with `max(updated_at)` from `pr_list.csv`;
   fall back to repo-dir / report file mtimes.
3. `--refresh-since YYYY-MM-DD` CLI argument — global bootstrap floor for the
   existing September-2026 run, which has no `state.json`.

Warn when `--refresh-since` is *later* than the inferred candidate (the arg
would silently skip un-fetched data); the min rule makes the inferred value
win anyway. Changing `--analysis-date` invalidates all watermarks → full
re-run.

## Per-repo refresh algorithm (window W → T)

1. **Screen**: 1 REST call for `pushed_at`, or 1 GraphQL page checking
   `pullRequests.totalCount` with `filterBy: {since: W}`. No activity → skip
   repo; its CSVs and report row carry over unchanged.
2. **Window clone** (active repos only): `git clone --shallow-since=<W − 1
   day overlap> --filter=blob:none --no-checkout`, plus the existing plain
   `--shallow-since=<W − 1 day overlap>` clone for numstat (today
   `shallow_clone_repo` uses `analysis_period`; in refresh mode use `W`;
   the overlap day is absorbed by sha-dedup). If `--shallow-since` fails
   with "error processing shallow info" (no commits in the window, e.g. a
   recent tag push), `clone_repo` falls back once to a full clone. Cost scales with window
   activity, not total history. Delete both at the end if `--discard-repos`.
3. **Commits**: `git log --since=W` on the window partial clone → merge into
   `commit_list.csv` **by sha**. Numstat for new SHAs from the window shallow
   clone → classify only new commits (plus old commits referenced by updated
   PRs via `commit_mapping`) → merge into `commit_stats_main/files.csv` **by
   sha**. Overlap-day boundary commits have no parents in a shallow clone and
   would be dropped by `filter_orphan_commits`; they are already cached, and
   sha-dedup absorbs the overlap.
4. **PRs**: fetch with `since=W` (the DESC-ordered `pullRequests` query bounds
   the fetch at `since`; `Repository.pullRequests` does **not** accept
   `filterBy` since/until — verified against the API — so `until=T` is applied
   client-side) → merge `pr_list.csv` **by `number`** (keep newest
   `updated_at` — re-fetched PRs carry fresher labels/commits),
   `pr_commits.csv` **by `(pr_number, sha)`**. `until=T` makes a refresh
   reproducible.
5. **Tool files**: one Trees API call on HEAD, diff the new file list against
   cached `files.txt` (matching is path-only: `path_matches`,
   `heuristics.py:76`, a regex over the path string — no content needed):
   - **added paths** → run `path_matches`; new matches get history from the
     window clone (their first commit is genuinely in-window). A rename shows
     up as delete+add here; recover the true `added_timestamp` by matching the
     rename in the window numstat (`handle_rename`,
     `utils/repository.py`) and carrying over the old row.
   - **removed paths** → if they were tool matches, do **not** drop them:
     keep the row with `present_at_head=False` and move the snapshot to
     `tools/deleted/` (see "Former adopters" below).
   - **unchanged paths** → **keep the cached `added_timestamp`** (a window
     clone cannot see their true first commit); update only
     `last_modification` / `modifications` / `lines` from
     `git log --since=W -- <path>` on the window clone, and refresh the content
     snapshot `tools/{tool}_{encoded_path}` + line count from the blob at HEAD
     (lazy blob fetch on the blob:none clone).
   `tool_files.csv` / `tool_metrics.csv` are rewritten as the full merged set
   (they are small); `files.txt` is replaced wholesale by the new HEAD list
   after the diff. The `.gitignore` case is content-matched
   (`get_gitignore_file_tools` matches lines of the file *content*): just
   re-fetch `.gitignore` at HEAD (1 call) and re-run `find_gitignore_matches`,
   replacing the ignored set wholesale — those entries carry the `future_date`
   sentinel and never affect adoption dates. If the patterns themselves change
   (`config/patterns/files.csv`), that is a `just_heuristics` re-match over the
   cached `files.txt`, orthogonal to refresh.
6. **Derived data: recompute, don't merge.** `ratios.csv` / `adoption_dates.csv`
   depend on `now()` (period ends, `recent_adoption` = last 60 days), so always
   recompute from the *merged* commit-stats cache with `end = T` — in refresh
   mode whenever a commit-stats cache exists, even if the window itself has no
   AI-looking commits (otherwise past adopters keep stale period ends). Add an
   `--as-of` parameter to replace `datetime.now()` in `compute_all_ratios` so
   successive runs are comparable.
7. **Persist**: rewrite the per-repo CSVs in place, write `state.json` with
   `watermark = T` (only on success), and delete clones if `--discard-repos`.

## Orchestration in run.py

New `--refresh` mode alongside `--retry`:

- Load latest `analysis_report_*.csv` + experiment manifest for watermarks.
- Build tasks as `(github_url, path, watermark)`; resolve `W` per repo via the
  order above.
- New URLs in the input list → full analysis (window = `analysis_period`).
- Errored repos → retried windowed. `get_projects_to_retry` (missing + all
  non-404 errors — which now includes the `network:` and `interrupted:` tags)
  selects which repos need work; in refresh mode an errored repo is re-fetched
  from its last good watermark (full-clone fallback if its cache is missing),
  and `save_combined_results` replaces its old report row (dedup by
  `github_url`). 404s stay excluded (deleted/renamed repos). Interrupted
  synthetic rows have `path=""` — resolve the path from the newest baseline
  report row with a non-empty path for that URL. Optionally
  `--refresh --only-failed` to restrict the run to that subset.
- Non-adopters → cheap re-gate (file list + PR screen
  + tiny window log); only numstat classification is skipped when there are no
  new commits.
- Merge results via `save_combined_results` into `analysis_report_<N>.csv`
  (dedup by `github_url`), as `--retry` does today.
- Write experiment-level manifest `{analysis_period, watermark: T}` next to
  the reports, so the next refresh needs no argument.

## Fallbacks and caveats

- **Full-clone fallback**: if a repo's cache CSVs are missing/incomplete
  (interrupted run, discarded before cache write), use a full
  `--shallow-since=analysis_period` clone for that repo.
- **Force-push / history rewrite** before W leaves stale SHAs in merged
  caches → periodic full re-sync (e.g. monthly) or rev-list count check.
- **Watermark approximation**: PR fetching keys on `updatedAt`; the 1-day
  overlap + dedup-by-number merge absorbs missed-update edge cases.
- PR commit lists are capped (`commits(first: 100/200)`) — unchanged limitation.
- Reports (`reports/`) need no changes to their loading: they already re-read
  per-repo CSVs. Two additive exceptions: `no_longer_visible_adopters` must be
  added to the default `exclude_dirs` (like `non_adopters`), and
  `reports/former_adopters.py` is a new script (see below).
- **Reclassification on refresh**: a repo can change class between runs
  (e.g. non-adopter → adopter). `run.py`'s `result_callback` moves repo dirs
  into classification subdirs only on fresh runs, and reports derive `class`
  from the directory name (`reports/common.py:process_subdirectory`). In
  refresh mode, apply the same move when the class changed and update `path`
  in the new report row (which `save_combined_results` replaces anyway);
  repos that keep their class stay put. Preserve the original `sampled` flag
  from the baseline report instead of recomputing it.
- Existing `--resume` has two bugs to fix while sharing code paths:
  dead `if False and self.resume` in `analyze_repo_for_files`
  (`repo_analyzer.py:247`), and gitignore cache filename mismatch
  (`gitignore_tool_matches.csv` read vs `tool_ignored_files.csv` written).

## Former adopters: tool files deleted at HEAD

Goal: if a path matched the tool heuristics in a previous run but is gone at
HEAD now, keep the record (do not drop it), mark it as not present, and
classify the repo as `no_longer_visible_adopters` — a category distinct from
`non_adopters`, kept for manual inspection later.

- **Schema (backward compatible with the sep-26 CSVs)**: add
  `ToolResult.present_at_head: bool = True`,
  `ToolMetrics.present_at_head: bool = True`,
  `ToolMetrics.first_missing_at: datetime | None = None` (refresh `T` when
  first seen absent — "when did it disappear"),
  `AnalysisResult.former_tool_use: bool = False`.
  `row_to_dataclass` (`utils/import_export.py:63`) currently maps a missing
  column to `None`, not the default → fix it to use the field default when the
  column is absent, so old CSVs read as `present_at_head=True`.
- **Refresh diff** (tool-file stage): a removed path that was a tool match
  keeps its row with `present_at_head=False`, `first_missing_at=T`, and its
  content snapshot moves to `tools/deleted/` (file kept, location says it is
  gone). If the path reappears at HEAD later, the flag flips back to `True`
  and `first_missing_at=None`. `tool_files.csv` / `tool_metrics.csv` always
  hold the full *ever-matched* set with flags. `added_timestamp` is preserved
  either way.
- **Classification**: `get_classification_dir` (`run.py`) gains the branch:
  not `tool_use`, not `ignored_tools`, but `former_tool_use` →
  `no_longer_visible_adopters`. Current `tool_use` keeps priority; `commit_use`
  is still recorded in the report row. `do_analysis` computes `former_tool_use`
  in refresh mode by diffing cached vs new HEAD matches. The existing
  move-on-class-change logic relocates the dir and updates `path` in the report
  row.
- **Reports**: exclude `no_longer_visible_adopters` from the default adoption
  stats (like `non_adopters`), and add `reports/former_adopters.py` producing
  the manual-inspection queue: one row per deleted tool file (`github_url`,
  `tool`, `file_path`, `added_timestamp`, `last_modification`,
  `first_missing_at`), e.g. sorted by `first_missing_at`.
- **Adoption semantics**: the historical `adoption_date` is preserved from the
  cached tool metrics / commit stats; the report row carries
  `tool_use=False, former_tool_use=True` so "was an adopter, no longer visible"
  is distinguishable from "never an adopter".
- **Tests**: unit-test the `row_to_dataclass` default fallback; e2e — simulate
  a HEAD deletion in one test repo (drop a tool path from its cached
  `files.txt` before refresh) and assert the repo lands in
  `no_longer_visible_adopters` with the row kept, flagged, and the snapshot
  moved to `tools/deleted/`.

## Interruption and network-failure handling

Interruption safety comes from **ordering + idempotent merges**, not new machinery:

- **Watermark advances last.** Per repo: merge raw CSVs → recompute ratios →
  write `state.json` (`watermark = T`) only on full success; the experiment
  manifest is written after the combined report is saved. A crash anywhere
  before that leaves the old `W` in place → the next refresh re-fetches
  `[W, T]` → sha / PR-number dedup makes the redo idempotent. A crash after
  `state.json` but before the report write is also safe (same re-fetch).
- **Atomic writes for mergeable CSVs**: write to `<name>.tmp` then
  `os.replace` (currently `write_dataclasses_to_csv` writes in place,
  `utils/import_export.py:74`), so a crash mid-write never leaves a truncated
  file that a later read-old-and-merge would ingest as valid data.
- **Stage-level resume**: each stage already writes its CSV right after
  completing, so a repo that died at the numstat stage only redoes work from
  that stage onward on the next run.
- **Ctrl+C**: the existing signal handler + `interrupt_state` (committed in
  `f9cb5378`) produces `retry_list` rows `interrupted: in_progress|pending`;
  `--refresh` reuses this. Interrupted repos keep their old watermark, so the
  next refresh simply re-fetches their window.

Network flakiness — what exists vs. what to add:

- **Already there**: `fetch_prs_retries` backs off on
  ConnectionError/Timeout/ChunkedEncodingError and 502/504
  (`get_pull_requests.py:402-424`); `clone_repo` retries rate limits and
  timeouts (`utils/cloning.py:93-110`); the token pool waits out 403 rate
  limits (`utils/github.py`).
- **Gaps**: REST `_make_request` has no retry on connection errors, so one
  blip fails `get_file_list_by_api` / `get_file_content` and the whole repo
  lands in `retry_list`; `clone_repo` only retries rate-limit phrases, not
  plain connection resets. **Add**: a small retry wrapper (exponential
  backoff + jitter on `requests` ConnectionError/Timeout/ChunkedEncodingError
  and HTTP 429/502/503/504) around `_make_request` for REST and GraphQL, and
  extend `clone_repo`'s retry conditions to connection errors. Tag transient
  failures in `AnalysisResult.error` (prefix `network:`) so retry/refresh can
  prioritize them (non-404 errors are retried anyway).
- In incremental mode the cost of a network failure is bounded: the watermark
  does not advance, so the next refresh re-fetches only the missing window,
  not the full history.
- **Multi-minute outages**: today `session.request` has no `timeout=`
  (`utils/github.py:224,231,247`), so a blackholed connection hangs until the
  OS TCP timeout, and `fetch_prs_retries` only retries 3× (~14 s of backoff),
  so a several-minute outage exhausts it. Add explicit per-call timeouts
  (e.g. connect 10 s / read 60 s), a per-repo retry deadline (e.g. 10 min,
  backoff capped at 60 s) so multi-minute outages are ridden out instead of
  erroring, and optionally a circuit breaker: after N consecutive network
  failures, pause dispatching new tasks and probe `api.github.com/zen` every
  30 s until it answers, then resume. Watermark-last means failed repos are
  simply re-fetched later at window cost.

## Implementation steps

1. Watermark plumbing: `--refresh-since` / `--as-of` args, `state.json`
   read/write, per-repo inference (min rule), experiment manifest — `run.py`.
2. `RepoAnalyzer`: `watermark` param; window clone in
   `partial_clone_repo` / `shallow_clone_repo` when refreshing.
3. Merge-instead-of-overwrite for `pr_list.csv`, `pr_commits.csv`,
   `commit_list.csv`, `commit_stats_*.csv` (keyed merges above).
4. Windowed PR fetch via `QUERY_DATE` (`since=W, until=T`) + merge by number.
5. Incremental classification (new/impacted SHAs only) + cache merge by sha.
6. Incremental tool-file update (tree diff vs `files.txt`; cached
   `added_timestamp` preserved).
7. `--as-of` in `compute_all_ratios` replacing `datetime.now()`; recompute
   ratios/adoption from merged cache.
8. `--refresh` orchestration in `run.py` (tasks from latest report, fallbacks,
   `save_combined_results`, manifest write).
9. Fix the two `--resume` bugs so resume/refresh share code paths.
10. Validation: refresh a small sample, assert no duplicate shas / PR numbers,
    and that ratios match a full re-run on a subset of repos.
11. Interruption safety: atomic CSV writes (tmp + `os.replace`) for all
    mergeable per-repo outputs; watermark-last ordering (`state.json` after
    the repo's CSVs, manifest after the combined report); refresh resumes from
    the last completed stage.
12. Network resilience: retry wrapper (backoff + jitter) for REST/GraphQL
    connection errors and 429/502/503/504; extend `clone_repo` retries to
    connection failures; tag transient errors as `network:` in
    `AnalysisResult.error`.
13. E2E test harness on a small repo list (see bead): full run with fixed
    `--as-of` → `--refresh` with an artificially early `--refresh-since`
    (forces duplicate fetches) → assert no duplicate shas / PR numbers,
    ratios identical to a full re-run at the same `--as-of`, `state.json`
    advanced only for succeeded repos; SIGINT mid-refresh → `retry_list`
    complete → re-run converges; same with `--discard-repos`; simulated
    network outage → `network:` errors → `--refresh --only-failed` converges.
14. Former adopters (see section above): schema + `row_to_dataclass` default
    fallback; refresh diff marking removed tool files (`present_at_head=False`,
    `tools/deleted/`); `no_longer_visible_adopters` classification +
    `former_tool_use` in `run.py`; `reports/former_adopters.py` inspection
    queue.
