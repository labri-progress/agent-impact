"""Watermark plumbing for incremental refresh (see incremental_plan.md).

A watermark W means "we have all data up to this time". A refresh fetches
events in the window [W, T], where T is the current run's start (--as-of).

Effective W per repo = min of all present candidates:
  1. state.json in the repo dir (written by successful runs),
  2. inferred from the repo's cached CSVs (ratios.csv period_end,
     pull_requests/pr_list.csv updated_at, file mtimes as fallback),
  3. the --refresh-since CLI floor (bootstrap for runs without state.json).

A too-early W only costs duplicate fetches, which sha / PR-number dedup
absorbs; a too-late W silently misses data — hence the min rule.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

STATE_FILENAME = "state.json"
MANIFEST_FILENAME = "manifest.json"


def parse_date_arg(value: str) -> datetime:
    """Parse a YYYY-MM-DD date (start of day, UTC) or a full ISO datetime."""
    value = value.strip()
    try:
        d = datetime.strptime(value, "%Y-%m-%d")
        return d.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def parse_iso(value) -> datetime | None:
    """Parse an ISO datetime string, returning None if missing/unparseable."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _atomic_write_json(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def read_repo_state(repo_dir: Path) -> dict | None:
    """Read a repo's state.json ({analysis_period, watermark}), or None."""
    path = Path(repo_dir) / STATE_FILENAME
    if not path.exists():
        return None
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
        if isinstance(state, dict) and "watermark" in state:
            return state
    except (json.JSONDecodeError, OSError):
        pass
    return None


def state_matches_analysis_period(state: dict | None, analysis_period: str) -> bool:
    return bool(state) and state.get("analysis_period") == analysis_period


def _max_csv_datetime(csv_path: Path, column: str) -> datetime | None:
    """Max of a datetime column over a CSV file, or None if unavailable."""
    csv_path = Path(csv_path)
    if not csv_path.exists():
        return None
    best: datetime | None = None
    try:
        with open(csv_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if not reader.fieldnames or column not in reader.fieldnames:
                return None
            for row in reader:
                dt = parse_iso(row.get(column))
                if dt and (best is None or dt > best):
                    best = dt
    except OSError:
        return None
    return best


def infer_watermark_from_repo(repo_dir: Path) -> datetime | None:
    """Infer "we have all data up to W" from a repo's cached data.

    Signals: max(period_end) in ratios.csv and max(updated_at) in
    pull_requests/pr_list.csv; if neither exists, fall back to the newest
    mtime of the repo's cache files. Returns the max of the available
    signals (each is <= the true coverage of the run that produced it).
    """
    repo_dir = Path(repo_dir)
    signals: list[datetime] = []
    period_end = _max_csv_datetime(repo_dir / "ratios.csv", "period_end")
    if period_end:
        signals.append(period_end)
    updated_at = _max_csv_datetime(
        repo_dir / "pull_requests" / "pr_list.csv", "updated_at"
    )
    if updated_at:
        signals.append(updated_at)
    if signals:
        return max(signals)
    if repo_dir.exists():
        mtimes = [
            datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
            for p in repo_dir.rglob("*.csv")
            if p.is_file()
        ]
        if mtimes:
            return max(mtimes)
        return datetime.fromtimestamp(repo_dir.stat().st_mtime, tz=timezone.utc)
    return None


# aggregated stats for the "--refresh-since later than inferred" case, so the
# warning prints once as a summary instead of once per repo
_min_rule_warnings = {"count": 0, "example_repo": None, "example_inferred": None,
                      "refresh_since": None}


def reset_min_rule_warnings() -> None:
    _min_rule_warnings.update(count=0, example_repo=None, example_inferred=None,
                             refresh_since=None)


def print_min_rule_summary() -> None:
    """Print a single summary if --refresh-since was later than some repos'
    inferred watermark (the min rule kept the earlier value, so no
    un-fetched data is skipped)."""
    if _min_rule_warnings["count"]:
        print(
            f"--refresh-since {_min_rule_warnings['refresh_since']} is later than the "
            f"inferred watermark for {_min_rule_warnings['count']} repo(s) (e.g. "
            f"{_min_rule_warnings['example_inferred']} for {_min_rule_warnings['example_repo']}); "
            f"the min rule keeps the earlier inferred value, so no un-fetched data is skipped.",
            file=sys.stderr,
        )


def resolve_watermark(
    repo_dir: Path,
    analysis_period: str,
    refresh_since: datetime | None = None,
) -> datetime | None:
    """Effective W = min of all present candidates (state.json, inferred
    from cached CSVs, --refresh-since floor). Returns None if no candidate
    exists (caller should then do a full analysis)."""
    candidates: list[datetime] = []

    state = read_repo_state(repo_dir)
    if state is not None:
        if state_matches_analysis_period(state, analysis_period):
            w = parse_iso(state.get("watermark"))
            if w:
                candidates.append(w)
        else:
            print(
                f"state.json in {repo_dir} has analysis_period="
                f"{state.get('analysis_period')!r}, current is {analysis_period!r}: "
                f"watermark invalidated (--analysis-date changed), ignoring it.",
                file=sys.stderr,
            )

    inferred = infer_watermark_from_repo(repo_dir)
    if inferred:
        candidates.append(inferred)

    if refresh_since is not None:
        if inferred and refresh_since > inferred:
            _min_rule_warnings["count"] += 1
            if _min_rule_warnings["example_repo"] is None:
                _min_rule_warnings.update(example_repo=repo_dir, example_inferred=inferred,
                                          refresh_since=refresh_since.isoformat())
        candidates.append(refresh_since)

    if not candidates:
        return None
    return min(candidates)


def write_repo_state(repo_dir: Path, analysis_period: str, watermark: datetime) -> None:
    """Write state.json {analysis_period, watermark} atomically.

    Call only after all of the repo's CSVs are written (watermark-last
    ordering): a crash before this leaves the old W in place and the next
    refresh simply re-fetches the window, idempotently.
    """
    if watermark.tzinfo is None:
        watermark = watermark.replace(tzinfo=timezone.utc)
    _atomic_write_json(
        Path(repo_dir) / STATE_FILENAME,
        {"analysis_period": analysis_period, "watermark": watermark.isoformat()},
    )


def read_experiment_manifest(exp_dir: Path) -> dict | None:
    """Read the experiment-level manifest next to the reports, or None."""
    path = Path(exp_dir) / MANIFEST_FILENAME
    if not path.exists():
        return None
    try:
        with open(path, encoding="utf-8") as f:
            manifest = json.load(f)
        return manifest if isinstance(manifest, dict) else None
    except (json.JSONDecodeError, OSError):
        return None


def write_experiment_manifest(
    exp_dir: Path, analysis_period: str, watermark: datetime
) -> None:
    """Write the experiment-level manifest {analysis_period, watermark: T}
    next to the reports, so the next refresh needs no argument. Call only
    after the (combined) report is saved."""
    if watermark.tzinfo is None:
        watermark = watermark.replace(tzinfo=timezone.utc)
    exp_dir = Path(exp_dir)
    exp_dir.mkdir(parents=True, exist_ok=True)
    _atomic_write_json(
        exp_dir / MANIFEST_FILENAME,
        {"analysis_period": analysis_period, "watermark": watermark.isoformat()},
    )
