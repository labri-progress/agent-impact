#!/usr/bin/env python3

import argparse
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path
from datetime import datetime

def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate adoption timeline plots from metric CSVs."
    )
    parser.add_argument('input_dir', help='Directory containing output of previous metrics script')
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
def plot_adoption_timeline(timestamps, title, output_pdf, start_date):
    if len(timestamps) == 0:
        print(f"[WARN] No data to plot for {title}")
        return

    # Parse start date
    start_date_parsed = datetime.strptime(start_date, "%Y-%m-%d")

    # Filter timestamps
    timestamps = [ts for ts in timestamps if ts >= start_date_parsed]

    if len(timestamps) == 0:
        # No adoptions after start date, but plot 0 line
        dates = [start_date_parsed.date()]
        cumulative = [0]
    else:
        # Sort and convert
        timestamps = sorted(timestamps)
        dates = [start_date_parsed.date()] + [ts.date() for ts in timestamps]
        cumulative = [0] + list(range(1, len(dates)))

    plt.figure(figsize=(10, 6))
    plt.step(dates, cumulative, where='post', label='Cumulative Adoption')
    plt.xlabel('Date')
    plt.ylabel('Cumulative Number of Projects')
    plt.title(f'Adoption Timeline: {title}')
    plt.grid(True)
    plt.tight_layout()
    plt.savefig(output_pdf)
    plt.close()
    print(f"[INFO] Wrote {output_pdf}")


def process_tool_adoptions(tools_dir, start_date):
    for csv_file in tools_dir.glob('*_adoption.csv'):
        tool_name = csv_file.stem.replace('_adoption','')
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

        output_pdf = csv_file.with_suffix('.pdf')
        plot_adoption_timeline(timestamps, tool_name, output_pdf, start_date)

def process_global_summary(global_csv, start_date):
    try:
        df = pd.read_csv(global_csv)
    except Exception as e:
        print(f"[ERROR] Could not read {global_csv}: {e}")
        return

    timestamps = [
        parse_timestamp(ts)
        for ts in df['first_file_added_timestamp']
        if pd.notnull(ts) and parse_timestamp(ts) is not None
    ]

    output_pdf = global_csv.with_suffix('.pdf')
    plot_adoption_timeline(timestamps, 'Global Summary', output_pdf, start_date)

def main():
    args = parse_args()
    input_dir = Path(args.input_dir)
    tools_dir = input_dir / "tools"
    global_csv = input_dir / "global_summary.csv"

    if tools_dir.is_dir():
        process_tool_adoptions(tools_dir, args.start_date)
    else:
        print(f"[WARN] No tools/ directory found in {input_dir}")

    if global_csv.exists():
        process_global_summary(global_csv, args.start_date)
    else:
        print(f"[WARN] No global_summary.csv found in {input_dir}")

if __name__ == '__main__':
    main()
