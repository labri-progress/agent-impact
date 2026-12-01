"""Tests for window-clone / windowed-PR / as-of plumbing (beads bn5, jt2, 4sa).

Run from code/:  uv run python tests/test_refresh_window.py
"""
import inspect
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from compute_metrics import compute_all_ratios
from get_pull_requests import _iso_datetime, fetch_prs_retries, get_pull_requests
from repo_analyzer import RepoAnalyzer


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


if __name__ == "__main__":
    test_clone_since_window()
    test_iso_datetime()
    test_pr_fetch_window_signature()
    test_compute_all_ratios_as_of()
    print("all refresh-window tests passed")
