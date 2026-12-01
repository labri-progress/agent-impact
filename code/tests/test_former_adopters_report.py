"""Test for reports/former_adopters.py (bead agent-impact-0uo).

Run from code/:  uv run python tests/test_former_adopters_report.py
"""
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from find_tools import ToolMetrics, ToolResult
from reports.former_adopters import collect_former_adopter_rows
from utils.import_export import write_dataclasses_to_csv

T1 = datetime(2026, 4, 1, tzinfo=timezone.utc)
T2 = datetime(2026, 9, 1, tzinfo=timezone.utc)
MISSING = datetime(2026, 12, 1, tzinfo=timezone.utc)


def test_collect_former_adopter_rows():
    with tempfile.TemporaryDirectory() as td:
        exp = Path(td)
        # one former adopter repo
        repo = exp / "no_longer_visible_adopters" / "a-b"
        tools = repo / "tools"
        (tools / "deleted").mkdir(parents=True)
        (tools / "deleted" / "Generic_AGENTS.md").write_text("old content\n")
        write_dataclasses_to_csv(
            tools / "tool_files.csv",
            [ToolResult("Generic", "AGENTS.md", present_at_head=False)],
            ToolResult,
        )
        write_dataclasses_to_csv(
            tools / "tool_metrics.csv",
            [ToolMetrics("Generic", str(tools / "deleted" / "Generic_AGENTS.md"),
                         T1, T2, 5, 2, present_at_head=False, first_missing_at=MISSING)],
            ToolMetrics,
        )
        # one still-active adopter: must NOT appear
        repo2 = exp / "tool_only_adopters" / "c-d"
        tools2 = repo2 / "tools"
        tools2.mkdir(parents=True)
        write_dataclasses_to_csv(
            tools2 / "tool_files.csv",
            [ToolResult("Generic", "AGENTS.md")],  # present_at_head=True
            ToolResult,
        )
        write_dataclasses_to_csv(
            tools2 / "tool_metrics.csv",
            [ToolMetrics("Generic", str(tools2 / "Generic_AGENTS.md"), T1, T2, 5, 2)],
            ToolMetrics,
        )

        df = collect_former_adopter_rows(exp)
        assert len(df) == 1, df
        row = df.iloc[0]
        assert row["github_url"] == "https://github.com/a/b"
        assert row["class"] == "no_longer_visible_adopters"
        assert row["tool"] == "Generic"
        assert row["file_path"] == "AGENTS.md"
        assert row["first_missing_at"] == MISSING
        assert row["added_timestamp"] == T1
        assert "deleted" in row["snapshot"]
    print("ok: former_adopters report collects only not-at-HEAD tool files")


if __name__ == "__main__":
    test_collect_former_adopter_rows()
    print("all former-adopters report tests passed")
