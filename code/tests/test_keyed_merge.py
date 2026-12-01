"""Tests for keyed CSV merges in refresh mode (bead agent-impact-5bl).

Run from code/:  uv run python tests/test_keyed_merge.py
"""
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from find_tools import ToolResult
from repo_analyzer import RepoAnalyzer
from utils.import_export import (
    merge_dataclasses_to_csv,
    read_dataclasses_from_csv,
    write_dataclasses_to_csv,
)

KEY = lambda tr: tr.file_path


def test_merge_idempotent_and_new_wins():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "tool_files.csv"
        write_dataclasses_to_csv(p, [ToolResult("copilot", "a.md"), ToolResult("copilot", "b.md")], ToolResult)
        # re-fetch window: "a.md" comes again (dupe), "c.md" is new, "b.md" stays old
        merge_dataclasses_to_csv(p, [ToolResult("copilot", "a.md"), ToolResult("cursor", "c.md")], ToolResult, KEY)
        rows = read_dataclasses_from_csv(p, ToolResult)
        paths = sorted(r.file_path for r in rows)
        assert paths == ["a.md", "b.md", "c.md"], paths
        # new object wins on conflict: re-fetch with a flag flipped
        merge_dataclasses_to_csv(p, [ToolResult("copilot", "a.md", present_at_head=False)], ToolResult, KEY)
        rows = {r.file_path: r for r in read_dataclasses_from_csv(p, ToolResult)}
        assert rows["a.md"].present_at_head is False
        assert rows["b.md"].present_at_head is True
        assert len(rows) == 3
    print("ok: merge is idempotent, new wins on key conflict, old-only keys kept")


def test_merge_corrupt_old_is_preserved():
    import utils.import_export as ie

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "x.csv"
        p.write_text("tool,file_path\nold,old.md\n")
        orig = ie.read_dataclasses_from_csv

        def boom(filename, cls):
            raise ValueError("simulated unreadable cache")

        ie.read_dataclasses_from_csv = boom
        try:
            merge_dataclasses_to_csv(p, [ToolResult("t", "n.md")], ToolResult, KEY)
        finally:
            ie.read_dataclasses_from_csv = orig
        rows = orig(p, ToolResult)
        assert [r.file_path for r in rows] == ["n.md"]
        backups = list(Path(td).glob("x.csv.corrupt-*"))
        assert len(backups) == 1 and backups[0].read_text().startswith("tool,file_path")
    print("ok: unreadable old file backed up, merge starts fresh")


def test_write_csv_gates_on_watermark():
    with tempfile.TemporaryDirectory() as td:
        w = datetime(2026, 9, 18, tzinfo=timezone.utc)
        p = Path(td) / "out.csv"
        write_dataclasses_to_csv(p, [ToolResult("t", "old.md")], ToolResult)

        full = RepoAnalyzer(exp_name="t", github_url="https://github.com/a/b", base_dir=td)
        full._write_csv(p, [ToolResult("t", "new.md")], ToolResult, key_fn=KEY)
        rows = read_dataclasses_from_csv(p, ToolResult)
        assert [r.file_path for r in rows] == ["new.md"]  # full run overwrites

        write_dataclasses_to_csv(p, [ToolResult("t", "old.md")], ToolResult)
        refresh = RepoAnalyzer(exp_name="t", github_url="https://github.com/a/b",
                               base_dir=td, watermark=w)
        refresh._write_csv(p, [ToolResult("t", "new.md")], ToolResult, key_fn=KEY)
        rows = sorted(r.file_path for r in read_dataclasses_from_csv(p, ToolResult))
        assert rows == ["new.md", "old.md"], rows  # refresh merges
    print("ok: _write_csv merges only in refresh mode (watermark set)")


if __name__ == "__main__":
    test_merge_idempotent_and_new_wins()
    test_merge_corrupt_old_is_preserved()
    test_write_csv_gates_on_watermark()
    print("all keyed-merge tests passed")
