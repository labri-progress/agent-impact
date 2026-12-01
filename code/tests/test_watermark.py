"""Unit tests for utils/watermark.py (bead agent-impact-74a).

Run from code/:  uv run python tests/test_watermark.py
"""
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import watermark as wm


def test_parse_date_arg():
    d = wm.parse_date_arg("2026-09-01")
    assert d == datetime(2026, 9, 1, tzinfo=timezone.utc), d
    dt = wm.parse_date_arg("2026-09-01T12:30:00Z")
    assert dt == datetime(2026, 9, 1, 12, 30, tzinfo=timezone.utc), dt
    naive = wm.parse_date_arg("2026-09-01T12:30:00")
    assert naive.tzinfo == timezone.utc
    print("ok: parse_date_arg")


def _make_repo(root: Path, ratios_period_end=None, pr_updated_at=None) -> Path:
    repo = root / "repo"
    (repo / "pull_requests").mkdir(parents=True)
    if ratios_period_end is not None:
        (repo / "ratios.csv").write_text(
            "name,period_end\noverall," + ratios_period_end + "\n"
        )
    if pr_updated_at is not None:
        (repo / "pull_requests" / "pr_list.csv").write_text(
            "number,updated_at\n1," + pr_updated_at + "\n"
        )
    return repo


def test_infer_watermark():
    with tempfile.TemporaryDirectory() as td:
        repo = _make_repo(
            Path(td),
            ratios_period_end="2026-09-15T10:00:00+00:00",
            pr_updated_at="2026-09-14T08:00:00+00:00",
        )
        inferred = wm.infer_watermark_from_repo(repo)
        assert inferred == datetime(2026, 9, 15, 10, tzinfo=timezone.utc), inferred

        # mtime fallback when no CSVs
        empty = Path(td) / "empty"
        empty.mkdir()
        (empty / "files.txt").write_text("a\n")
        assert wm.infer_watermark_from_repo(empty) is not None
        assert wm.infer_watermark_from_repo(Path(td) / "missing") is None
    print("ok: infer_watermark_from_repo")


def test_resolve_watermark_min_rule():
    with tempfile.TemporaryDirectory() as td:
        repo = _make_repo(
            Path(td), ratios_period_end="2026-09-15T10:00:00+00:00"
        )
        # no state.json: min(inferred, refresh_since)
        w = wm.resolve_watermark(
            repo, "2025-01-01", refresh_since=wm.parse_date_arg("2026-09-01")
        )
        assert w == datetime(2026, 9, 1, tzinfo=timezone.utc), w

        # state.json earlier than inferred -> state wins (min)
        wm.write_repo_state(
            repo, "2025-01-01", datetime(2026, 9, 10, tzinfo=timezone.utc)
        )
        w = wm.resolve_watermark(repo, "2025-01-01", refresh_since=None)
        assert w == datetime(2026, 9, 10, tzinfo=timezone.utc), w

        # analysis_period mismatch invalidates state.json -> inferred wins
        w = wm.resolve_watermark(repo, "2026-01-01", refresh_since=None)
        assert w == datetime(2026, 9, 15, 10, tzinfo=timezone.utc), w

        # refresh_since later than inferred -> inferred wins (min), no skip
        w = wm.resolve_watermark(
            repo, "2025-01-01", refresh_since=wm.parse_date_arg("2026-09-20")
        )
        assert w == datetime(2026, 9, 10, tzinfo=timezone.utc), w

        # nothing at all -> None
        assert wm.resolve_watermark(Path(td) / "nope", "2025-01-01") is None
    print("ok: resolve_watermark min rule")


def test_state_and_manifest_roundtrip():
    with tempfile.TemporaryDirectory() as td:
        repo = _make_repo(Path(td))
        when = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
        wm.write_repo_state(repo, "2025-01-01", when)
        state = wm.read_repo_state(repo)
        assert state["analysis_period"] == "2025-01-01"
        assert wm.parse_iso(state["watermark"]) == when
        # atomic write leaves no .tmp behind
        assert not (repo / "state.json.tmp").exists()
        # corrupt state.json reads as None
        (repo / "state.json").write_text("{not json")
        assert wm.read_repo_state(repo) is None

        exp = Path(td) / "exp"
        wm.write_experiment_manifest(exp, "2025-01-01", when)
        manifest = wm.read_experiment_manifest(exp)
        assert manifest == {
            "analysis_period": "2025-01-01",
            "watermark": when.isoformat(),
        }
        assert json.loads((exp / "manifest.json").read_text())["watermark"] == when.isoformat()
    print("ok: state.json / manifest.json roundtrip")


if __name__ == "__main__":
    test_parse_date_arg()
    test_infer_watermark()
    test_resolve_watermark_min_rule()
    test_state_and_manifest_roundtrip()
    print("all watermark tests passed")
