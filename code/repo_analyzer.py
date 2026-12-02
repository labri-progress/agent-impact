from __future__ import annotations

import os
import shutil
import traceback
from collections import defaultdict
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta, timezone
from pathlib import Path

from compute_metrics import (
    RatioMetrics,
    classify_commits_classified_prs,
    compute_all_ratios,
    empty_ratio_metrics,
)
from find_tools import (
    ToolMetrics,
    ToolResult,
    encode_path,
    find_gitignore_matches,
    find_repo_tools,
    get_file_list,
    get_gitignore_file_tools,
    read_file_list,
    tool_file_stats,
    tool_file_stats_refresh,
    write_file_list,
)
from get_pull_requests import get_pull_requests
from heuristics import is_commit_adopter
from pr_merge_types import ClassifiedPR, PullRequestStats, analyze_pr_merges, empty_pr_stats
from tag_commits import CommitTagger
from utils import cloning, logging, watermark
from utils.data import Author, BasePullRequest, LogCommit, PRCommit, PullRequest
from utils.github import (
    GITHUB_API,
    get_repo_name_from_url,
    is_transient_error,
    parse_github_url,
)
from utils.import_export import (
    merge_dataclasses_to_csv,
    read_dataclasses_from_csv,
    write_dataclasses_to_csv,
)
from utils.metrics import AuthorType, CommitStats, FileStats
from utils.repository import GitRepository


# Utility functions (can remain outside the class or be static methods)
def ensure(dir: Path) -> Path:
    dir.mkdir(parents=True, exist_ok=True)
    return dir


@dataclass
class CachedFileStat(FileStats):
    commit_sha: str = ""


def flatten_file_stats(commit_stats: list[CommitStats]) -> list[CachedFileStat]:
    """Flatten CommitStats file stats, tagging each row with its commit sha.

    Rows read back from the cache are already CachedFileStat (they carry
    commit_sha), so the sha is set on the dict — passing it as a keyword
    alongside **asdict(fs) raises "multiple values for commit_sha".
    """
    out: list[CachedFileStat] = []
    for stat in commit_stats:
        for fs in stat.file_stats:
            d = asdict(fs)
            d["commit_sha"] = stat.commit.sha
            out.append(CachedFileStat(**d))
    return out


@dataclass
class StatSummary(LogCommit):
    auth_type: AuthorType
    tool: str

    @classmethod
    def from_log_commit(
        cls, auth_type: AuthorType, tool: str, other: LogCommit
    ) -> StatSummary:
        log_commit_dict = {f.name: getattr(other, f.name) for f in fields(other)}
        return cls(**log_commit_dict, auth_type=auth_type, tool=tool)

    @classmethod
    def from_stats(cls, stats: CommitStats) -> StatSummary:
        return cls.from_log_commit(
            auth_type=stats.type, tool=stats.tool, other=stats.commit
        )


@dataclass
class AdoptionDate:
    tool: str
    adoption: datetime


def get_earliest_timestamps(
    metrics: list[ToolMetrics], commit_stats: list[CommitStats]
) -> tuple[datetime | None, list[AdoptionDate]]:
    """
    Alternative implementation using defaultdict to collect all timestamps
    per tool, then find the minimum.
    """
    timestamps_by_tool: dict[str, list[datetime]] = defaultdict(list)

    # Collect all timestamps for each tool
    for metric in metrics:
        timestamps_by_tool[metric.tool].append(metric.added_timestamp)

    for stat in commit_stats:
        if stat.type == "AI":
            timestamps_by_tool[stat.tool].append(stat.commit.date)

    if "followup" in timestamps_by_tool:
        del timestamps_by_tool["followup"]

    # Find minimum timestamp for each tool
    adoption_dates = [
        AdoptionDate(tool, min(timestamps))
        for tool, timestamps in timestamps_by_tool.items()
    ]

    if not adoption_dates:
        return None, []

    earliest_adoption = min(adoption_dates, key=lambda a: a.adoption)
    return earliest_adoption.adoption, adoption_dates


@dataclass
class AnalysisResult:
    github_url: str
    path: str
    log_path: str
    tool_use: bool
    commit_use: bool
    ignored_tools: bool
    adoption_date: datetime | None
    last_file_change: datetime | None
    ratio: float | None
    adoption_ratio: float | None
    since_adoption_commits: int | None
    recent_ratio: float | None
    recent_commits: int | None
    sampled: bool
    duration: timedelta
    error: str
    # True when the repo had tool matches in a previous run but none are
    # visible at HEAD anymore (classified no_longer_visible_adopters)
    former_tool_use: bool = False


OverallResults = tuple[AnalysisResult, PullRequestStats, dict[str, RatioMetrics]]


class RepoAnalyzer:
    github_url: str
    analysis_period: str
    sample: set[str]
    output_dir: Path
    resume: bool

    def __init__(
        self,
        exp_name: str,
        github_url: str,
        base_dir: str,
        analysis_period: str = "2025-08-01",
        sample: set[str] = set(),
        resume: bool = False,
        just_heuristics: bool = False,
        discard_repos: bool = False,
        as_of: datetime | None = None,
        refresh_since: datetime | None = None,
        watermark: datetime | None = None,
    ):
        self.github_url = github_url
        self.analysis_period = analysis_period
        self.sample = sample
        self.discard_repos = discard_repos
        # as_of: pretend "now" is this time (reproducible refreshes, --as-of);
        # refresh_since: CLI watermark floor when the repo has no state.json;
        # watermark: resolved W for this repo — when set, we are in refresh
        # mode and clones/queries cover only the window [W, T].
        self.as_of = as_of
        self.refresh_since = refresh_since
        self.watermark = watermark
        # when True, assume all the base data is there to resume the analysis
        self.resume = resume
        # set by the pushed_at screen: no pushes since the watermark, so the
        # refresh window is empty and the window clone/merge can be skipped
        self.no_pushes_since_watermark = False
        # when True, assume all the external data (from github, from repos) is there
        # and re-run the analysis with changes to the heuristics, creating new files of the files depending on the heuristics
        self.just_heuristics = resume
        if resume or just_heuristics or watermark is not None:
            # refresh reuses the repo's existing directory (a6w passes its path)
            self.output_dir = ensure(Path(base_dir))
        else:
            self.output_dir = ensure(
                Path(base_dir)
                / exp_name
                / "working"
                / get_repo_name_from_url(self.github_url)
            )

    def log_file(self) -> Path:
        return self.output_dir / "analysis.log"

    def clone_dir(self) -> Path:
        return ensure(self.output_dir / "clones")

    def _write_csv(self, path: Path, objects: list, cls, key_fn=None) -> None:
        """Write a per-repo CSV. In refresh mode (watermark set) merge with the
        old file by key so re-fetched windows are idempotent; otherwise
        overwrite (fresh full runs, just_heuristics re-matches)."""
        if key_fn is not None and self.watermark is not None:
            merge_dataclasses_to_csv(path, objects, cls, key_fn)
        else:
            write_dataclasses_to_csv(path, objects, cls)

    def _clone_since(self) -> str:
        """Window start for clones. In refresh mode: W minus a 1-day overlap
        (the overlap day is absorbed by sha-dedup when merging). Full runs
        keep the historical behavior (analysis_period for the numstat clone,
        full history for the partial clone)."""
        if self.watermark is not None:
            return (self.watermark - timedelta(days=1)).date().isoformat()
        return self.analysis_period

    def pr_dir(self) -> Path:
        return ensure(self.output_dir / "pull_requests")

    def tool_dir(self) -> Path:
        return ensure(self.output_dir / "tools")

    def _ensure_clone(self, clone_path: Path, **clone_kwargs) -> GitRepository:
        """Return a valid clone at clone_path, re-cloning if the existing dir
        is a broken leftover (e.g. from a killed clone in a previous run)."""
        if os.path.exists(clone_path) and not cloning.is_valid_clone(clone_path):
            logging.warning(f"removing invalid existing clone at {clone_path}")
            shutil.rmtree(clone_path, ignore_errors=True)
        if not os.path.exists(clone_path):
            success = cloning.clone_repo(self.github_url, clone_path, **clone_kwargs)
            logging.info(f"cloning result: {success}")
        return GitRepository(clone_path)

    def partial_clone_repo(self) -> GitRepository:
        clone_path = self.clone_dir() / "partial"
        if not os.path.exists(clone_path) or not cloning.is_valid_clone(clone_path):
            logging.info("starting partial cloning")
            # refresh mode: window clone (blob:none, shallow-since=W-1d);
            # full runs: full partial clone as before
            shallow_since = self._clone_since() if self.watermark is not None else None
            return self._ensure_clone(
                clone_path,
                shallow_since=shallow_since, partial=True, no_checkout=True,
            )
        return GitRepository(clone_path)

    def shallow_clone_repo(self) -> GitRepository:
        clone_path = self.clone_dir() / "shallow"
        if not os.path.exists(clone_path) or not cloning.is_valid_clone(clone_path):
            logging.info("starting shallow cloning")
            return self._ensure_clone(
                clone_path,
                shallow_since=self._clone_since(),
                no_checkout=True,
            )
        return GitRepository(clone_path)

    def _analyze_repo_for_files(self) -> list[ToolMetrics]:
        logging.info(f"Starting analysis for {self.github_url}")
        if self.watermark is not None:
            return self._analyze_repo_for_files_refresh()
        if self.just_heuristics:
            file_list = read_file_list(self.output_dir / "files.txt")
        else:
            file_list = get_file_list(self.github_url)
        if file_list:
            write_file_list(self.output_dir / "files.txt", file_list)
        tool_results = find_repo_tools(file_list)

        if tool_results:
            tool_path = self.tool_dir()
            write_dataclasses_to_csv(
                tool_path / "tool_files.csv", tool_results, ToolResult
            )

            repo = self.partial_clone_repo()
            tool_stats = tool_file_stats(repo, tool_results, tool_path)
            write_dataclasses_to_csv(
                tool_path / "tool_metrics.csv", tool_stats, ToolMetrics
            )
            return tool_stats

        return []

    def _analyze_repo_for_files_refresh(self) -> list[ToolMetrics]:
        """Refresh mode: diff the HEAD file list against the cached files.txt.

        - added paths: new tool matches, history from the window clone
        - kept paths: cached added_timestamp preserved, stats updated from
          the window clone + blob at HEAD (tool_file_stats_refresh)
        - removed paths that were tool matches: rows are KEPT with
          present_at_head=False / first_missing_at=T (former adopters)
        tool_files.csv / tool_metrics.csv hold the full ever-matched set;
        files.txt is replaced wholesale by the new HEAD list after the diff.
        Returns only the metrics still present at HEAD (drives tool_use).
        """
        files_txt = self.output_dir / "files.txt"
        old_files = read_file_list(files_txt) if os.path.exists(files_txt) else []
        new_files = get_file_list(self.github_url)
        _ = old_files  # old list only needed for the diff via old_matches below

        tool_path = self.tool_dir()
        tool_files_csv = tool_path / "tool_files.csv"
        tool_metrics_csv = tool_path / "tool_metrics.csv"
        old_matches: dict[str, ToolResult] = {}
        if os.path.exists(tool_files_csv):
            old_matches = {
                tr.file_path: tr
                for tr in read_dataclasses_from_csv(tool_files_csv, ToolResult)
            }
        old_metrics_by_snap: dict[str, ToolMetrics] = {}
        if os.path.exists(tool_metrics_csv):
            old_metrics_by_snap = {
                Path(tm.file_path).name: tm
                for tm in read_dataclasses_from_csv(tool_metrics_csv, ToolMetrics)
            }

        def old_metric_for(tr: ToolResult) -> ToolMetrics | None:
            return old_metrics_by_snap.get(f"{tr.tool}_{encode_path(tr.file_path)}")

        new_matches = {tr.file_path: tr for tr in find_repo_tools(new_files)}
        old_paths, new_paths = set(old_matches), set(new_matches)
        added_paths = new_paths - old_paths
        removed_paths = old_paths - new_paths
        kept_paths = new_paths & old_paths
        as_of = self.as_of or datetime.now(timezone.utc)

        repo = self.partial_clone_repo()  # window clone in refresh mode
        kept_metrics = {p: old_metric_for(old_matches[p]) for p in kept_paths}
        added_results = [new_matches[p] for p in added_paths]
        tool_stats = tool_file_stats_refresh(
            repo, kept_metrics, added_results, tool_path, as_of
        )

        # removed tool paths: keep the ever-matched rows, flagged not-at-HEAD,
        # and move the content snapshot to tools/deleted/ (kept for manual
        # inspection; the location says the file is gone at HEAD)
        deleted_dir = tool_path / "deleted"
        for p in removed_paths:
            tr = old_matches[p]
            tr.present_at_head = False
            m = old_metric_for(tr)
            if m is not None:
                m.present_at_head = False
                if m.first_missing_at is None:
                    m.first_missing_at = as_of
                src = tool_path / Path(m.file_path).name
                if src.exists():
                    deleted_dir.mkdir(parents=True, exist_ok=True)
                    dest = deleted_dir / src.name
                    if dest.exists():
                        dest.unlink()
                    shutil.move(str(src), str(dest))
                    m.file_path = str(dest)
                tool_stats.append(m)
        # a path that reappeared at HEAD: drop any stale deleted/ snapshot
        for m in tool_stats:
            if m.present_at_head:
                stale = deleted_dir / Path(m.file_path).name
                if stale.exists():
                    stale.unlink()

        all_results = [new_matches[p] for p in sorted(new_paths)] + [
            old_matches[p] for p in sorted(removed_paths)
        ]
        # both CSVs hold the full ever-matched set -> overwrite, not merge
        write_dataclasses_to_csv(tool_files_csv, all_results, ToolResult)
        write_dataclasses_to_csv(tool_metrics_csv, tool_stats, ToolMetrics)
        write_file_list(files_txt, new_files)
        logging.info(
            f"refresh tool files: {len(added_paths)} added, {len(kept_paths)} kept, "
            f"{len(removed_paths)} removed (kept as not-at-HEAD)"
        )
        return [m for m in tool_stats if m.present_at_head]

    def _read_tool_metrics(self) -> list[ToolMetrics]:
        tool_path = self.tool_dir()
        tool_file = tool_path / "tool_metrics.csv"
        logging.info(f"reading file: {tool_file}")
        if os.path.exists(tool_file):
            logging.info("file found")
            tool_stats: list[ToolMetrics] = read_dataclasses_from_csv(
                tool_file, ToolMetrics
            )
            logging.info(f"found {len(tool_stats)} tool stats")
            return tool_stats
        return []

    def analyze_repo_for_files(self) -> list[ToolMetrics]:
        if self.resume:
            return self._read_tool_metrics()
        return self._analyze_repo_for_files()

    def _read_gitignore_matches(self) -> list[ToolMetrics]:
        tool_path = self.tool_dir()
        # must match the name written in _analyze_repo_gitignore
        tool_file = tool_path / "tool_ignored_files.csv"
        logging.info(f"reading file: {tool_file}")
        if os.path.exists(tool_file):
            logging.info("file found")
            tool_stats: list[ToolMetrics] = read_dataclasses_from_csv(
                tool_file, ToolMetrics
            )
            logging.info(f"found {len(tool_stats)} tool stats")
            return tool_stats
        return []

    def _analyze_repo_gitignore(self) -> list[ToolMetrics]:
        tool_path = self.tool_dir()
        if self.just_heuristics:
            # the cache is a ToolMetrics CSV; re-match from the stored paths
            cache_file = tool_path / "tool_ignored_files.csv"
            cached = (
                read_dataclasses_from_csv(cache_file, ToolMetrics)
                if os.path.exists(cache_file)
                else []
            )
            ignored_file_lines = [m.file_path for m in cached]
            ignore_matches = find_gitignore_matches(ignored_file_lines, tool_path)
        else:
            ignore_matches = get_gitignore_file_tools(self.github_url, tool_path)
        if ignore_matches:
            write_dataclasses_to_csv(
                tool_path / "tool_ignored_files.csv", ignore_matches, ToolMetrics
            )
        return ignore_matches

    def analyze_repo_gitignore(self) -> list[ToolMetrics]:
        if self.resume:
            return self._read_gitignore_matches()
        return self._analyze_repo_gitignore()

    def _analyze_repo_for_commits(self) -> tuple[list[PullRequest], list[LogCommit]]:

        logging.info("getting pull requests from github repo")
        if self.watermark is not None:
            # refresh mode: bounded, reproducible window [W, T] via the
            # server-side filterBy since/until (QUERY_DATE)
            since = self.watermark.isoformat()
            until = (self.as_of or datetime.now(timezone.utc)).isoformat()
            prs = get_pull_requests(self.github_url, since, until_date=until)
        else:
            prs = get_pull_requests(self.github_url, self.analysis_period)
        logging.info(f"got {len(prs)} pull requests")
        logging.info("getting commits from first clone log")
        repo = self.partial_clone_repo()
        start_date = (
            self.watermark.replace(tzinfo=None)
            if self.watermark is not None
            else datetime.fromisoformat(self.analysis_period)
        )
        commits = repo.get_commit_info(include_merges=True, start_date=start_date)
        logging.info(f"got {len(commits)} commits")

        csv_prs = [BasePullRequest.from_subclass(pr) for pr in prs]
        # refresh: merge by PR number, re-fetched PRs win (fresher updated_at)
        self._write_csv(
            self.pr_dir() / "pr_list.csv", csv_prs, BasePullRequest,
            key_fn=lambda p: p.number,
        )
        logging.info(f"wrote {len(prs)} pull requests")
        # refresh: merge by sha
        self._write_csv(
            self.output_dir / "commit_list.csv", commits, LogCommit,
            key_fn=lambda c: c.sha,
        )
        logging.info(f"wrote {len(commits)} commits")

        all_pr_commits: list[PRCommit] = []
        for pr in prs:
            all_pr_commits.extend(pr.commits)
        # refresh: merge by (pr_number, sha)
        self._write_csv(
            self.pr_dir() / "pr_commits.csv", all_pr_commits, PRCommit,
            key_fn=lambda c: (c.pr_number, c.sha),
        )
        logging.info(f"wrote {len(all_pr_commits)}  PR commits")

        return prs, commits

    def _read_pr_commits(self) -> tuple[list[PullRequest], list[LogCommit]]:
        dir_path = self.pr_dir()

        pr_list_path = dir_path / "pr_list.csv"
        pr_list: list[BasePullRequest] = []
        logging.info(f"reading file: {pr_list_path}")
        if os.path.exists(pr_list_path):
            logging.info("file found")
            pr_list = read_dataclasses_from_csv(pr_list_path, BasePullRequest)
            logging.info(f"found {len(pr_list)} PRs")

        pr_commits: list[PRCommit] = []
        pr_commits_path = dir_path / "pr_commits.csv"
        logging.info(f"reading file: {pr_commits_path}")
        if os.path.exists(pr_commits_path):
            logging.info("file found")
            pr_commits = read_dataclasses_from_csv(pr_commits_path, PRCommit)
            logging.info(f"found {len(pr_commits)} PR commits")

        commit_list_path = self.output_dir / "commit_list.csv"
        commit_list: list[LogCommit] = []
        logging.info(f"reading file: {commit_list_path}")
        if os.path.exists(commit_list_path):
            logging.info("file found")
            commit_list = read_dataclasses_from_csv(commit_list_path, LogCommit)
            logging.info(f"found {len(commit_list)} Log commits")

        prs: list[PullRequest] = [
            PullRequest.from_superclass(bpr, pr_commits) for bpr in pr_list
        ]
        return prs, commit_list

    def analyze_repo_for_commits(self) -> tuple[list[PullRequest], list[LogCommit]]:
        if self.resume or self.just_heuristics:
            return self._read_pr_commits()
        return self._analyze_repo_for_commits()

    def _write_commit_stats_to_cache(self, commit_stats: list[CommitStats]):
        """Flattens and writes CommitStats to two CSV files for caching."""
        main_stats = [StatSummary.from_stats(stat) for stat in commit_stats]
        file_stats = flatten_file_stats(commit_stats)

        # refresh: merge by sha / (commit_sha, path)
        self._write_csv(
            self.output_dir / "commit_stats_main.csv", main_stats, StatSummary,
            key_fn=lambda s: s.sha,
        )
        self._write_csv(
            self.output_dir / "commit_stats_files.csv", file_stats, CachedFileStat,
            key_fn=lambda fs: (fs.commit_sha, fs.path),
        )
        logging.info(
            f"Wrote {len(main_stats)} commits and {len(file_stats)} file changes to cache."
        )

    def _read_commit_stats_from_cache(self) -> list[CommitStats] | None:
        """Reads and reconstructs CommitStats from cached CSV files."""
        main_path = self.output_dir / "commit_stats_main.csv"
        files_path = self.output_dir / "commit_stats_files.csv"

        if not main_path.exists() or not files_path.exists():
            return None

        main_stats: list[StatSummary] = read_dataclasses_from_csv(
            main_path, StatSummary
        )
        file_stats: list[CachedFileStat] = read_dataclasses_from_csv(
            files_path, CachedFileStat
        )

        # Group file stats by commit sha for efficient lookup
        files_by_commit = defaultdict(list)
        for fs in file_stats:
            files_by_commit[fs.commit_sha].append(fs)

        # Reconstruct CommitStats objects
        reconstructed_stats = []
        for main_stat in main_stats:
            commit_fields = {f.name for f in fields(LogCommit)}
            commit_data = {
                k: v for k, v in asdict(main_stat).items() if k in commit_fields
            }

            # Manually reconstruct Author objects, as they are read as dicts
            if "author" in commit_data and isinstance(commit_data["author"], dict):
                commit_data["author"] = Author(**commit_data["author"])
            if "co_authors" in commit_data and isinstance(
                commit_data["co_authors"], list
            ):
                commit_data["co_authors"] = [
                    Author(**a) for a in commit_data["co_authors"]
                ]

            commit = LogCommit(**commit_data)
            reconstructed_stats.append(
                CommitStats(
                    commit=commit,
                    type=main_stat.auth_type,
                    tool=main_stat.tool,
                    file_stats=files_by_commit.get(main_stat.sha, []),
                )
            )
        return reconstructed_stats

    def _merge_window_commit_stats(
        self,
        classified_prs: list[ClassifiedPR],
        old_stats: list[CommitStats],
    ) -> list[CommitStats]:
        """Refresh mode: classify only the window's commits (window shallow
        clone), then merge with the cached stats by sha. Old commits referenced
        by PRs updated since W are reclassified via commit_mapping; merge
        commits newly covered by an updated PR are dropped, mirroring
        classify_commits_classified_prs."""
        repo = self.shallow_clone_repo()
        all_stats = repo.get_commit_stats(
            all_branches=False, include_merges=True, filter_orphan_commits=True
        )
        new_stats = classify_commits_classified_prs(all_stats, classified_prs)

        tagger = CommitTagger(similarity_threshold=0.4)
        merged = {s.commit.sha: s for s in old_stats}
        remove: set[str] = set()
        for cl_pr in classified_prs:
            for hash, typetool in tagger.process_pr(cl_pr.pr).items():
                mapped = cl_pr.commit_mapping.get(hash, hash)
                if mapped in merged:
                    merged[mapped].update_type(typetool)
            match cl_pr.merge_type:
                case "rebase" | "merge" | "partial-rebase" | "merge (fast-forward)":
                    remove.add(cl_pr.pr.merge_commit_sha)
                case _:
                    pass
        for s in new_stats:
            merged[s.commit.sha] = s
        result = [s for sha, s in merged.items() if sha not in remove]
        logging.info(
            f"window merge: {len(new_stats)} new/updated commits, "
            f"{len(remove)} merge commits removed, total {len(result)}"
        )
        return result

    def compute_adoption_and_metrics(
        self,
        pull_requests: list[PullRequest],
        commits: list[LogCommit],
        tool_results: list[ToolMetrics],
    ) -> tuple[datetime | None, PullRequestStats, dict[str, RatioMetrics]]:
        logging.info("computing commit stats")

        commit_stats: list[CommitStats] | None = None
        refresh = self.watermark is not None
        if self.resume or refresh:
            commit_stats = self._read_commit_stats_from_cache()

        if commit_stats is None:
            logging.info("Cache miss or not resuming. Computing commit stats from git.")
            classified_prs, summary = analyze_pr_merges(pull_requests, commits, 50)
            repo = self.shallow_clone_repo()
            all_stats = repo.get_commit_stats(
                all_branches=False, include_merges=True, filter_orphan_commits=True
            )
            commit_stats = classify_commits_classified_prs(all_stats, classified_prs)
            self._write_commit_stats_to_cache(commit_stats)
        elif refresh and not self.no_pushes_since_watermark:
            logging.info(f"Refresh: merging window classification into {len(commit_stats)} cached commit stats.")
            classified_prs, summary = analyze_pr_merges(pull_requests, commits, 50)
            commit_stats = self._merge_window_commit_stats(classified_prs, commit_stats)
            self._write_commit_stats_to_cache(commit_stats)
        else:
            logging.info(f"Loaded {len(commit_stats)} commit stats from cache.")
            # Still need the PR merge summary, but this is fast
            _, summary = analyze_pr_merges(pull_requests, commits, 50)

        logging.info("computing commit ratios")

        # treat AI-followup as AI
        commit_stats = [s.simplify() for s in commit_stats]

        logging.info("finding adoption dates")
        earliest, adoption_dates = get_earliest_timestamps(tool_results, commit_stats)
        write_dataclasses_to_csv(
            self.output_dir / "adoption_dates.csv", adoption_dates, AdoptionDate
        )

        summary_ratios, all_commit_ratios = compute_all_ratios(
            commit_stats, self.analysis_period, earliest, as_of=self.as_of
        )
        logging.info("found the following ratios for project")
        write_dataclasses_to_csv(
            self.output_dir / "ratios.csv", all_commit_ratios, RatioMetrics
        )

        return earliest, summary, summary_ratios

    def do_analysis(self) -> OverallResults:

        log_path = self.log_file()
        repo_name = get_repo_name_from_url(self.github_url)
        start = datetime.now()
        commit_use = False
        tool_use = False
        ignored_tools = False
        former_tool_use = False
        adoption_date = None
        last_file_change = None
        ratio = None
        adoption_ratio = None
        adoption_commits = None
        recent_ratio = None
        recent_commits = None
        error = ""
        sampled = self.github_url in self.sample
        summary = empty_pr_stats()
        summary_ratios: dict[str, RatioMetrics] = {}
        # overall_ratio = empty_ratio_metrics("overall")
        # since_adoption = empty_ratio_metrics("since_adoption")

        def run_commit_analysis_internal(tool_results: list[ToolMetrics]):
            tool_adopter = len(tool_results) > 0
            prs, commits = self.analyze_repo_for_commits()
            # in refresh mode the window may contain no AI-looking commits
            # even for past adopters: if a commit-stats cache exists, always
            # recompute ratios from the merged cache at the new as_of
            has_cache = (self.output_dir / "commit_stats_main.csv").exists()
            if tool_adopter or is_commit_adopter(prs, commits) or (self.watermark is not None and has_cache):
                logging.info(
                    "this project is a tool or commit adopter, doing further analysis"
                )
                nonlocal adoption_date, summary, summary_ratios
                adoption_date, summary, summary_ratios = (
                    self.compute_adoption_and_metrics(prs, commits, tool_results)
                )
                if "overall" in summary_ratios:
                    o_ratio: float | None = summary_ratios["overall"].commit_ratio
                    if o_ratio and o_ratio > 0:
                        nonlocal commit_use, ratio
                        commit_use = True
                        ratio = o_ratio
                if "since_adoption" in summary_ratios:
                    nonlocal adoption_ratio, adoption_commits
                    adoption_ratio = summary_ratios["since_adoption"].commit_ratio
                    adoption_commits = summary_ratios["since_adoption"].commits

                if "recent_adoption" in summary_ratios:
                    nonlocal recent_ratio, recent_commits
                    recent_ratio = summary_ratios["recent_adoption"].commit_ratio
                    recent_commits = summary_ratios["recent_adoption"].commits

                logging.info("commit analysis finished")
                logging.info("PR merge report is:")

                for k, v in summary.counts.items():
                    logging.info(f"{k}: {v}")
                for k, v in summary.percent.items():
                    logging.info(f"{k}: {v}")

        # Use context manager for automatic cleanup
        with logging.repository_logger(log_path, repo_name):
            try:
                logging.info("starting analysis")
                if self.watermark is not None and not self.resume:
                    # cheap screen: no pushes since W -> no new commits, so
                    # recompute ratios from the cache only (no clone, no PR fetch)
                    owner, repo_name_part = parse_github_url(self.github_url)
                    pushed = (
                        GITHUB_API.get_repo_pushed_at(owner, repo_name_part)
                        if owner
                        else None
                    )
                    if pushed is not None and pushed <= self.watermark:
                        logging.info(
                            f"no pushes since watermark {self.watermark}; "
                            "cache-only recompute"
                        )
                        self.resume = True
                        self.no_pushes_since_watermark = True
                tool_results = self.analyze_repo_for_files()
                logging.info("tool analysis finished")
                if self.watermark is not None:
                    # former adopter: had tool matches before, none visible at
                    # HEAD now (rows kept in tool_metrics.csv, flagged)
                    tm_csv = self.tool_dir() / "tool_metrics.csv"
                    if os.path.exists(tm_csv):
                        all_tm = read_dataclasses_from_csv(tm_csv, ToolMetrics)
                        former_tool_use = (
                            any(not m.present_at_head for m in all_tm)
                            and not any(m.present_at_head for m in all_tm)
                        )

                ignored_matches = self.analyze_repo_gitignore()
                if ignored_matches:
                    ignored_tools = True

                if tool_results:
                    logging.info(
                        "repository is a tool adopter, selected for further analysis"
                    )
                    tool_use = True
                    file_changes = [tr.last_modification for tr in tool_results]
                    last_file_change = max(file_changes)
                    run_commit_analysis_internal(tool_results)

                    if sampled:
                        logging.info(
                            "project is no longer a non-adopter, but we don't repeat the analysis"
                        )

                elif ignored_matches:
                    logging.info(
                        "repository has tool matches in gitignore, selected for further analysis"
                    )
                    # TODO: check if we want an empty list here
                    # probably, yes, since this is used for timestamps ...
                    run_commit_analysis_internal([])

                elif sampled:
                    logging.info(
                        "repository selected for further analysis based on sampling"
                    )
                    run_commit_analysis_internal([])

                else:
                    logging.info("analysis ends here")

            except Exception as e:
                error = traceback.format_exc()
                if is_transient_error(e):
                    # tag so --retry/--refresh treat it as transient: the repo
                    # keeps its old watermark and is re-fetched at window cost
                    error = "network: " + error
                logging.error("An exception occurred during analysis", exc_info=True)
            finally:
                # Handle repo cleanup
                logging.info(f"cleanup check: discard_repos={self.discard_repos}, output_dir={self.output_dir}")
                if self.discard_repos:
                    logging.info("deleting clones (--discard-repos flag set for early-april experiment)")
                    try:
                        shutil.rmtree(self.clone_dir())
                    except Exception as e:
                        logging.error(f"Failed to delete clones: {e}")
                
                end = datetime.now()
                summary.github_url = self.github_url
                for _, dictratio in summary_ratios.items():
                    dictratio.name = self.github_url
                # Watermark-last: all of this repo's CSVs are written by now,
                # so on success we can advance its watermark to the run's
                # as-of time. On error the old state.json stays and the next
                # refresh re-fetches the window (idempotent via sha/PR dedup).
                if not error:
                    try:
                        watermark.write_repo_state(
                            self.output_dir,
                            self.analysis_period,
                            self.as_of or end,
                        )
                    except OSError as e:
                        logging.error(f"Failed to write state.json: {e}")
                return (
                    AnalysisResult(
                        github_url=self.github_url,
                        path=str(self.output_dir),
                        log_path=str(self.log_file()),
                        tool_use=tool_use,
                        ignored_tools=ignored_tools,
                        adoption_date=adoption_date,
                        last_file_change=last_file_change,
                        ratio=ratio,
                        adoption_ratio=adoption_ratio,
                        since_adoption_commits=adoption_commits,
                        recent_ratio=recent_ratio,
                        recent_commits=recent_commits,
                        commit_use=commit_use,
                        sampled=sampled,
                        duration=(end - start),
                        error=error,
                        former_tool_use=former_tool_use,
                    ),
                    summary,
                    summary_ratios,
                )


if __name__ == "__main__":
    analyzer = RepoAnalyzer(
        exp_name="test_full",
        github_url="https://github.com/liam-hq/liam",
        base_dir="../temp",
    )
    _ = analyzer.do_analysis()
