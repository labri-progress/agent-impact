#!/usr/bin/env python3
"""
Generates final summary reports from per-block detailed metrics.

This script is designed to be run after the block-based pipeline has
processed all chunks. It scans the output directories of all blocks,
finds the per-repository metric files, and aggregates them to create
the final, globally accurate summary reports:
1. A global summary CSV aggregating all projects.
2. A per-tool adoption CSV showing when each tool was first used across all projects.
"""

import argparse
import csv
import sys
import os
from pathlib import Path
from datetime import datetime
from typing import Dict, List
import pandas as pd

def parse_args():
    parser = argparse.ArgumentParser(
        description="Aggregate per-repository metrics and generate final summary and statistics reports."
    )
    parser.add_argument('blocks_root_dir', help='The root output directory containing all block subdirectories (e.g., block_1/, block_2/).')
    parser.add_argument('--combined-csv', required=True, help='Path to the combined metadata CSV (e.g., 4_metadata_extracted_combined.csv).')
    parser.add_argument('--output-dir', required=True, help='Directory to save the final summary reports (e.g., global_summary.csv).')
    parser.add_argument('--patterns-csv', required=True, help='The same patterns.csv file used in the pipeline, to know which tools to summarize.')
    return parser.parse_args()

def load_tool_names(patterns_csv: str) -> List[str]:
    """Loads the list of tool names from the patterns file."""
    try:
        with open(patterns_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            # Use a set to get unique tool names, then convert to a sorted list
            tool_names = sorted(list(set(row['tool_name'] for row in reader)))
        return tool_names
    except FileNotFoundError:
        print(f"Error: Patterns CSV file not found at {patterns_csv}", file=sys.stderr)
        sys.exit(1)
    except KeyError:
        print(f"Error: 'tool_name' column not found in {patterns_csv}", file=sys.stderr)
        sys.exit(1)

def timestamp_to_str(ts: float) -> str:
    """Converts a Unix timestamp to a string."""
    if ts is None or pd.isna(ts):
        return ""
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")

def write_adoption_statistics(output_dir: Path, combined_df: pd.DataFrame, all_tools: List[str]):
    """Calculates and writes the adoption_statistics.csv file."""
    print("Generating adoption statistics...")
    output_file = output_dir / 'adoption_statistics.csv'
    
    total_repos = len(combined_df)
    # Ensure boolean conversion works for various string inputs ('True', 'true', 'False', 'false', '')
    adopters = combined_df[combined_df['uses_any_tool'].astype(str).str.lower() == 'true']
    repos_using_any_tool = len(adopters)

    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['metric', 'value', 'percentage'])

        any_tool_pct = (repos_using_any_tool / total_repos * 100) if total_repos else 0

        writer.writerow(['total_repositories_analyzed', total_repos, f'{100.0:.1f}%'])
        writer.writerow(['repos_using_any_tool', repos_using_any_tool, f'{any_tool_pct:.1f}%'])
        writer.writerow(['repos_using_no_tools', total_repos - repos_using_any_tool, f'{100 - any_tool_pct:.1f}%'])
        writer.writerow([])

        for tool in all_tools:
            # Count how many repos use this specific tool
            tool_column = f'uses_{tool}'
            if tool_column in combined_df.columns:
                # Count non-zero values for the tool's usage column
                count = combined_df[tool_column].astype(float).fillna(0).astype(bool).sum()
                pct = (count / total_repos * 100) if total_repos else 0
                writer.writerow([f'{tool}_adoption', count, f'{pct:.1f}%'])
            else:
                writer.writerow([f'{tool}_adoption', 0, '0.0%'])

    print(f"Adoption statistics written to: {output_file}")


def main():
    args = parse_args()
    blocks_root_dir = Path(args.blocks_root_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Loading tool names from {args.patterns_csv}...")
    all_tools = load_tool_names(args.patterns_csv)
    if not all_tools:
        print("No tool names found in patterns file. Exiting.")
        sys.exit(0)

    print(f"Scanning for per-project metric files in subdirectories of {blocks_root_dir}...")
    
    project_metric_files = list(blocks_root_dir.glob('block_*/detailed_reports/projects/*_metrics.csv'))
    
    if not project_metric_files:
        print("Warning: No per-project metric files found. No summaries will be generated.", file=sys.stderr)
    else:
        print(f"Found {len(project_metric_files)} project metric files to aggregate.")

        global_summary_rows = []
        tool_adoption_map = {tool: {} for tool in all_tools}

        for metric_file in project_metric_files:
            repo_name = metric_file.stem.replace('_metrics', '')
            try:
                with open(metric_file, 'r', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    metrics = list(reader)
                
                if not metrics:
                    continue

                # Aggregates for global and tool summaries
                total_lines = sum(int(m['lines']) for m in metrics)
                total_mods = sum(int(m['modifications']) for m in metrics)
                
                valid_timestamps = [
                    datetime.strptime(m['added_timestamp'], "%Y-%m-%d %H:%M:%S").timestamp()
                    for m in metrics if m['added_timestamp']
                ]
                earliest_added = min(valid_timestamps) if valid_timestamps else None

                global_summary_rows.append([
                    repo_name, timestamp_to_str(earliest_added), len(metrics),
                    total_lines, total_mods
                ])

                for tool in all_tools:
                    tool_timestamps = [
                        datetime.strptime(m['added_timestamp'], "%Y-%m-%d %H:%M:%S").timestamp()
                        for m in metrics if m['tool_name'] == tool and m['added_timestamp']
                    ]
                    if tool_timestamps:
                        tool_adoption_map[tool][repo_name] = min(tool_timestamps)

            except Exception as e:
                print(f"Warning: Could not process file {metric_file}. Error: {e}", file=sys.stderr)
                continue

        # --- Write Global Summary CSV ---
        global_csv_path = output_dir / "global_summary.csv"
        print(f"Writing global summary to {global_csv_path}...")
        with open(global_csv_path, 'w', newline='', encoding='utf-8') as globalcsv:
            writer = csv.writer(globalcsv)
            writer.writerow(['repo', 'first_file_added_timestamp', 'total_files', 'total_lines', 'total_modifications'])
            global_summary_rows.sort()
            writer.writerows(global_summary_rows)

        # --- Write Per-Tool Adoption CSVs ---
        tools_dir = output_dir / "tools"
        tools_dir.mkdir(parents=True, exist_ok=True)
        print(f"Writing per-tool adoption summaries to {tools_dir}...")
        for tool, repo_map in tool_adoption_map.items():
            if not repo_map:
                continue
            tool_csv_path = tools_dir / f"{tool}_adoption.csv"
            with open(tool_csv_path, 'w', newline='', encoding='utf-8') as toolcsv:
                writer = csv.writer(toolcsv)
                writer.writerow(['repo', 'first_adoption_timestamp'])
                # Sort by repo name for consistent output
                for repo_name, ts in sorted(repo_map.items()):
                    writer.writerow([repo_name, timestamp_to_str(ts)])

    # --- Generate Adoption Statistics from Combined CSV ---
    try:
        print(f"Loading combined data from {args.combined_csv} for statistics...")
        combined_df = pd.read_csv(args.combined_csv)
        write_adoption_statistics(output_dir, combined_df, all_tools)
    except FileNotFoundError:
        print(f"Error: Combined CSV '{args.combined_csv}' not found. Cannot generate adoption statistics.", file=sys.stderr)
    except Exception as e:
        print(f"Error generating adoption statistics: {e}", file=sys.stderr)


    print("\n✅ Final summary reports generated successfully!")

if __name__ == '__main__':
    main()
