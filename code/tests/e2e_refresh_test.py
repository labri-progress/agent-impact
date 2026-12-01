"""End-to-end test harness for incremental refresh (bead agent-impact-gda).

Uses the 30-repo dataset tests/refresh_small_repos.csv (from the sep-26
report: mix of classes, one medium repo, one known 404, one error row).

Phases (run all, or select with argv):
  A  full run with fixed --as-of (baseline)
  B  --refresh with --refresh-since artificially EARLIER than the baseline
     end (forces duplicate fetches): assert no duplicate shas / PR numbers,
     state.json advanced only for succeeded repos, and ratios identical to a
     full re-run at the same --as-of on a subset of repos
  C  SIGINT mid-refresh -> retry_list has interrupted: rows -> re-run converges
  D  repeat B with --discard-repos (clones deleted, CSVs kept, refresh works)
  E  simulated network outage (bogus proxy + short retry deadline) ->
     network: error rows -> --refresh --only-failed converges
  F  simulated HEAD deletion on one repo (stubbed file list) -> repo becomes
     no_longer_visible_adopters with rows kept and flagged

Usage (from code/):
  uv run python tests/e2e_refresh_test.py            # all phases
  uv run python tests/e2e_refresh_test.py A B        # selected phases
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

CODE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CODE))

DATASET = CODE / "tests" / "refresh_small_repos.csv"
AS_OF_BASE = "2027-01-01T00:00:00Z"     # fixed, in the future: all real data included
AS_OF_REFRESH = "2027-01-02T00:00:00Z"
REFRESH_SINCE = "2026-09-01"             # earlier than baseline end: forces duplicates


def run_runpy(out_dir: Path, exp: str, extra_args: list[str], env_extra: dict | None = None,
              timeout: int = 1200) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "run.py", str(DATASET), "--analyze-all", exp,
           "--output-dir", str(out_dir), "--analysis-date", "2025-01-01"] + extra_args
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    print(f"\n$ {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd, cwd=CODE, env=env, capture_output=True, text=True, timeout=timeout)


def latest_report(exp_dir: Path) -> Path:
    reports = sorted(exp_dir.glob("analysis_report_*.csv"),
                     key=lambda p: int(p.stem.split("_")[-1]), reverse=True)
    assert reports, f"no analysis_report in {exp_dir}"
    return reports[0]


def repo_rows(report: Path):
    from repo_analyzer import AnalysisResult
    from utils.import_export import read_dataclasses_from_csv
    return read_dataclasses_from_csv(report, AnalysisResult)


def all_repo_dirs(exp_dir: Path) -> list[Path]:
    return [p for p in exp_dir.rglob("commit_list.csv")] and \
           [p.parent for p in exp_dir.rglob("commit_list.csv")]


def assert_no_duplicate_keys(exp_dir: Path):
    from utils.import_export import read_dataclasses_from_csv
    from utils.data import LogCommit, BasePullRequest, PRCommit
    from repo_analyzer import StatSummary
    for repo_dir in [p.parent for p in exp_dir.rglob("commit_list.csv")]:
        shas = [c.sha for c in read_dataclasses_from_csv(repo_dir / "commit_list.csv", LogCommit)]
        assert len(shas) == len(set(shas)), f"duplicate shas in {repo_dir}/commit_list.csv"
        main = repo_dir / "commit_stats_main.csv"
        if main.exists():
            mshas = [s.sha for s in read_dataclasses_from_csv(main, StatSummary)]
            assert len(mshas) == len(set(mshas)), f"duplicate shas in {main}"
        pr_list = repo_dir / "pull_requests" / "pr_list.csv"
        if pr_list.exists():
            nums = [p.number for p in read_dataclasses_from_csv(pr_list, BasePullRequest)]
            assert len(nums) == len(set(nums)), f"duplicate PR numbers in {pr_list}"
        pr_commits = repo_dir / "pull_requests" / "pr_commits.csv"
        if pr_commits.exists():
            keys = [(c.pr_number, c.sha) for c in read_dataclasses_from_csv(pr_commits, PRCommit)]
            assert len(keys) == len(set(keys)), f"duplicate pr_commits in {pr_commits}"
    print("  ok: no duplicate shas / PR numbers after merge")


def assert_state_watermarks(exp_dir: Path, report: Path, as_of: str):
    """Watermark-last: every repo that succeeded in the new report must have
    state.json watermark == as_of; failed repos keep their old watermark."""
    as_of_dt = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    succeeded_paths = {r.path for r in repo_rows(report) if not r.error and r.path}
    import json
    n = 0
    for state in exp_dir.rglob("state.json"):
        w = datetime.fromisoformat(json.loads(state.read_text())["watermark"])
        assert w <= as_of_dt, f"{state}: watermark {w} beyond as_of {as_of_dt}"
        if str(state.parent) in succeeded_paths:
            assert w == as_of_dt, f"{state}: succeeded repo watermark {w} != as_of {as_of_dt}"
            n += 1
    print(f"  ok: {n} succeeded repos advanced to as_of; none beyond it "
          f"({len(succeeded_paths)} succeeded in report)")


def ratios_by_url(exp_dir: Path) -> dict[str, list]:
    from compute_metrics import RatioMetrics
    from utils.import_export import read_dataclasses_from_csv
    out = {}
    for ratios_csv in exp_dir.rglob("ratios.csv"):
        repo_dir = ratios_csv.parent
        url = "https://github.com/" + repo_dir.name.replace("-", "/", 1)
        out[url] = read_dataclasses_from_csv(ratios_csv, RatioMetrics)
    return out


def phase_A(work: Path) -> Path:
    print("\n=== Phase A: full baseline run (fixed --as-of) ===")
    out = work / "out"
    r = run_runpy(out, "e2e", ["--as-of", AS_OF_BASE])
    assert r.returncode == 0, r.stderr[-3000:]
    report = latest_report(out / "e2e")
    rows = repo_rows(report)
    print(f"  baseline report: {report.name}, {len(rows)} repos, "
          f"{sum(1 for x in rows if x.error)} errors")
    return out


def phase_B(work: Path):
    print("\n=== Phase B: --refresh with early --refresh-since (duplicate fetches) ===")
    out = work / "out"
    exp = out / "e2e"
    r = run_runpy(out, "e2e", ["--refresh", "--refresh-since", REFRESH_SINCE,
                               "--as-of", AS_OF_REFRESH])
    assert r.returncode == 0, r.stderr[-3000:]
    report = latest_report(exp)
    assert_no_duplicate_keys(exp)
    assert_state_watermarks(exp, report, AS_OF_REFRESH)

    # ratios identical to a full re-run at the same --as-of, on a subset
    base = ratios_by_url(exp)
    subset_urls = sorted(base)[:3]
    sub_csv = work / "subset.csv"
    sub_csv.write_text("github_url\n" + "\n".join(subset_urls) + "\n")
    out2 = work / "out2"
    cmd = [sys.executable, "run.py", str(sub_csv), "--analyze-all", "e2e",
           "--output-dir", str(out2), "--analysis-date", "2025-01-01", "--as-of", AS_OF_REFRESH]
    print(f"\n$ {' '.join(cmd)}", flush=True)
    r2 = subprocess.run(cmd, cwd=CODE, capture_output=True, text=True, timeout=1200)
    assert r2.returncode == 0, r2.stderr[-3000:]
    full = ratios_by_url(out2 / "e2e")
    common = [u for u in subset_urls if u in base and u in full]
    assert common, f"no common repos between refresh and full re-run: {subset_urls} vs {list(full)}"
    for url in common:
        a = sorted((x.name, str(x.period_end), x.commit_ratio) for x in base[url])
        b = sorted((x.name, str(x.period_end), x.commit_ratio) for x in full[url])
        assert a == b, f"ratios mismatch for {url}:\n{a}\nvs\n{b}"
    print(f"  ok: ratios identical to full re-run at same --as-of for {len(common)} repos")


def phase_C(work: Path):
    print("\n=== Phase C: SIGINT mid-refresh -> retry_list -> convergence ===")
    out = work / "out"
    exp = out / "e2e"
    cmd = [sys.executable, "run.py", str(DATASET), "--analyze-all", "e2e",
           "--output-dir", str(out), "--analysis-date", "2025-01-01",
           "--refresh", "--refresh-since", REFRESH_SINCE, "--as-of", "2027-01-03T00:00:00Z"]
    print(f"\n$ {' '.join(cmd)}  (SIGINT after 20s)", flush=True)
    proc = subprocess.Popen(cmd, cwd=CODE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(20)
    proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=600)
    except subprocess.TimeoutExpired:
        proc.kill()
        raise AssertionError("refresh did not exit after SIGINT")
    retry_lists = sorted(exp.glob("retry_list*.csv"), key=lambda p: p.stat().st_mtime)
    assert retry_lists, "no retry_list written after SIGINT"
    from repo_analyzer import AnalysisResult
    from utils.import_export import read_dataclasses_from_csv
    rows = read_dataclasses_from_csv(retry_lists[-1], AnalysisResult)
    interrupted = [r for r in rows if r.error.startswith("interrupted:")]
    print(f"  retry_list: {len(rows)} rows, {len(interrupted)} interrupted")
    # converge: re-run refresh to completion
    r = run_runpy(out, "e2e", ["--refresh", "--refresh-since", REFRESH_SINCE,
                               "--as-of", "2027-01-03T00:00:00Z"])
    assert r.returncode == 0, r.stderr[-3000:]
    report = latest_report(exp)
    errors = [x for x in repo_rows(report) if x.error]
    assert not any(e.error.startswith("interrupted:") for e in errors)
    assert_no_duplicate_keys(exp)
    print("  ok: re-run after SIGINT converges (no interrupted rows, no dup keys)")


def phase_D(work: Path):
    print("\n=== Phase D: --refresh with --discard-repos ===")
    out = work / "out-discard"
    r = run_runpy(out, "e2e", ["--as-of", AS_OF_BASE, "--discard-repos"])
    assert r.returncode == 0, r.stderr[-3000:]
    exp = out / "e2e"
    r = run_runpy(out, "e2e", ["--refresh", "--refresh-since", REFRESH_SINCE,
                               "--as-of", AS_OF_REFRESH, "--discard-repos"])
    assert r.returncode == 0, r.stderr[-3000:]
    assert_no_duplicate_keys(exp)
    # clones deleted, CSVs kept
    for repo_dir in [p.parent for p in exp.rglob("commit_list.csv")]:
        assert not (repo_dir / "clones").exists(), f"clones/ not deleted in {repo_dir}"
    report = latest_report(exp)
    assert_state_watermarks(exp, report, AS_OF_REFRESH)
    print("  ok: --discard-repos compatible (clones deleted, CSVs kept, refresh works)")


def phase_E(work: Path):
    print("\n=== Phase E: network outage -> network: errors -> --only-failed converges ===")
    out = work / "out"
    exp = out / "e2e"
    bogus = {"HTTPS_PROXY": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
             "AIE_RETRY_DEADLINE": "3"}
    r = run_runpy(out, "e2e", ["--refresh", "--refresh-since", REFRESH_SINCE,
                               "--as-of", "2027-01-04T00:00:00Z"], env_extra=bogus, timeout=1800)
    assert r.returncode == 0, r.stderr[-3000:]
    retry_lists = sorted(exp.glob("retry_list*.csv"), key=lambda p: p.stat().st_mtime)
    from repo_analyzer import AnalysisResult
    from utils.import_export import read_dataclasses_from_csv
    rows = read_dataclasses_from_csv(retry_lists[-1], AnalysisResult)
    net = [x for x in rows if x.error.startswith("network:")]
    print(f"  retry_list after outage: {len(rows)} rows, {len(net)} tagged network:")
    assert net, "expected network: tagged errors during outage"
    # converge with --only-failed and a working network
    r = run_runpy(out, "e2e", ["--refresh", "--only-failed", "--refresh-since", REFRESH_SINCE,
                               "--as-of", "2027-01-04T00:00:00Z"])
    assert r.returncode == 0, r.stderr[-3000:]
    report = latest_report(exp)
    rows = repo_rows(report)
    net_left = [x for x in rows if x.error.startswith(("network:", "interrupted:"))]
    assert not net_left, f"still failing after recovery: {[x.github_url for x in net_left]}"
    assert_no_duplicate_keys(exp)
    print("  ok: outage produced network: errors; --refresh --only-failed converged")


def phase_F(work: Path):
    print("\n=== Phase F: simulated HEAD deletion -> no_longer_visible_adopters ===")
    import repo_analyzer
    from find_tools import ToolResult
    from repo_analyzer import RepoAnalyzer
    from utils.import_export import read_dataclasses_from_csv
    import run as run_mod

    # prefer the phase-D tree (phase E's outage run moves repos to
    # analysis_error in out/); fall back to out/
    out = work / "out-discard" if (work / "out-discard" / "e2e").exists() else work / "out"
    exp = out / "e2e"
    # find a repo with a tool match in the baseline
    target = None
    for tf in exp.rglob("tools/tool_files.csv"):
        trs = [t for t in read_dataclasses_from_csv(tf, ToolResult) if t.present_at_head]
        if trs:
            target = (tf.parent.parent, trs[0])
            break
    assert target, "no tool-adopter repo found in baseline"
    repo_dir, tool = target
    print(f"  target: {repo_dir.name} ({tool.tool} {tool.file_path})")

    # real github_url from the baseline report (dir names can't be
    # reliably reverse-mapped when the repo name contains dashes)
    report = latest_report(exp)
    row = next(r for r in repo_rows(report) if r.path and r.path.endswith(repo_dir.name))
    url = row.github_url

    orig_get_file_list = repo_analyzer.get_file_list
    real_list = orig_get_file_list(url)
    dropped = [p for p in real_list if p != tool.file_path]
    repo_analyzer.get_file_list = lambda u: dropped  # simulate deletion at HEAD
    try:
        a = RepoAnalyzer(exp_name="e2e", github_url=url,
                         base_dir=str(repo_dir),
                         watermark=datetime(2026, 9, 1, tzinfo=timezone.utc),
                         as_of=datetime(2027, 1, 5, tzinfo=timezone.utc))
        stats = a._analyze_repo_for_files_refresh()
    finally:
        repo_analyzer.get_file_list = orig_get_file_list
    from find_tools import ToolMetrics
    tm = read_dataclasses_from_csv(repo_dir / "tools" / "tool_metrics.csv", ToolMetrics)
    assert stats == [], "all tool files should be gone at HEAD now"
    assert any(not m.present_at_head for m in tm), "rows must be kept, flagged"
    assert all(not m.present_at_head for m in tm)
    assert (repo_dir / "tools" / "deleted").exists(), "snapshot should move to tools/deleted/"
    # classification: former_tool_use=True, tool_use=False -> new category
    r = repo_rows(latest_report(exp))
    fake = next(x for x in r if repo_dir.name in x.path)
    fake.former_tool_use = True
    fake.tool_use = False
    assert run_mod.get_classification_dir(fake) == "no_longer_visible_adopters"
    print("  ok: deleted tool file -> no_longer_visible_adopters, rows kept + flagged + snapshot moved")


PHASES = {"A": phase_A, "B": phase_B, "C": phase_C, "D": phase_D, "E": phase_E, "F": phase_F}

if __name__ == "__main__":
    selected = sys.argv[1:] or list(PHASES)
    if os.environ.get("E2E_WORK_DIR"):
        work = Path(os.environ["E2E_WORK_DIR"])
    else:
        work = Path(tempfile.mkdtemp(prefix="e2e-refresh-"))
    print(f"work dir: {work}")
    try:
        if "A" in selected:
            phase_A(work)
        for name in selected:
            if name != "A":
                PHASES[name](work)
        print("\nALL SELECTED PHASES PASSED")
    finally:
        if os.environ.get("E2E_KEEP_WORK"):
            print(f"keeping work dir {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
