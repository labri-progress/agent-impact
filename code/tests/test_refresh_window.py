"""Tests for window-clone / windowed-PR / as-of plumbing (beads bn5, jt2, 4sa).

Run from code/:  uv run python tests/test_refresh_window.py
"""
import inspect
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from compute_metrics import compute_all_ratios
from get_pull_requests import _iso_datetime, fetch_prs_retries, get_pull_requests
from repo_analyzer import CachedFileStat, RepoAnalyzer, StatSummary, flatten_file_stats
from utils.data import Author, LogCommit
from utils.import_export import write_dataclasses_to_csv
from utils.metrics import CommitStats, FileStats


def test_clone_since_window():
    w = datetime(2026, 9, 18, 9, 24, tzinfo=timezone.utc)
    a = RepoAnalyzer(exp_name="t", github_url="https://github.com/a/b",
                     base_dir="/tmp/nonexistent-x", watermark=w)
    # refresh mode: W minus 1 day overlap
    assert a._clone_since() == "2026-09-17", a._clone_since()
    # full run: analysis_period
    b = RepoAnalyzer(exp_name="t", github_url="https://github.com/a/b",
                     base_dir="/tmp/nonexistent-y", analysis_period="2025-01-01")
    assert b._clone_since() == "2025-01-01"
    print("ok: _clone_since window (W-1d in refresh, analysis_period otherwise)")


def test_iso_datetime():
    assert _iso_datetime("2026-09-01") == "2026-09-01T00:00:00Z"
    assert _iso_datetime("2026-09-01T10:00:00+00:00") == "2026-09-01T10:00:00+00:00"
    print("ok: _iso_datetime")


def test_pr_fetch_window_signature():
    sig = inspect.signature(fetch_prs_retries)
    assert "until_date" in sig.parameters
    sig2 = inspect.signature(get_pull_requests)
    assert "until_date" in sig2.parameters
    print("ok: fetch_prs_retries / get_pull_requests accept until_date (QUERY_DATE window)")


def test_compute_all_ratios_as_of():
    as_of = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    summary, all_ratios = compute_all_ratios([], "2025-01-01", None, as_of=as_of)
    assert summary["overall"].period_end == as_of, summary["overall"].period_end
    # default is ~now
    summary2, _ = compute_all_ratios([], "2025-01-01", None)
    delta = datetime.now(timezone.utc) - summary2["overall"].period_end
    assert delta < timedelta(minutes=1), delta
    print("ok: compute_all_ratios honors as_of, defaults to now")


def test_flatten_file_stats_accepts_cached_rows():
    # Regression: in refresh mode the merged stats contain CachedFileStat rows
    # read back from commit_stats_files.csv (they already carry commit_sha);
    # flattening must not raise "multiple values for keyword argument".
    commit = LogCommit(
        sha="abc123", author=Author("a", "A", "a@x"), co_authors=[],
        message="m", date=datetime(2026, 5, 1, tzinfo=timezone.utc),
        parents=["p"], in_main_branch=True,
    )
    stats = [
        CommitStats(commit=commit, type="AI", tool="copilot",
                    file_stats=[FileStats(path="src/a.py", type="code",
                                          added_lines=3, deleted_lines=1)]),
        CommitStats(commit=commit, type="Human",
                    file_stats=[CachedFileStat(path="src/b.py", type="code",
                                               added_lines=1, deleted_lines=0,
                                               commit_sha="abc123")]),
    ]
    flat = flatten_file_stats(stats)
    assert len(flat) == 2
    assert all(f.commit_sha == "abc123" for f in flat)
    assert sorted(f.path for f in flat) == ["src/a.py", "src/b.py"]
    print("ok: flatten_file_stats tags fresh and cached rows with commit_sha")


class _CloneCalled(Exception):
    pass


def test_no_pushes_skips_window_clone():
    # pushed_at screen says "no pushes since W": the refresh window is empty,
    # so compute_adoption_and_metrics must not clone/merge, just use the cache.
    with tempfile.TemporaryDirectory() as td:
        rd = Path(td)
        commit = LogCommit(
            sha="abc123", author=Author("a", "A", "a@x"), co_authors=[],
            message="m", date=datetime(2026, 5, 1, tzinfo=timezone.utc),
            parents=["p"], in_main_branch=True,
        )
        write_dataclasses_to_csv(
            rd / "commit_stats_main.csv",
            [StatSummary.from_log_commit("Human", "", commit)], StatSummary,
        )
        write_dataclasses_to_csv(
            rd / "commit_stats_files.csv",
            [CachedFileStat(path="f.py", type="code", added_lines=1,
                            deleted_lines=0, commit_sha="abc123")],
            CachedFileStat,
        )

        def make(flag):
            a = RepoAnalyzer(exp_name="t", github_url="https://github.com/a/b",
                             base_dir=str(rd),
                             watermark=datetime(2026, 9, 1, tzinfo=timezone.utc))
            a.shallow_clone_repo = lambda: (_ for _ in ()).throw(_CloneCalled())
            a.no_pushes_since_watermark = flag
            return a

        # fast path: no pushes since W -> cache only, no clone
        earliest, summary, ratios = make(True).compute_adoption_and_metrics([], [], [])
        assert "overall" in ratios
        # without the flag, refresh would attempt the window clone/merge
        try:
            make(False).compute_adoption_and_metrics([], [], [])
            raise SystemExit("expected the window clone to be attempted")
        except _CloneCalled:
            pass
    print("ok: no_pushes_since_watermark skips the window clone, refresh merge otherwise")


if __name__ == "__main__":
    test_clone_since_window()
    test_iso_datetime()
    test_pr_fetch_window_signature()
    test_compute_all_ratios_as_of()
    test_flatten_file_stats_accepts_cached_rows()
    test_no_pushes_skips_window_clone()
    print("all refresh-window tests passed")
