"""Tests for --refresh task building in run.py (bead agent-impact-a6w).

Run from code/:  uv run python tests/test_refresh_orchestration.py
"""
import argparse
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import run
from repo_analyzer import AnalysisResult
from utils.import_export import write_dataclasses_to_csv
from utils.watermark import write_experiment_manifest

W_MANIFEST = datetime(2026, 9, 18, 9, 0, tzinfo=timezone.utc)
REFRESH_SINCE = datetime(2026, 9, 1, tzinfo=timezone.utc)


def _row(url, path, error=""):
    return AnalysisResult(
        github_url=url, path=path, log_path="", tool_use=False, commit_use=False,
        ignored_tools=False, adoption_date=None, last_file_change=None, ratio=None,
        adoption_ratio=None, since_adoption_commits=None, recent_ratio=None,
        recent_commits=None, sampled=False, duration=timedelta(0), error=error,
    )


def test_build_refresh_tasks():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        exp = root / "out" / "exp"
        exp.mkdir(parents=True)

        # repo with a cache -> inferred watermark from ratios.csv
        repo1 = exp / "tool_only_adopters" / "a-b"
        (repo1 / "tools").mkdir(parents=True)
        (repo1 / "files.txt").write_text("AGENTS.md\n")
        (repo1 / "ratios.csv").write_text(
            "name,period_end\noverall,2026-09-15T10:00:00+00:00\n"
        )
        # repo without cache CSVs -> full-clone fallback
        repo2 = exp / "working" / "c-d"
        repo2.mkdir(parents=True)

        # baseline report: repo1 ok, repo2 interrupted with empty path,
        # repo3 (e-d) 404-error; plus an earlier report giving e-d a path
        write_dataclasses_to_csv(
            exp / "analysis_report_5.csv",
            [_row("https://github.com/e/d", str(exp / "non_adopters" / "e-d"))],
            AnalysisResult,
        )
        write_dataclasses_to_csv(
            exp / "analysis_report_10.csv",
            [
                _row("https://github.com/a/b", str(repo1)),
                _row("https://github.com/c/d", "", error="interrupted: in_progress"),
                _row("https://github.com/e/d", "", error="404 Client Error: Not Found"),
            ],
            AnalysisResult,
        )
        # c/d path only in the earlier report (interrupted rows have path="")
        write_dataclasses_to_csv(
            exp / "analysis_report_5.csv",
            [
                _row("https://github.com/e/d", str(exp / "non_adopters" / "e-d")),
                _row("https://github.com/c/d", str(repo2)),
            ],
            AnalysisResult,
        )
        write_experiment_manifest(exp, "2025-01-01", W_MANIFEST)

        project_list = root / "projects.csv"
        project_list.write_text(
            "github_url\nhttps://github.com/a/b\nhttps://github.com/c/d\n"
            "https://github.com/e/d\nhttps://github.com/new/f\n"
        )

        args = argparse.Namespace(
            project_list=str(project_list), analysis_date="2025-01-01",
            output_dir=str(root / "out"), experiment_name="exp", only_failed=False,
            discard_repos=False,
        )
        as_of = datetime(2026, 12, 1, tzinfo=timezone.utc)
        tasks, baseline = run.build_refresh_tasks(
            args, exp / "analysis_report_10.csv", exp, set(), as_of, REFRESH_SINCE
        )
        by_url = {t["github_url"]: t for t in tasks}
        assert set(by_url) == {
            "https://github.com/a/b", "https://github.com/c/d",
            "https://github.com/e/d", "https://github.com/new/f",
        }

        t1 = by_url["https://github.com/a/b"]
        # min(inferred 09-15, manifest 09-18, refresh-since 09-01) = 09-01
        assert t1["watermark"] == REFRESH_SINCE, t1["watermark"]
        assert t1["base_dir"] == str(repo1)

        t2 = by_url["https://github.com/c/d"]
        assert t2["base_dir"] == str(repo2)          # path resolved from older report
        assert t2["watermark"] is None                # no cache -> full-clone fallback

        t3 = by_url["https://github.com/e/d"]
        assert t3["watermark"] is None                # no cache dir

        t4 = by_url["https://github.com/new/f"]
        assert t4["watermark"] is None and t4["base_dir"] == str(root / "out")

        assert set(baseline) == {
            "https://github.com/a/b", "https://github.com/c/d", "https://github.com/e/d"
        }

        # --only-failed: missing (new/f) + non-404 errors (c/d interrupted);
        # 404 (e/d) excluded
        args.only_failed = True
        tasks2, _ = run.build_refresh_tasks(
            args, exp / "analysis_report_10.csv", exp, set(), as_of, REFRESH_SINCE
        )
        assert {t["github_url"] for t in tasks2} == {
            "https://github.com/c/d", "https://github.com/new/f"
        }

        # refresh-mode retry_list.csv: errored/interrupted rows live there,
        # not in the report. --only-failed must pick them up (404 excluded).
        write_dataclasses_to_csv(
            exp / "retry_list.csv",
            [
                _row("https://github.com/a/b", "", error="interrupted: pending"),
                _row("https://github.com/g/h", "", error="network: 502 after retries"),
                _row("https://github.com/e/d", "", error="404 Client Error: Not Found"),
            ],
            AnalysisResult,
        )
        args.project_list = None  # retry_list path is the no-input-list branch
        tasks3, _ = run.build_refresh_tasks(
            args, exp / "analysis_report_10.csv", exp, set(), as_of, REFRESH_SINCE
        )
        # baseline error (c/d) + retry_list errors (a/b, g/h); 404 (e/d) excluded
        assert {t["github_url"] for t in tasks3} == {
            "https://github.com/a/b", "https://github.com/c/d",
            "https://github.com/g/h",
        }
    print("ok: build_refresh_tasks watermarks, fallbacks, path resolution, --only-failed (+retry_list)")


def test_shuffle_tasks():
    tasks = [{"github_url": f"https://github.com/o/{i}"} for i in range(500)]
    original = [t["github_url"] for t in tasks]

    # deterministic: same seed -> same order, and it is a permutation
    a = run.shuffle_tasks([dict(t) for t in tasks], 0)
    b = run.shuffle_tasks([dict(t) for t in tasks], 0)
    assert [t["github_url"] for t in a] == [t["github_url"] for t in b]
    assert sorted(t["github_url"] for t in a) == sorted(original)
    # actually shuffled (not the original sorted order)
    assert [t["github_url"] for t in a] != original
    # different seed -> (almost surely) different order
    c = run.shuffle_tasks([dict(t) for t in tasks], 1)
    assert [t["github_url"] for t in c] != [t["github_url"] for t in a]
    print("ok: shuffle_tasks is deterministic per seed, permutes, and varies with seed")


if __name__ == "__main__":
    test_build_refresh_tasks()
    test_shuffle_tasks()
    print("all refresh-orchestration tests passed")
