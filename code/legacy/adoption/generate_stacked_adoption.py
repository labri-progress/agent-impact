#!/usr/bin/env python3

import argparse
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path
from datetime import datetime

def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate stacked adoption timeline from metrics output."
    )
    parser.add_argument('input_dir', help='Directory containing output of previous metrics script')
    parser.add_argument('-o', '--output', default='stacked_adoption_timeline.pdf',
                        help='Filename for the output PDF')
    parser.add_argument('-n', '--top-n', type=int, default=6,
                        help='Number of top tools to show individually (default: 6)')
    parser.add_argument('-s', '--start-date', default='2024-01-01',
                        help='Start date for timeline in YYYY-MM-DD format (default: 2024-01-01)')
    return parser.parse_args()


def parse_timestamp(s):
    s = s.strip()
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None

def load_all_adoptions(tools_dir):
    all_adoptions = {}
    for csv_file in tools_dir.glob('*_adoption.csv'):
        tool_name = csv_file.stem.replace('_adoption', '')
        try:
            df = pd.read_csv(csv_file)
        except Exception as e:
            print(f"[ERROR] Could not read {csv_file}: {e}")
            continue

        timestamps = [
            parse_timestamp(ts)
            for ts in df['first_adoption_timestamp']
            if pd.notnull(ts) and parse_timestamp(ts) is not None
        ]

        if timestamps:
            all_adoptions[tool_name] = timestamps

    return all_adoptions

def build_cumulative_df(all_adoptions, start_date):
    # Flatten dates
    tool_date_counts = {}
    for tool, timestamps in all_adoptions.items():
        dates = [ts.date() for ts in timestamps]
        s = pd.Series(1, index=pd.to_datetime(dates))
        daily_counts = s.groupby(level=0).sum()
        tool_date_counts[tool] = daily_counts

    if not tool_date_counts:
        print("[WARN] No adoption data found.")
        return None

    # Determine range
    min_data_date = min(s.index.min() for s in tool_date_counts.values())
    max_data_date = max(s.index.max() for s in tool_date_counts.values())

    all_dates = pd.date_range(start=min_data_date, end=max_data_date, freq='D')
    df = pd.DataFrame(index=all_dates)
    for tool, daily_counts in tool_date_counts.items():
        df[tool] = daily_counts.reindex(all_dates, fill_value=0)
    df = df.fillna(0)
    df_cum = df.cumsum()

    # FILTER by start-date
    start_date_parsed = pd.to_datetime(start_date)
    df_cum = df_cum[df_cum.index >= start_date_parsed].copy()

    # Rebase cumulative counts so they start at 0
    if not df_cum.empty:
        initial = df_cum.iloc[0]
        df_cum = df_cum - initial

    return df_cum



def split_top_and_other(df_cum, top_n):
    total_counts = df_cum.iloc[-1]
    top_tools = total_counts.nlargest(top_n).index.tolist()
    other_tools = [col for col in df_cum.columns if col not in top_tools]

    df_top = df_cum[top_tools].copy()
    if other_tools:
        df_top['Other'] = df_cum[other_tools].sum(axis=1)

    return df_top

def plot_stacked(df_top, output_pdf):
    plt.figure(figsize=(12, 7))
    colors = plt.get_cmap('tab10').colors

    df_top.plot.area(
        stacked=True,
        color=[colors[i % len(colors)] for i in range(df_top.shape[1])],
        alpha=0.85
    )

    plt.xlabel('Date')
    plt.ylabel('Cumulative Number of Projects')
    plt.title('Stacked Adoption Timeline (Top Tools + Other)')
    plt.legend(title='Tool', loc='upper left')
    plt.grid(axis='y', linestyle='--', alpha=0.5)
    plt.tight_layout()
    plt.savefig(output_pdf)
    plt.close()
    print(f"[INFO] Wrote {output_pdf}")


def plot_stacked_hatched(df_top, output_pdf):

    dates = df_top.index
    series = df_top.columns
    data = df_top.T.values

    fig, ax = plt.subplots(figsize=(12, 7))

    # Choose base colors
    base_colors = list(plt.get_cmap('tab10').colors)  # 10 good colors
    num_base_colors = len(base_colors)

    # Define hatches
    hatch_patterns = ['', '///', '...', 'xx', '\\\\', '++']

    # Total number of styles
    total_styles = num_base_colors * len(hatch_patterns)

    # Make sure legend entries are unique
    legend_handles = []

    # Stack data
    stacked_data = np.row_stack(data)
    bottoms = np.zeros(len(dates))

    for i, (layer, label) in enumerate(zip(stacked_data, series)):
        color = base_colors[i % num_base_colors]
        hatch = hatch_patterns[(i // num_base_colors) % len(hatch_patterns)]

        poly = ax.fill_between(
            dates,
            bottoms,
            bottoms + layer,
            facecolor=color,
            hatch=hatch,
            edgecolor='black',
            linewidth=0.5,
            label=label,
            alpha=0.85
        )
        bottoms += layer
        legend_handles.append(poly)

    ax.set_xlabel('Date')
    ax.set_ylabel('Cumulative Number of Projects')
    ax.set_title('Stacked Adoption Timeline (with Colors and Hatches)')
    ax.legend(handles=legend_handles, title='Tool', loc='upper left', fontsize='small')
    ax.grid(axis='y', linestyle='--', alpha=0.5)
    plt.tight_layout()
    plt.savefig(output_pdf)
    plt.close()
    print(f"[INFO] Wrote {output_pdf}")


def main():
    args = parse_args()
    input_dir = Path(args.input_dir)
    tools_dir = input_dir / "tools"

    if not tools_dir.is_dir():
        print(f"[ERROR] No tools/ directory found in {input_dir}")
        return

    all_adoptions = load_all_adoptions(tools_dir)
    if not all_adoptions:
        print("[ERROR] No adoption data found to plot.")
        return

    df_cum = build_cumulative_df(all_adoptions, args.start_date)
    if df_cum is None or df_cum.empty:
        print("[ERROR] Could not build cumulative DataFrame.")
        return

    df_top = split_top_and_other(df_cum, top_n=args.top_n)
    if args.top_n <= 8:
        plot_stacked(df_top, Path(args.output))
    else:
        plot_stacked_hatched(df_top, Path(args.output))

if __name__ == '__main__':
    main()
