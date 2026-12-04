from collections import defaultdict
from datetime import datetime, timedelta, timezone
from repo_analyzer import OverallResults, AnalysisResult, RepoAnalyzer
from compute_metrics import RatioMetrics
from pr_merge_types import PullRequestStats
from utils.parallel import run_parallel
from utils.github import GITHUB_API
from utils.watermark import (
    parse_date_arg,
    parse_iso,
    print_min_rule_summary,
    read_experiment_manifest,
    reset_min_rule_warnings,
    resolve_watermark,
    write_experiment_manifest,
)
import csv
import os
import argparse
import random
import sys
import signal
import shutil
from pathlib import Path
from typing import Any, TypeVar
from utils import import_export

# Global list to store the results from the analysis workers.
analysis_results: list[OverallResults] = []
# Global flag to handle graceful shutdown
shutdown_flag = False

def _make_interrupted_result(url: str, status: str) -> AnalysisResult:
    """Creates a synthetic AnalysisResult for a repo that was interrupted."""
    return AnalysisResult(
        github_url=url, path="", log_path="",
        tool_use=False, commit_use=False, ignored_tools=False,
        adoption_date=None, last_file_change=None,
        ratio=None, adoption_ratio=None,
        since_adoption_commits=None, recent_ratio=None, recent_commits=None,
        sampled=False, duration=timedelta(0), error=status,
    )

def find_and_select_report(experiment_dir: Path) -> Path | None:
    """Finds analysis reports and lets the user select one."""
    reports = list(experiment_dir.glob('analysis_report_*.csv')) + \
              list(experiment_dir.glob('tmp_analysis_*.csv'))

    if not reports:
        print("No analysis reports found to retry from.", file=sys.stderr)
        return None

    def sort_key(path: Path) -> int:
        try:
            # Extracts the number from filenames like 'analysis_report_12345.csv'
            return int(path.stem.split('_')[-1])
        except (ValueError, IndexError):
            return 0

    reports.sort(key=sort_key, reverse=True)

    if len(reports) == 1:
        print(f"Found one report: {reports[0].name}")
        return reports[0]

    print("Multiple reports found. Please choose one to use as a baseline:")
    for i, report in enumerate(reports):
        default_str = " (default)" if i == 0 else ""
        print(f"  [{i+1}] {report.name}{default_str}")

    while True:
        try:
            choice = input(f"Enter number (1-{len(reports)}) or press Enter for default: ").strip()
            if not choice:
                return reports[0]
            choice_idx = int(choice) - 1
            if 0 <= choice_idx < len(reports):
                return reports[choice_idx]
            else:
                print("Invalid number.", file=sys.stderr)
        except ValueError:
            print("Please enter a valid number.", file=sys.stderr)
        except (KeyboardInterrupt, EOFError):
            print("\nSelection cancelled.", file=sys.stderr)
            return None

def save_results_to_csv(overall_results: list[OverallResults], experiment_name: str, resume: bool, base_dir: str, final:bool=False, tasks: list[dict] | None = None, interrupt_state: dict | None = None, retry_only: bool = False):
    """Saves the collected analysis results to a CSV file.

    retry_only=True (used by --refresh): only write the retry_list (errored
    + interrupted rows); the report itself is written via save_combined_results."""
    T = TypeVar("T")
    def write(fname:str,data:list[Any],cls:type[T], num_name:bool=True):
        resume_str : str = "_resume" if resume else ""
        if num_name:
            summary_file = output_path / f'{fname}_{len(data)}{resume_str}.csv'
        else:
            summary_file = output_path / f'{fname}{resume_str}.csv'
        try:
            print(f"\nWriting {len(data)} results to temporary {summary_file}...")
            import_export.write_dataclasses_to_csv(summary_file, data, cls)
            print(f"Successfully saved results to {summary_file}")
        except IOError as e:
            print(f"Error writing to file {summary_file}: {e}", file=sys.stderr)

    output_path = Path(base_dir) / experiment_name
    output_path.mkdir(parents=True, exist_ok=True)
    results: list[AnalysisResult] = [r[0] for r in overall_results]

    if not final:
        if results:
            write("tmp_analysis", results, AnalysisResult)
    else:
        if not retry_only:
            successes = [r for r in results if not r.error]
            if successes:
                write("analysis_report", successes, AnalysisResult)

        retry = [r for r in results if r.error]

        if tasks is not None:
            completed_urls = {r.github_url for r in results}
            all_task_urls = {t['github_url'] for t in tasks}
            not_completed = all_task_urls - completed_urls
            pending_urls = set(interrupt_state.get('pending', [])) if interrupt_state else set()
            in_progress_urls = not_completed - pending_urls

            for url in in_progress_urls:
                retry.append(_make_interrupted_result(url, "interrupted: in_progress"))
            for url in pending_urls:
                retry.append(_make_interrupted_result(url, "interrupted: pending"))

        if retry:
            write("retry_list", retry, AnalysisResult, False)

        if overall_results and not retry_only:
            stats: list[PullRequestStats]= [r[1] for r in overall_results]
            write("pull_requests_stats", stats, PullRequestStats)
            all_ratios: dict[str, list[RatioMetrics]] = defaultdict(list)
            for _,_,ratios in overall_results:
                for name, ratio in ratios.items():
                    all_ratios[name].append(ratio)
            for name, ratios in all_ratios.items():
                write(f"{name}_ratios", ratios, RatioMetrics)



def get_projects_to_retry(project_list_path: str, report_path: Path) -> list[str]:
    """Determines which projects to retry based on a previous report."""
    all_urls = read_urls_from_csv(project_list_path)
    if not all_urls:
        return []

    try:
        report_df = import_export.read_dataclasses_from_csv(report_path, AnalysisResult)
        analyzed_urls = {row.github_url for row in report_df}
    except FileNotFoundError:
        print(f"Report file not found at {report_path}. Retrying all projects.", file=sys.stderr)
        return list(all_urls)
    except Exception as e:
        print(f"Error reading report {report_path}: {e}. Retrying all projects.", file=sys.stderr)
        return list(all_urls)


    # 1. Projects in the input list but not in the report
    missing_urls = all_urls - analyzed_urls
    print(f"Found {len(missing_urls)} projects from the input list that are not in the report.")

    # 2. Projects with errors (excluding 404s)
    failed_urls = set()
    for row in report_df:
        if row.error and "404 Client Error: Not Found" not in row.error:
            failed_urls.add(row.github_url)
    print(f"Found {len(failed_urls)} projects with non-404 errors in the report.")

    projects_to_retry = list(missing_urls | failed_urls)
    print(f"Total projects to retry: {len(projects_to_retry)}")
    return projects_to_retry

def save_combined_results(
    new_results: list[OverallResults],
    original_report_path: Path,
    experiment_name: str,
    base_dir: str
):
    """Combines new results with an existing report and saves them."""
    if not new_results:
        print("No new results to save.")
        return

    exp_dir = Path(base_dir) / experiment_name

    # --- 1. Determine original file names and counts ---
    try:
        original_count = int(original_report_path.stem.split('_')[-1])
        base_name = original_report_path.stem.rsplit('_', 1)[0]
    except (ValueError, IndexError):
        print(f"Could not parse original count from {original_report_path.name}. Aborting save.", file=sys.stderr)
        return

    # --- 2. Prepare new data ---
    new_analysis_results = [r[0] for r in new_results]
    new_pr_stats = [r[1] for r in new_results]
    new_ratios_dict: dict[str, list[RatioMetrics]] = defaultdict(list)
    for _, _, ratios in new_results:
        for name, ratio in ratios.items():
            new_ratios_dict[name].append(ratio)

    # --- 3. Function to process each file type ---
    T = TypeVar("T")
    def process_file(
        base_fname: str,
        new_data: list[Any],
        data_class: type[T],
        is_analysis_report: bool = False
    ):
        original_file = exp_dir / f"{base_fname}_{original_count}.csv"
        if not original_file.exists():
            print(f"Warning: Original file {original_file.name} not found. Creating a new one.", file=sys.stderr)
            old_data = []
        else:
            try:
                old_data = import_export.read_dataclasses_from_csv(original_file, data_class)
            except Exception as e:
                print(f"Error reading old data from {original_file.name}: {e}. Skipping.", file=sys.stderr)
                return

        # For the main analysis report, filter out the retried projects from the old data
        if is_analysis_report:
            new_urls = {r.github_url for r in new_data}
            old_data = [r for r in old_data if r.github_url not in new_urls]

        combined_data = old_data + new_data
        new_count = len(combined_data)
        new_file = exp_dir / f"{base_fname}_{new_count}.csv"

        try:
            print(f"Writing {len(combined_data)} combined results to {new_file.name}...")
            import_export.write_dataclasses_to_csv(new_file, combined_data, data_class)
            if original_file.exists() and original_file != new_file:
                original_file.unlink() # remove old file
        except Exception as e:
            print(f"Error writing combined file {new_file.name}: {e}", file=sys.stderr)

    # --- 4. Process all file types ---
    process_file(base_name, new_analysis_results, AnalysisResult, is_analysis_report=True)
    process_file("pull_requests_stats", new_pr_stats, PullRequestStats)
    for ratio_name, ratio_data in new_ratios_dict.items():
        process_file(f"{ratio_name}_ratios", ratio_data, RatioMetrics)


def signal_handler(sig, frame):
    """Handle Ctrl+C to save progress and exit gracefully."""
    global shutdown_flag
    if not shutdown_flag:
        print('\nCtrl+C detected. The program will save progress and exit after current tasks complete.', file=sys.stderr)
        shutdown_flag = True
    # The main finally block will handle the saving.
    # We don't exit here immediately to allow run_parallel to finish gracefully.
    raise KeyboardInterrupt

def _report_sort_key(path: Path) -> int:
    try:
        return int(path.stem.split('_')[-1])
    except (ValueError, IndexError):
        return 0


def build_refresh_tasks(
    args,
    original_report_path: Path,
    exp_dir: Path,
    sample_urls: set[str],
    as_of,
    refresh_since,
) -> tuple[list[dict], dict[str, AnalysisResult]]:
    """Build (github_url, base_dir, watermark) tasks for --refresh.

    Per repo: W = min(state.json, inferred from cached CSVs, --refresh-since,
    experiment manifest). New URLs get a full analysis (watermark=None);
    repos whose cache is missing fall back to a full clone. Interrupted
    baseline rows have path="" — resolved from the newest earlier report
    with a non-empty path."""
    reset_min_rule_warnings()
    report_rows = import_export.read_dataclasses_from_csv(original_report_path, AnalysisResult)
    baseline: dict[str, AnalysisResult] = {}
    for row in report_rows:
        baseline[row.github_url] = row  # last wins

    manifest = read_experiment_manifest(exp_dir)
    manifest_w = None
    if manifest is not None:
        if manifest.get("analysis_period") == args.analysis_date:
            manifest_w = parse_iso(manifest.get("watermark"))
        else:
            print(
                f"manifest analysis_period {manifest.get('analysis_period')!r} != "
                f"--analysis-date {args.analysis_date!r}: ignoring manifest watermark",
                file=sys.stderr,
            )

    if not sample_urls:
        # refresh without an input/sample list: sample = the baseline repos
        sample_urls = set(baseline)

    if args.only_failed:
        if args.project_list:
            urls = set(get_projects_to_retry(args.project_list, original_report_path))
        else:
            # no input list: retry exactly the baseline's non-404 error rows
            urls = {
                u for u, r in baseline.items()
                if r.error and "404 Client Error: Not Found" not in r.error
            }
            # refresh mode: errored/interrupted rows are recorded in
            # retry_list.csv (the report keeps clean baseline rows)
            retry_list = exp_dir / "retry_list.csv"
            if retry_list.exists():
                try:
                    for r in import_export.read_dataclasses_from_csv(retry_list, AnalysisResult):
                        if r.error and "404 Client Error: Not Found" not in r.error:
                            urls.add(r.github_url)
                except Exception as e:
                    print(f"Warning: could not read {retry_list}: {e}", file=sys.stderr)
    elif args.project_list:
        urls = set(read_urls_from_csv(args.project_list))
    else:
        # refresh without input list: all repos in the baseline report
        urls = set(baseline)
    if not urls:
        # input list missing/empty: fall back to the baseline report's repos
        print("Input list empty or not found; refreshing all repos in the baseline report.", file=sys.stderr)
        urls = set(baseline)

    all_reports = sorted(exp_dir.glob('analysis_report_*.csv'), key=_report_sort_key, reverse=True)

    def resolve_path(url: str) -> str | None:
        row = baseline.get(url)
        if row and row.path:
            return row.path
        for rep in all_reports:  # newest first
            try:
                for r in import_export.read_dataclasses_from_csv(rep, AnalysisResult):
                    if r.github_url == url and r.path:
                        return r.path
            except Exception:
                continue
        return None

    tasks: list[dict] = []
    for url in sorted(urls):
        path = resolve_path(url)
        w = None
        base = args.output_dir
        if path and os.path.isdir(path):
            base = path
            w = resolve_watermark(Path(path), args.analysis_date, refresh_since)
            if manifest_w is not None:
                w = min(w, manifest_w) if w is not None else manifest_w
            cache_ok = (Path(path) / "files.txt").exists() or (Path(path) / "commit_list.csv").exists()
            if not cache_ok:
                print(f"{url}: cache CSVs missing, falling back to full analysis", file=sys.stderr)
                w = None
        # else: new URL -> full analysis into working/
        tasks.append({
            'github_url': url,
            'exp_name': args.experiment_name,
            'analysis_period': args.analysis_date,
            'sample': sample_urls,
            'base_dir': base,
            'resume': False,
            'discard_repos': args.discard_repos,
            'as_of': as_of,
            'refresh_since': refresh_since,
            'watermark': w,
        })
    print_min_rule_summary()
    return tasks, baseline


def shuffle_tasks(tasks: list[dict], seed: int) -> list[dict]:
    """Shuffle the task list in place, deterministically for a given seed.

    run_parallel submits all tasks to the executor up front, so order does not
    gate execution (a slow repo only occupies its own worker slot), but it
    decides which repos run in the first wave and which are left pending on a
    Ctrl+C. Shuffling spreads slow/failing repos (which cluster at the head of
    an alphabetically sorted list or of a retry list) across the whole run.
    """
    random.Random(seed).shuffle(tasks)
    return tasks


def read_urls_from_csv(filepath: str) -> set[str]:
    """Reads a set of URLs from a CSV file, assuming a 'github_url' column.
    If github_url is missing, reconstructs from 'project_name' or 'name' column."""
    if not os.path.exists(filepath):
        print(f"Error: Input file not found at {filepath}", file=sys.stderr)
        return set()

    urls: set[str] = set()
    try:
        with open(filepath, 'r', newline='', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)
            fieldnames = reader.fieldnames or []
            
            # Check available columns
            has_github_url = "github_url" in fieldnames
            has_project_name = "project_name" in fieldnames
            has_name = "name" in fieldnames
            
            if not has_github_url and not has_project_name and not has_name:
                print(f"Error: CSV file {filepath} must have 'github_url', 'project_name', or 'name' column", file=sys.stderr)
                return set()
            
            if not has_github_url:
                source_col = "project_name" if has_project_name else "name"
                print(f"Warning: 'github_url' column not found in {filepath}. Reconstructing from '{source_col}'.", file=sys.stderr)
            
            for row in reader:
                url = row.get('github_url')
                if url:
                    urls.add(url)
                else:
                    # Try project_name first, then name
                    project_name = row.get('project_name') if has_project_name else row.get('name')
                    if project_name:
                        reconstructed_url = f"https://github.com/{project_name}"
                        urls.add(reconstructed_url)
    except Exception as e:
        print(f"Error reading {filepath}: {e}", file=sys.stderr)
    return urls


def read_github_urls_and_paths(filepath: str) -> set[tuple[str, str]]:
    if not os.path.exists(filepath):
        print(f"Error: Input file not found at {filepath}", file=sys.stderr)
        return set()

    result:set[tuple[str,str]] = set()
    try:
        with open(filepath, newline='', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)
            required_cols = {"github_url", "path"}
            if not required_cols.issubset(reader.fieldnames or []):
                print(f"Error: CSV file {filepath} must have columns: {required_cols}", file=sys.stderr)
                return set()

            for row in reader:
                url = row.get("github_url")
                path = row.get("path")
                if url and path:
                    result.add((url, path))

    except Exception as e:
        print(f"Error reading {filepath}: {e}", file=sys.stderr)

    return result


def analysis_worker(task: dict[str, Any]) -> OverallResults:
     """
     Worker function that records timing and calls the main analysis function.
     """
     analyzer = RepoAnalyzer(
         exp_name=task['exp_name'],
         github_url=task['github_url'],
         analysis_period=task['analysis_period'],
         sample=task['sample'],
         base_dir=task['base_dir'],
         resume=task['resume'],
         discard_repos=task.get('discard_repos', False),
         as_of=task.get('as_of'),
         refresh_since=task.get('refresh_since'),
         watermark=task.get('watermark'),
     )
     return analyzer.do_analysis()

def get_classification_dir(result: AnalysisResult) -> str:
    """Determines the classification directory based on the analysis status."""
    if result.error:
        return "analysis_error"

    if result.tool_use and result.commit_use:
        return "tool_commit_adopters"
    elif result.tool_use:
        return "tool_only_adopters"
    elif result.ignored_tools and result.commit_use:
        return "ignored_tools_commit_adopters"
    elif result.commit_use:
        return "commit_only_adopters"
    elif result.ignored_tools:
        return "ignored_tools_only_adopters"
    elif result.former_tool_use:
        # had tool matches in a previous run, none visible at HEAD anymore
        return "no_longer_visible_adopters"
    else:
        return "non_adopters"

def main():
    """Main function to parse arguments and run analysis."""
    signal.signal(signal.SIGINT, signal_handler)

    parser = argparse.ArgumentParser(description="Run the data analysis experiment")
    parser.add_argument("positional", nargs='*', help="project_list [sample_list] experiment_name — with --refresh, either just EXPERIMENT, or the experiment directory itself: run.py ../temp/new_600 --refresh ...")
    parser.add_argument('--max-workers', type=int, default=os.cpu_count(), help="Number of projects to process in parallel.")
    parser.add_argument('--analysis-date', type=str, default='2025-01-01', help="Default start of analysis date in YYYY-MM-DD format.")
    parser.add_argument('--output-dir', type=str, default=None, help="Base directory for experiment output (default: ../temp; with '--refresh DIR', the parent of DIR).")
    parser.add_argument("--analyze-all", action="store_true", help="Analyze all projects, not just a sample. If set, sample_list is optional and defaults to project_list.")
    parser.add_argument("--resume", action="store_true",help="Resume the analysis")
    parser.add_argument("--retry", action="store_true", help="Retry failed or missing projects from a previous run.")
    parser.add_argument("--refresh", action="store_true", help="Incremental refresh: reuse each repo's cached data up to its watermark W and fetch only the new window [W, T].")
    parser.add_argument("--only-failed", action="store_true", help="With --refresh: only re-fetch repos missing or errored in the baseline report.")
    parser.add_argument("--discard-repos", action="store_true", help="Delete cloned repositories after analysis to save disk space (only for early-april experiment).")
    parser.add_argument("--refresh-since", type=str, default=None, help="Bootstrap watermark floor (YYYY-MM-DD) for incremental refreshes of repos without state.json, e.g. the September-2026 run. Effective W = min(state.json, inferred from cached CSVs, this value).")
    parser.add_argument("--as-of", type=str, default=None, help="Pretend 'now' is this date/datetime (YYYY-MM-DD or ISO 8601) so refreshes are reproducible. Defaults to the run start time.")
    parser.add_argument("--task-shuffle-seed", type=int, default=0, help="Shuffle the task order with this seed before analysis (default 0) so slow/failing repos are spread across the run. Same seed = same order, so resumed runs are reproducible. Pass a negative value to keep the original (input/alphabetical) order.")

    args = parser.parse_args()

    # positional layout: project_list [sample_list] experiment_name;
    # with --refresh, a single positional is just the experiment name
    p = args.positional
    if len(p) > 3:
        parser.error("too many positional arguments (expected: project_list [sample_list] experiment_name)")
    if args.refresh and len(p) == 1 and os.path.isdir(p[0]):
        # single positional that is a directory: it IS the experiment dir
        exp_dir = Path(p[0]).resolve()
        args.project_list, args.sample_list, args.experiment_name = None, None, exp_dir.name
        if args.output_dir is None:
            args.output_dir = str(exp_dir.parent)
    elif args.refresh and len(p) == 1:
        args.project_list, args.sample_list, args.experiment_name = None, None, p[0]
    elif len(p) == 3:
        args.project_list, args.sample_list, args.experiment_name = p
    elif len(p) == 2:
        args.project_list, args.sample_list, args.experiment_name = p[0], None, p[1]
    else:
        args.project_list, args.sample_list, args.experiment_name = (p + [None, None, None])[:3]
    del args.positional
    if not args.experiment_name:
        parser.error("experiment_name is required")
    if args.output_dir is None:
        args.output_dir = '../temp'

    try:
        as_of = parse_date_arg(args.as_of) if args.as_of else datetime.now(timezone.utc)
        refresh_since = parse_date_arg(args.refresh_since) if args.refresh_since else None
    except ValueError as e:
        parser.error(f"invalid --as-of/--refresh-since value: {e}")

    # Determine sample list
    if not args.project_list and not args.refresh:
        print("Error: project_list is required unless --refresh is specified", file=sys.stderr)
        return

    if args.analyze_all:
        if not args.sample_list:
            args.sample_list = args.project_list
    elif not args.sample_list and not args.refresh:
        print("Error: sample_list is required unless --analyze-all is specified", file=sys.stderr)
        return

    sample_urls = read_urls_from_csv(args.sample_list) if args.sample_list else set()
    tasks = []
    original_report_path = None
    baseline: dict[str, AnalysisResult] = {}


    if args.retry or args.resume or args.refresh:
        # find which report to start with
        exp_dir = Path(args.output_dir) / args.experiment_name
        original_report_path = find_and_select_report(exp_dir)
        if not original_report_path:
            return

        if args.refresh:
            tasks, baseline = build_refresh_tasks(
                args, original_report_path, exp_dir, sample_urls, as_of, refresh_since
            )
            if not tasks:
                print("No projects to refresh. Exiting.")
                return
        elif args.retry:
            project_urls = get_projects_to_retry(args.project_list, original_report_path)
            if not project_urls:
                print("No projects to retry. Exiting.")
                return
            tasks = [
                {
                    'github_url': url,
                    'exp_name': args.experiment_name,
                    'analysis_period': args.analysis_date,
                    'sample': sample_urls,
                    'base_dir': args.output_dir,
                    'resume': False, # Retry a fresh analysis for the selected projects, unlike resume
                    'discard_repos': args.discard_repos,
                    'as_of': as_of,
                    'refresh_since': refresh_since,
                }
                for url in project_urls
            ]
        else: # we resume
            project_urls_paths = list(read_github_urls_and_paths(str(original_report_path)))
            tasks = [
                {
                    'github_url': url,
                    'exp_name': args.experiment_name,
                    'analysis_period': args.analysis_date,
                    'sample': sample_urls,
                    'base_dir':path,
                    'resume': True, # we don't download stuff
                    'as_of': as_of,
                    'refresh_since': refresh_since,
                }
                for url, path in project_urls_paths
            ]

    else:
        project_urls = list(read_urls_from_csv(args.project_list))

        if not project_urls:
            print("No projects to analyze. Exiting.")
            return

        tasks = [
            {
                'github_url': url,
                'exp_name': args.experiment_name,
                'analysis_period': args.analysis_date,
                'sample': sample_urls,
                'base_dir': args.output_dir,
                'resume': False,
                'discard_repos': args.discard_repos,
                'as_of': as_of,
                'refresh_since': refresh_since,
            }
            for url in project_urls
        ]

    def result_callback(results: tuple[AnalysisResult, PullRequestStats, RatioMetrics]):
        """
            Appends a result, moves the output dir, and saves progress.
            We move into subdirectories only one the first run,
            not if we resume the analysis to recompute metrics.
        """
        if not results:
            return

        result, stats, ratio = results
        classification = get_classification_dir(result)
        old_path = Path(result.path)

        # We also do this for args.retry
        if old_path.exists() and not args.resume:
            repo_name = old_path.name
            # remove /working/dirname
            exp_path = old_path.parent.parent

            new_parent_dir = exp_path / classification
            new_parent_dir.mkdir(parents=True, exist_ok=True)
            new_path = new_parent_dir / repo_name

            # refresh: repos that keep their class are already in place —
            # only move on a class change (or from working/)
            if new_path.resolve() != old_path.resolve():
                try:
                    # If the destination already exists (e.g., from a previous run), remove it.
                    if new_path.exists():
                        shutil.rmtree(new_path)

                    shutil.move(str(old_path), str(new_path))

                    result.path = str(new_path)
                    new_log_path = new_path / Path(result.log_path).name
                    result.log_path = str(new_log_path)

                except Exception as e:
                    print(f"Error moving directory for {repo_name} from {old_path} to {new_path}: {e}", file=sys.stderr)
                    # Keep original result if move fails

        # refresh: keep the sampled flag from the baseline report
        if args.refresh and result.github_url in baseline:
            result.sampled = baseline[result.github_url].sampled

        analysis_results.append((result, stats, ratio))
        if not args.resume and len(analysis_results) > 0 and len(analysis_results) % 500 == 0:
            print(f"\n--- Reached {len(analysis_results)} projects. Checking rate limits ... ---")
            GITHUB_API.print_rate_limit_status()


        if len(analysis_results) > 0 and len(analysis_results) % 25000 == 0:
            print(f"\n--- Reached {len(analysis_results)} projects. Saving intermediate results... ---")
            save_results_to_csv(list(analysis_results), args.experiment_name, args.resume, args.output_dir)
            print(f"\n--- Intermediate save complete. Resuming analysis... ---")

    if args.task_shuffle_seed >= 0:
        shuffle_tasks(tasks, args.task_shuffle_seed)
        print(f"Shuffled {len(tasks)} tasks (seed={args.task_shuffle_seed}).")
    else:
        print(f"Keeping original task order ({len(tasks)} tasks).")

    try:
        print(f"Starting analysis with {args.max_workers} workers... Press Ctrl+C to interrupt and save progress.")
        interrupt_state = {}
        _ = run_parallel(
            worker_func=analysis_worker,
            tasks=tasks,
            max_workers=args.max_workers,
            executor_type='process' if args.resume else 'thread',
            description=f"Analyzing {len(tasks)} projects",
            result_callback=result_callback,
            interrupt_state=interrupt_state
        )
    except Exception as e:
        print(f"An unexpected error occurred during parallel execution: {e}", file=sys.stderr)
    finally:
        if shutdown_flag:
            print("Analysis interrupted.")
        else:
            print("Analysis run finished.")

        if args.retry and original_report_path:
            save_combined_results(analysis_results, original_report_path, args.experiment_name, args.output_dir)
        elif args.refresh and original_report_path:
            # successes replace their baseline rows in the combined report;
            # errored/interrupted repos go to retry_list for the next refresh
            ok = [r for r in analysis_results if not r[0].error]
            save_combined_results(ok, original_report_path, args.experiment_name, args.output_dir)
            # pass all results, not just failures: save_results_to_csv derives
            # "not completed" as all tasks minus the urls it receives, so passing
            # only failures would mark every succeeded repo as interrupted
            save_results_to_csv(analysis_results, args.experiment_name, False, args.output_dir,
                                final=True, tasks=tasks, interrupt_state=interrupt_state,
                                retry_only=True)
        else:
            save_results_to_csv(analysis_results, args.experiment_name, args.resume, args.output_dir, final=True, tasks=tasks, interrupt_state=interrupt_state)

        # Watermark-last: write the experiment manifest only after the report
        # was saved and the run was not interrupted, so the next --refresh
        # needs no argument and a crash simply re-fetches the window.
        if not shutdown_flag and tasks:
            write_experiment_manifest(
                Path(args.output_dir) / args.experiment_name,
                args.analysis_date,
                as_of,
            )

if __name__ == "__main__":
    main()
