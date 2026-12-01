"""Tests for schema evolution defaults (bead agent-impact-3h0).

Old (sep-26) CSVs lack present_at_head / first_missing_at / former_tool_use;
reading them must yield the field defaults, and new fields must round-trip.

Run from code/:  uv run python tests/test_schema_defaults.py
"""
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from find_tools import ToolMetrics, ToolResult
from repo_analyzer import AnalysisResult
from utils.import_export import (
    deserialize_value,
    read_dataclasses_from_csv,
    row_to_dataclass,
    write_dataclasses_to_csv,
)


def test_missing_column_falls_back_to_default():
    # simulate an old CSV row without the new columns
    row = {"tool": "copilot", "file_path": ".github/copilot-instructions.md"}
    tr = row_to_dataclass(row, ToolResult)
    assert tr.present_at_head is True

    row = {
        "tool": "copilot",
        "file_path": ".github/copilot-instructions.md",
        "added_timestamp": "2026-01-01T00:00:00+00:00",
        "last_modification": "2026-02-01T00:00:00+00:00",
        "lines": "10",
        "modifications": "2",
    }
    tm = row_to_dataclass(row, ToolMetrics)
    assert tm.present_at_head is True
    assert tm.first_missing_at is None
    assert isinstance(tm.added_timestamp, datetime)

    old_report_row = {"github_url": "https://github.com/a/b", "error": ""}
    # AnalysisResult has many required fields; just check the default logic
    # via a minimal dataclass instead
    @dataclass
    class Mini:
        a: str
        flag: bool = False
        when: datetime | None = None

    m = row_to_dataclass({"a": "x"}, Mini)
    assert m.flag is False and m.when is None
    print("ok: missing columns fall back to field defaults")


def test_optional_datetime_parsing():
    v = deserialize_value("2026-09-01T12:00:00+00:00", datetime | None)
    assert v == datetime(2026, 9, 1, 12, tzinfo=timezone.utc), repr(v)
    assert deserialize_value(None, datetime | None) is None
    assert deserialize_value("", datetime | None) is None
    print("ok: datetime | None parses to datetime")


def test_new_fields_roundtrip():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "tool_metrics.csv"
        missing_at = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
        rows = [
            ToolMetrics("copilot", ".github/copilot.md",
                        datetime(2026, 1, 1, tzinfo=timezone.utc),
                        datetime(2026, 6, 1, tzinfo=timezone.utc), 10, 3),
            ToolMetrics("copilot", ".github/OLD.md",
                        datetime(2026, 1, 1, tzinfo=timezone.utc),
                        datetime(2026, 6, 1, tzinfo=timezone.utc), 5, 1,
                        present_at_head=False, first_missing_at=missing_at),
        ]
        write_dataclasses_to_csv(p, rows, ToolMetrics)
        back = read_dataclasses_from_csv(p, ToolMetrics)
        assert back[0].present_at_head is True and back[0].first_missing_at is None
        assert back[1].present_at_head is False
        assert back[1].first_missing_at == missing_at, repr(back[1].first_missing_at)
        assert isinstance(back[1].first_missing_at, datetime)
    print("ok: present_at_head / first_missing_at round-trip through CSV")


def test_analysis_result_default():
    # _make_interrupted_result-style construction without former_tool_use
    r = AnalysisResult(
        github_url="u", path="", log_path="", tool_use=False, commit_use=False,
        ignored_tools=False, adoption_date=None, last_file_change=None, ratio=None,
        adoption_ratio=None, since_adoption_commits=None, recent_ratio=None,
        recent_commits=None, sampled=False, duration=__import__("datetime").timedelta(0),
        error="interrupted: pending",
    )
    assert r.former_tool_use is False
    print("ok: AnalysisResult.former_tool_use defaults to False")


if __name__ == "__main__":
    test_missing_column_falls_back_to_default()
    test_optional_datetime_parsing()
    test_new_fields_roundtrip()
    test_analysis_result_default()
    print("all schema-default tests passed")
