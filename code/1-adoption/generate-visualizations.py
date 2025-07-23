#!/usr/bin/env python3
"""
Generates all adoption-related visualizations from the detailed reports.

This script combines the functionality of the previous individual and stacked
plot generators into a single, coherent tool. It produces:
1. An individual adoption timeline plot for each tool.
2. A timeline plot for the global summary.
3. A stacked area plot showing the adoption of the top N tools over time.
"""

import argparse
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path
from datetime import datetime

def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate all adoption timeline visualizations from metric CSVs."
    )
    parser.add_argument('input_dir', help='Directory containing the detailed reports (output of extract-pattern-metadata.py)')
    parser.add_argument('-o', '--output-dir', required=True, help='Directory to save the output PDF plots.')
    parser.add_argument('-s', '--start-date', default='2024-01-01', help='Start date for timelines in YYYY-MM-DD format (default: 2024-01-01).')
    parser.add_argument('-n', '--top-n', type=int, default=6, help='Number of top tools to show individually in the stacked plot (default: 6).')
    return parser.parse_args()

def parse_timestamp(s):
    s = s.strip()
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None

# --- Plotting Functions ---

def plot_individual_timeline(timestamps, title, output_path, start_date):
    if not timestamps:
        print(f"[WARN] No data to plot for {title}")
        return

    start_date_parsed = datetime.strptime(start_date, "%Y-%m-%d")
    timestamps = sorted([ts for ts in timestamps if ts >= start_date_parsed])

    if not timestamps:
        dates = [start_date_parsed.date()]
        cumulative = [0]
    else:
        dates = [start_date_parsed.date()] + [ts.date() for ts in timestamps]
        cumulative = list(range(len(dates)))

    plt.figure(figsize=(10, 6))
    plt.step(dates, cumulative, where='post', label='Cumulative Adoption')
    plt.xlabel('Date')
    plt.ylabel('Cumulative Number of Projects')
    plt.title(f'Adoption Timeline: {title}')
    plt.grid(True, linestyle='--', alpha=0.6)
    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()
    print(f"[INFO] Wrote individual plot to {output_path}")

def plot_stacked_timeline(df_top, output_path):
    plt.figure(figsize=(12, 7))
    colors = plt.get_cmap('tab10').colors
    
    df_top.plot.area(
        stacked=True,
        color=[colors[i % len(colors)] for i in range(df_top.shape[1])],
        alpha=0.85,
        linewidth=0.5
    )

    plt.xlabel('Date')
    plt.ylabel('Cumulative Number of Projects')
    plt.title('Stacked Adoption Timeline (Top Tools + Other)')
    plt.legend(title='Tool', loc='upper left')
    plt.grid(axis='y', linestyle='--', alpha=0.5)
    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()
    print(f"[INFO] Wrote stacked plot to {output_path}")

# --- Data Processing Functions ---

def load_all_tool_adoptions(tools_dir):
    all_adoptions = {}
    for csv_file in sorted(tools_dir.glob('*_adoption.csv')):
        tool_name = csv_file.stem.replace('_adoption', '')
        try:
            df = pd.read_csv(csv_file)
            timestamps = [
                parse_timestamp(ts)
                for ts in df['first_adoption_timestamp']
                if pd.notnull(ts) and parse_timestamp(ts) is not None
            ]
            if timestamps:
                all_adoptions[tool_name] = timestamps
        except Exception as e:
            print(f"[ERROR] Could not read or process {csv_file}: {e}")
            continue
    return all_adoptions

def build_cumulative_df(all_adoptions, start_date):
    tool_date_counts = {}
    for tool, timestamps in all_adoptions.items():
        dates = [ts.date() for ts in timestamps]
        s = pd.Series(1, index=pd.to_datetime(dates))
        daily_counts = s.groupby(level=0).sum()
        tool_date_counts[tool] = daily_counts

    if not tool_date_counts:
        return None

    min_data_date = min(s.index.min() for s in tool_date_counts.values())
    max_data_date = max(s.index.max() for s in tool_date_counts.values())

    all_dates = pd.date_range(start=min_data_date, end=max_data_date, freq='D')
    df = pd.DataFrame(index=all_dates)
    for tool, daily_counts in tool_date_counts.items():
        df[tool] = daily_counts.reindex(all_dates, fill_value=0)
    
    df = df.fillna(0).cumsum()

    start_date_parsed = pd.to_datetime(start_date)
    df_cum = df[df.index >= start_date_parsed].copy()

    if not df_cum.empty:
        initial = df_cum.iloc[0]
        df_cum = df_cum - initial
    
    return df_cum

def split_top_and_other(df_cum, top_n):
    if df_cum.empty:
        return df_cum
    total_counts = df_cum.iloc[-1]
    top_tools = total_counts.nlargest(top_n).index.tolist()
    other_tools = [col for col in df_cum.columns if col not in top_tools]

    df_top = df_cum[top_tools].copy()
    if other_tools:
        df_top['Other'] = df_cum[other_tools].sum(axis=1)
    
    return df_top

def main():
    args = parse_args()
    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    
    output_dir.mkdir(parents=True, exist_ok=True)

    # --- Process Tool Adoptions for Both Plot Types ---
    tools_dir = input_dir / "tools"
    if not tools_dir.is_dir():
        print(f"[ERROR] No 'tools' directory found in {input_dir}. Cannot generate plots.")
        return

    all_adoptions = load_all_tool_adoptions(tools_dir)
    if not all_adoptions:
        print("[WARN] No valid tool adoption data found.")
        return

    # --- 1. Generate Individual Tool Plots ---
    print("\n--- Generating Individual Tool Timelines ---")
    for tool_name, timestamps in all_adoptions.items():
        output_path = output_dir / f"timeline_{tool_name}.pdf"
        plot_individual_timeline(timestamps, tool_name, output_path, args.start_date)

    # --- 2. Generate Global Summary Plot ---
    print("\n--- Generating Global Summary Timeline ---")
    global_csv = input_dir / "global_summary.csv"
    if global_csv.exists():
        try:
            df = pd.read_csv(global_csv)
            global_timestamps = [
                parse_timestamp(ts)
                for ts in df['first_file_added_timestamp']
                if pd.notnull(ts) and parse_timestamp(ts) is not None
            ]
            output_path = output_dir / "timeline_global_summary.pdf"
            plot_individual_timeline(global_timestamps, 'Global Summary', output_path, args.start_date)
        except Exception as e:
            print(f"[ERROR] Could not process {global_csv}: {e}")
    else:
        print(f"[WARN] No global_summary.csv found in {input_dir}")

    # --- 3. Generate Stacked Plot ---
    print("\n--- Generating Stacked Adoption Timeline ---")
    df_cum = build_cumulative_df(all_adoptions, args.start_date)
    if df_cum is None or df_cum.empty:
        print("[WARN] Could not build cumulative DataFrame for stacked plot.")
        return

    df_top = split_top_and_other(df_cum, top_n=args.top_n)
    output_path = output_dir / "timeline_stacked_adoption.pdf"
    plot_stacked_timeline(df_top, output_path)

    print("\n✅ All visualizations generated successfully.")

if __name__ == '__main__':
    main()
