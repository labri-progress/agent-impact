"""Manual-inspection queue for former adopters (bead agent-impact-0uo).

Scans every repo dir of an experiment (including no_longer_visible_adopters)
for tool files that matched the heuristics in a previous run but are gone at
HEAD (present_at_head=False in tools/tool_files.csv / tool_metrics.csv), and
writes one row per deleted tool file: github_url, tool, file_path,
added_timestamp, last_modification, first_missing_at — sortable by
first_missing_at. The content snapshots are kept under tools/deleted/.

Usage: uv run python reports/former_adopters.py <experiment_dir> [--sort first_missing_at]
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from find_tools import ToolMetrics, ToolResult, encode_path
from reports.common import default_args, set_input_path, write_file
from utils.import_export import read_dataclasses_from_csv


def collect_former_adopter_rows(exp_dir: Path) -> pd.DataFrame:
    rows: list[dict] = []
    for tool_files_csv in sorted(exp_dir.rglob("tools/tool_files.csv")):
        repo_dir = tool_files_csv.parent.parent
        class_dir = repo_dir.parent.name
        repo_name = repo_dir.name
        github_url = f"https://github.com/{repo_name.replace('-', '/', 1)}"
        try:
            results = read_dataclasses_from_csv(tool_files_csv, ToolResult)
        except Exception as e:
            print(f"skipping unreadable {tool_files_csv}: {e}", file=sys.stderr)
            continue
        metrics_csv = tool_files_csv.parent / "tool_metrics.csv"
        metrics_by_snap: dict[str, ToolMetrics] = {}
        if metrics_csv.exists():
            try:
                metrics_by_snap = {
                    Path(tm.file_path).name: tm
                    for tm in read_dataclasses_from_csv(metrics_csv, ToolMetrics)
                }
            except Exception as e:
                print(f"skipping unreadable {metrics_csv}: {e}", file=sys.stderr)
        for tr in results:
            if tr.present_at_head:
                continue
            m = metrics_by_snap.get(f"{tr.tool}_{encode_path(tr.file_path)}")
            rows.append({
                "github_url": github_url,
                "class": class_dir,
                "tool": tr.tool,
                "file_path": tr.file_path,
                "added_timestamp": m.added_timestamp if m else None,
                "last_modification": m.last_modification if m else None,
                "first_missing_at": m.first_missing_at if m else None,
                "snapshot": m.file_path if m else "",
            })
    return pd.DataFrame(rows)


def main():
    parser = default_args("Former adopters: tool files deleted at HEAD (manual inspection queue)")
    _ = parser.add_argument("--sort", type=str, default="first_missing_at",
                            help="Column to sort by (default: first_missing_at)")
    args = parser.parse_args()
    set_input_path(args.input)

    exp_dir = Path(args.input)
    df = collect_former_adopter_rows(exp_dir)
    if df.empty:
        print("No former adopters found (no tool files with present_at_head=False).")
        return
    if args.sort in df.columns:
        df = df.sort_values(args.sort, na_position="last")
    out = df.to_csv(index=False)
    write_file("former_adopters.csv", out)
    print(f"Wrote {len(df)} deleted tool files across "
          f"{df['github_url'].nunique()} repos to former_adopters.csv")


if __name__ == "__main__":
    main()
