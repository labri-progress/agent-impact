"""Integration-ish tests for the refresh tool-file diff and window merge
(beads agent-impact-bgz / agent-impact-l2y plumbing).

Builds a tiny local git repo, seeds a fake "previous run" cache, then runs
the refresh path with the network/clone edges stubbed out.

Run from code/:  uv run python tests/test_refresh_toolfiles.py
"""
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import repo_analyzer
from find_tools import ToolMetrics, ToolResult
from repo_analyzer import RepoAnalyzer
from utils.import_export import read_dataclasses_from_csv, write_dataclasses_to_csv
from utils.repository import GitRepository

T1 = datetime(2026, 9, 10, 12, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 9, 20, 12, 0, tzinfo=timezone.utc)
AS_OF = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)


def _git(repo: Path, *args, date=None):
    env = dict(os.environ)
    if date is not None:
        env["GIT_AUTHOR_DATE"] = date.isoformat()
        env["GIT_COMMITTER_DATE"] = date.isoformat()
    subprocess.run(["git", "-C", str(repo), *args], check=True, env=env,
                   capture_output=True)


def _make_git_repo(root: Path) -> Path:
    repo = root / "gitrepo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@t.t")
    _git(repo, "config", "user.name", "t")
    (repo / "README.md").write_text("hello\n")
    (repo / "AGENTS.md").write_text("agent rules v1\nline2\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "initial", date=T1)
    (repo / "AGENTS.md").write_text("agent rules v2\nline2\nline3\nline4\n")
    _git(repo, "commit", "-q", "-am", "update agents", date=T2)
    # GitRepository expects remote refs (origin/HEAD, origin/main)
    _git(repo, "update-ref", "refs/remotes/origin/main", "main")
    _git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    return repo


def _seed_old_cache(out: Path, head_files: list[str]) -> None:
    tools = out / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    (out / "files.txt").write_text("\n".join(head_files))
    write_dataclasses_to_csv(tools / "tool_files.csv",
                             [ToolResult("Generic", "AGENTS.md")], ToolResult)
    snap = tools / "Generic_AGENTS.md"
    snap.write_text("agent rules v1\nline2\n")
    write_dataclasses_to_csv(
        tools / "tool_metrics.csv",
        [ToolMetrics("Generic", str(snap), T1, T1, 2, 1)],
        ToolMetrics,
    )


def _make_analyzer(out: Path, git_repo: Path, head_files: list[str]) -> RepoAnalyzer:
    a = RepoAnalyzer(exp_name="exp", github_url="https://github.com/a/b",
                     base_dir=str(out), watermark=T1, as_of=AS_OF)
    assert a.output_dir == out
    a.partial_clone_repo = lambda: GitRepository(git_repo)  # type: ignore
    repo_analyzer.get_file_list = lambda url: list(head_files)  # type: ignore
    return a


def test_refresh_keeps_added_timestamp_updates_stats():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        git_repo = _make_git_repo(root)
        out = root / "repo-out"
        out.mkdir()
        _seed_old_cache(out, ["AGENTS.md", "README.md"])

        a = _make_analyzer(out, git_repo, ["AGENTS.md", "README.md", "new.txt"])
        stats = a._analyze_repo_for_files_refresh()

        assert len(stats) == 1 and stats[0].present_at_head
        m = stats[0]
        assert m.added_timestamp == T1, m.added_timestamp          # preserved
        assert m.last_modification == T2, m.last_modification        # updated from window
        assert m.lines == 4, m.lines                                 # HEAD blob
        assert m.modifications >= 2, m.modifications                 # old + window delta
        # CSVs hold the full set, files.txt replaced by HEAD list
        tf = read_dataclasses_from_csv(out / "tools" / "tool_files.csv", ToolResult)
        assert [t.file_path for t in tf] == ["AGENTS.md"] and tf[0].present_at_head
        assert (out / "files.txt").read_text().splitlines() == ["AGENTS.md", "README.md", "new.txt"]
    print("ok: refresh keeps added_timestamp, updates stats from window")


def test_refresh_removed_tool_file_flagged_not_at_head():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        git_repo = _make_git_repo(root)
        out = root / "repo-out"
        out.mkdir()
        _seed_old_cache(out, ["AGENTS.md", "README.md"])

        # HEAD no longer has AGENTS.md
        a = _make_analyzer(out, git_repo, ["README.md"])
        stats = a._analyze_repo_for_files_refresh()
        assert stats == []  # nothing present at HEAD -> not a tool adopter anymore

        tf = read_dataclasses_from_csv(out / "tools" / "tool_files.csv", ToolResult)
        assert len(tf) == 1 and tf[0].file_path == "AGENTS.md"
        assert tf[0].present_at_head is False
        tm = read_dataclasses_from_csv(out / "tools" / "tool_metrics.csv", ToolMetrics)
        assert len(tm) == 1 and tm[0].present_at_head is False
        assert tm[0].first_missing_at == AS_OF
        assert tm[0].added_timestamp == T1  # history preserved
        # snapshot moved to tools/deleted/, row points there
        deleted = out / "tools" / "deleted" / "Generic_AGENTS.md"
        assert deleted.exists() and deleted.read_text().startswith("agent rules")
        assert not (out / "tools" / "Generic_AGENTS.md").exists()
        assert "deleted" in tm[0].file_path
    print("ok: removed tool file kept, flagged, snapshot moved to tools/deleted/")


def test_classification_former_adopter():
    import run as run_mod
    from repo_analyzer import AnalysisResult
    from datetime import timedelta

    def res(**kw):
        base = dict(github_url="u", path="", log_path="", tool_use=False,
                    commit_use=False, ignored_tools=False, adoption_date=None,
                    last_file_change=None, ratio=None, adoption_ratio=None,
                    since_adoption_commits=None, recent_ratio=None, recent_commits=None,
                    sampled=False, duration=timedelta(0), error="")
        base.update(kw)
        return AnalysisResult(**base)

    assert run_mod.get_classification_dir(res(former_tool_use=True)) == "no_longer_visible_adopters"
    # current tool_use keeps priority over former_tool_use
    assert run_mod.get_classification_dir(res(tool_use=True, former_tool_use=True)) == "tool_only_adopters"
    assert run_mod.get_classification_dir(res()) == "non_adopters"
    # reports exclude the new category by default
    import inspect as _inspect
    import reports.common as rc
    src = _inspect.getsource(rc)
    assert '"no_longer_visible_adopters"' in src
    print("ok: no_longer_visible_adopters classification + report exclusion")


def test_merge_window_commit_stats_by_sha():
    from repo_analyzer import StatSummary
    from utils.data import Author

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        git_repo = _make_git_repo(root)
        shas = subprocess.run(["git", "-C", str(git_repo), "rev-list", "--reverse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.split()
        assert len(shas) == 2

        out = root / "repo-out"
        out.mkdir()
        # old cache knows only commit 1
        old = [StatSummary(sha=shas[0], author=Author("t", "t", "t@t.t"), co_authors=[],
                           message="initial", date=T1, parents=[], in_main_branch=True,
                           auth_type="Human", tool="")]
        write_dataclasses_to_csv(out / "commit_stats_main.csv", old, StatSummary)
        write_dataclasses_to_csv(out / "commit_stats_files.csv", [], __import__("repo_analyzer").CachedFileStat)

        a = RepoAnalyzer(exp_name="exp", github_url="https://github.com/a/b",
                         base_dir=str(out), watermark=T1, as_of=AS_OF)
        a.shallow_clone_repo = lambda: GitRepository(git_repo)  # type: ignore
        old_stats = a._read_commit_stats_from_cache()
        assert old_stats is not None and len(old_stats) == 1

        merged = a._merge_window_commit_stats([], old_stats)
        merged_shas = {s.commit.sha for s in merged}
        assert shas[0] in merged_shas and shas[1] in merged_shas, merged_shas
        # old row still there, window row added, no duplicates
        assert len(merged) == len(merged_shas) == 2
    print("ok: window commit stats merge into cache by sha, no duplicates")


if __name__ == "__main__":
    test_refresh_keeps_added_timestamp_updates_stats()
    test_refresh_removed_tool_file_flagged_not_at_head()
    test_merge_window_commit_stats_by_sha()
    test_classification_former_adopter()
    print("all refresh tool-file tests passed")
