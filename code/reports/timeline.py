import pandas as pd
import seaborn as sns
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from typing import Literal
from pathlib import Path
from reports.common import default_args, generate_visualization_report, load_data_basic, load_from_report

try:
    import upsetplot
except ImportError:
    print("Warning: 'upsetplot' library not found. To generate the co-adoption plot, please install it with 'pip install upsetplot'")
    upsetplot = None


def load_top_organizations() -> set:
    """Loads the top organizations from 'config/patterns/top-orgs.csv'."""

    top_orgs_path = '../config/patterns/top-orgs.csv'
    file_path = Path(top_orgs_path).resolve()

    try:
        with open(file_path, 'r') as f:
            return set(line.strip() for line in f if line.strip())
    except FileNotFoundError:
        print(f"Warning: Top organizations file '{file_path}' not found. Proceeding without it.")
        return set()

def plot_overall_adoption(df: pd.DataFrame, min_date: pd.Timestamp) -> Figure:
    """Plots the cumulative adoption of any tool across all projects."""
    earliest_adoptions = df.loc[df.groupby('project_id')['adoption'].idxmin()]
    earliest_adoptions = earliest_adoptions.sort_values('adoption').reset_index()
    earliest_adoptions['cumulative_projects'] = range(1, len(earliest_adoptions) + 1)

    if not earliest_adoptions.empty:
        last_adoption_date = df['adoption'].max()
        zero_point = pd.DataFrame([{'adoption': min_date, 'cumulative_projects': 0}])
        end_point = pd.DataFrame([{'adoption': last_adoption_date, 'cumulative_projects': earliest_adoptions['cumulative_projects'].iloc[-1]}])
        plot_data = pd.concat([zero_point, earliest_adoptions, end_point], ignore_index=True)
    else:
        plot_data = pd.DataFrame([{'adoption': min_date, 'cumulative_projects': 0}])

    fig, ax = plt.subplots(figsize=(12, 7))
    ax.plot(plot_data['adoption'], plot_data['cumulative_projects'], drawstyle='steps-post')
    ax.fill_between(plot_data['adoption'], plot_data['cumulative_projects'], step='post', alpha=0.3)
    ax.set_title('Overall Tool Adoption Curve', fontsize=16, fontweight='bold')
    ax.set_xlabel('Date', fontsize=12)
    ax.set_ylabel('Cumulative Number of Adopting Projects', fontsize=12)
    if not df.empty:
        ax.set_xlim(min_date, df['adoption'].max())
    plt.tight_layout()
    return fig



def build_cumulative(df_subset: pd.DataFrame, group_col: str, min_date: pd.Timestamp):
    """Build cumulative adoption data for each category."""
    if df_subset.empty:
        return {}, min_date

    last_date = df_subset["adoption"].max()
    cumulative_data = {}

    for item in df_subset[group_col].unique():
        item_df = df_subset[df_subset[group_col] == item].sort_values("adoption").reset_index(drop=True)
        item_df["cumulative_count"] = range(1, len(item_df) + 1)
        final_count = len(item_df)
        anchored = pd.DataFrame({
            "adoption": [min_date] + item_df["adoption"].tolist() + [last_date],
            "cumulative_count": [0] + item_df["cumulative_count"].tolist() + [final_count],
        })
        cumulative_data[item] = anchored

    return cumulative_data, last_date

import matplotlib.dates as mdates

def plot_adoption_panel(
    ax,
    cumulative_data: dict,
    plot_type: str,
    label: str,
    min_date: pd.Timestamp,
    last_date: pd.Timestamp,
    title_suffix: str,
    color_map: dict,
):
    """Plot a single adoption panel (stacked or ridgeline)."""
    if not cumulative_data:
        ax.text(0.5, 0.5, f"No data for {title_suffix}", ha="center", va="center")
        return

    sorted_items = sorted(
        cumulative_data.keys(),
        key=lambda x: cumulative_data[x]["cumulative_count"].iloc[-1],
        reverse=True,
    )

    if plot_type == "stacked":
        all_dates = pd.date_range(start=min_date, end=last_date, freq="D")
        pivot_df = pd.DataFrame(index=all_dates)

        for item in sorted_items:
            item_data = (
                cumulative_data[item]
                .groupby("adoption", as_index=True)["cumulative_count"]
                .max()
            )
            pivot_df[item] = item_data.reindex(all_dates, method="ffill").fillna(0)

        if pivot_df.empty:
            ax.text(0.5, 0.5, f"No data ({title_suffix})", ha="center", va="center")
            return

        colors = [color_map.get(col, "#888888") for col in pivot_df.columns]
        pivot_df.plot.area(stacked=True, ax=ax, linewidth=0, color=colors)
        ax.set_xlim(min_date, last_date)
        ax.set_title(f"{label} Adoption — {title_suffix}", fontsize=14, fontweight="bold")
        ax.set_xlabel("Date")
        ax.set_ylabel("Cumulative Adoptions")
        ax.legend(title=label, loc="upper left")

        # Format month-year ticks
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))

    elif plot_type == "ridgeline":
        overlap = 0.7
        y_ticks, y_labels = [], []
        max_adoptions = max(data["cumulative_count"].iloc[-1] for data in cumulative_data.values())

        for i, item in enumerate(reversed(sorted_items)):
            plot_data = cumulative_data[item]
            y = plot_data["cumulative_count"] / max_adoptions
            vertical_offset = i * overlap
            color = color_map.get(item, "#888888")

            # Clean category label
            pretty_item = item.replace("_", " ").title()

            ax.plot(plot_data["adoption"], y + vertical_offset, color=color, lw=1.5)
            ax.fill_between(plot_data["adoption"], vertical_offset, y + vertical_offset, alpha=0.5, color=color)

            # Label at end of line (final cumulative count)
            final_count = plot_data["cumulative_count"].iloc[-1]
            ax.text(
                plot_data["adoption"].iloc[-1] + pd.Timedelta(days=5),
                y.iloc[-1] + vertical_offset,
                f"{final_count:,}",
                fontsize=9,
                fontweight="semibold",
                alpha=0.7,
                color=color,
                va="center",
            )

            y_ticks.append(vertical_offset + 0.05)
            y_labels.append(pretty_item)

        ax.set_yticks(y_ticks)
        ax.set_yticklabels(y_labels)
        ax.tick_params(axis="y", length=0)
        for spine in ["left", "right", "top"]:
            ax.spines[spine].set_visible(False)

        ax.set_xlim(min_date, last_date + pd.Timedelta(days=15))
        ax.set_title(f"{label} Adoption — {title_suffix}", fontsize=14, fontweight="bold")
        ax.set_xlabel("Date")

        # Format x-axis months as in stacked plot
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))

    else:
        raise ValueError("plot_type must be 'stacked' or 'ridgeline'.")

def plot_adoption_split(
    df: pd.DataFrame,
    group_col: str,
    label: str,
    min_date: pd.Timestamp,
    top_x: int = 5,
    top_y: int = 15,
    plot_type: str = "stacked",
    show_others: bool = True,
) -> Figure:
    """
    Create two adoption plots side by side:
      - Left: Top X categories (+ optionally 'Others')
      - Right: Ranks X+1–Y (+ optionally 'Others')
    Supports both stacked area and ridgeline plots.
    """
    df = df.copy()
    df["adoption"] = (
        pd.to_datetime(df["adoption"], utc=True, errors="coerce")
        .dt.tz_localize(None)
        .dt.floor("D")
    )
    min_date = pd.to_datetime(min_date, utc=True).tz_localize(None)

    # Rank all categories
    counts = df[group_col].value_counts()
    sorted_items = counts.index.tolist()

    top_x_items = sorted_items[:top_x]
    next_items = sorted_items[top_x:top_y]
    others_left = sorted_items[top_x:]
    others_right = sorted_items[top_y:]

    # ===== Build Subsets =====
    df_topx = df[df[group_col].isin(top_x_items)]
    df_next = df[df[group_col].isin(next_items)]

    if show_others:
        df_others_left = df[df[group_col].isin(others_left)].assign(**{group_col: "Other"})
        df_others_right = df[df[group_col].isin(others_right)].assign(**{group_col: "Other"})
        df_topx_with_other = pd.concat([df_topx, df_others_left])
        df_next_with_other = pd.concat([df_next, df_others_right])
    else:
        df_topx_with_other = df_topx
        df_next_with_other = df_next

    # ===== Build cumulative data =====
    data_left, last_date_left = build_cumulative(df_topx_with_other, group_col, min_date)
    data_right, last_date_right = build_cumulative(df_next_with_other, group_col, min_date)
    last_date = max(last_date_left, last_date_right)

    # ===== Color map =====
    unique_items = list(set(data_left.keys()) | set(data_right.keys()))
    colors = sns.color_palette("viridis", n_colors=len(unique_items))
    color_map = {item: color for item, color in zip(unique_items, colors)}
    if "Other" in unique_items:
        color_map["Other"] = "#888888"

    # ===== Create figure =====
    fig, axes = plt.subplots(1, 2, figsize=(12, 8), sharey=False)
    plot_adoption_panel(
        axes[0],
        data_left,
        plot_type,
        label,
        min_date,
        last_date,
        f"Top {top_x}" + (" + Others" if show_others else ""),
        color_map,
    )
    plot_adoption_panel(
        axes[1],
        data_right,
        plot_type,
        label,
        min_date,
        last_date,
        f"Ranks {top_x+1}–{top_y}" + (" + Others" if show_others else ""),
        color_map,
    )

    plt.tight_layout()
    return fig





def plot_adoption(
    df: pd.DataFrame,
    group_col: str,
    label: str,
    min_date: pd.Timestamp,
    top_n: int = 10,
    plot_type: str = "stacked",
) -> Figure:
    """
    Plots adoption trends by a grouping column (tool, org, etc.)
    """

    df = df.copy()

    # ===== COMMON PREPROCESSING =====
    # Normalize adoption dates (remove timezone, floor to day)
    df["adoption"] = (
        pd.to_datetime(df["adoption"], utc=True, errors="coerce")
        .dt.tz_localize(None)
        .dt.floor("D")
    )
    min_date = pd.to_datetime(min_date, utc=True).tz_localize(None)

    # Determine top N categories
    counts = df[group_col].value_counts()
    top_items = counts.nlargest(top_n).index
    df_filtered = df[df[group_col].isin(top_items)].sort_values("adoption")

    # Calculate last_date after filtering
    last_date = df_filtered["adoption"].max() if not df_filtered.empty else min_date

    # Guard against empty or single-category data
    if df_filtered.empty or df_filtered[group_col].nunique() == 0:
        print(f"[WARN] No data available for group_col='{group_col}' after filtering.")
        fig, ax = plt.subplots()
        ax.text(0.5, 0.5, f"No data for {label}", ha="center", va="center")
        return fig

    # ===== BUILD CUMULATIVE ADOPTION DATA FOR EACH CATEGORY =====
    # This creates a dict: {category_name: DataFrame with ['adoption', 'cumulative_count']}
    cumulative_data = {}

    for item in df_filtered[group_col].unique():
        item_df = df_filtered[df_filtered[group_col] == item].copy()
        item_df = item_df.sort_values("adoption").reset_index(drop=True)
        item_df["cumulative_count"] = range(1, len(item_df) + 1)

        # Add anchor points at min_date (0) and last_date (final count)
        final_count = len(item_df)
        anchored = pd.DataFrame({
            "adoption": [min_date] + item_df["adoption"].tolist() + [last_date],
            "cumulative_count": [0] + item_df["cumulative_count"].tolist() + [final_count]
        })

        cumulative_data[item] = anchored

    # Sort categories by final count (descending)
    sorted_items = sorted(cumulative_data.keys(),
                         key=lambda x: cumulative_data[x]["cumulative_count"].iloc[-1],
                         reverse=True)

    # ===== PLOT-SPECIFIC VISUALIZATION =====
    if plot_type == "stacked":
        # Convert to a pivot table for stacked area plot
        # Create a union of all dates for proper alignment
        all_dates = pd.date_range(start=min_date, end=last_date, freq='D')
        pivot_df = pd.DataFrame(index=all_dates)

        for item in sorted_items:
            # Ensure no duplicate adoption dates before reindexing
            item_data = (
                cumulative_data[item]
                .groupby("adoption", as_index=True)["cumulative_count"]
                .max()
            )

            pivot_df[item] = item_data.reindex(all_dates, method='ffill').fillna(0)


        fig, ax = plt.subplots(figsize=(12, 8))

        if pivot_df.empty or (pivot_df > 0).sum().sum() == 0:
            ax.text(0.5, 0.5, "No data to plot (stacked)", ha="center", va="center")
        else:
            pivot_df.plot.area(stacked=True, ax=ax, linewidth=0)
            ax.set_xlim(min_date, last_date)

        ax.set_title(f"Stacked Adoption Curve for Top {top_n} {label}s", fontsize=16, fontweight="bold")
        ax.set_xlabel("Date", fontsize=12)
        ax.set_ylabel("Cumulative Adoptions", fontsize=12)
        ax.legend(title=label)

    elif plot_type == "ridgeline":
        colors = sns.color_palette("viridis", n_colors=len(sorted_items))
        fig, ax = plt.subplots(figsize=(12, 10))

        overlap = 0.7
        y_ticks, y_labels = [], []
        max_adoptions = max(data["cumulative_count"].iloc[-1] for data in cumulative_data.values())

        for i, item in enumerate(reversed(sorted_items)):
            plot_data = cumulative_data[item]

            # Normalize heights for ridgeline
            y = plot_data["cumulative_count"] / max_adoptions
            vertical_offset = i * overlap
            color = colors[i % len(colors)]

            ax.plot(plot_data["adoption"], y + vertical_offset, color=color, lw=1.5)
            ax.fill_between(plot_data["adoption"], vertical_offset, y + vertical_offset,
                          alpha=0.5, color=color)

            y_ticks.append(vertical_offset + 0.05)
            y_labels.append(item)

        ax.set_yticks(y_ticks)
        ax.set_yticklabels(y_labels)
        ax.tick_params(axis="y", length=0)
        for spine in ["left", "right", "top"]:
            ax.spines[spine].set_visible(False)

        ax.set_title(f"Ridgeline Plot of {label} Adoption", fontsize=18, fontweight="bold")
        ax.set_xlabel("Date", fontsize=12)
        ax.set_xlim(min_date, last_date)

    else:
        raise ValueError("plot_type must be 'stacked' or 'ridgeline'.")

    plt.tight_layout()
    return fig

def plot_stacked_adoption_by_tool(df: pd.DataFrame, min_date: pd.Timestamp, top_n: int = 10, plot_type: str = "stacked",) -> Figure:
    """Plots a stacked area chart of adoption for the top N tools."""
    return plot_adoption_split(df, group_col='tool', label='Tool', min_date=min_date, top_x=6, top_y=20, plot_type=plot_type)

def plot_stacked_adoption_by_organization(df: pd.DataFrame, min_date: pd.Timestamp, top_n: int = 10, plot_type: str = "stacked",) -> Figure:
    """Plots a stacked area chart of adoption for the top N organizations."""
    return plot_adoption_split(df, group_col='org', label='Organization', min_date=min_date, top_x=10, top_y=25, plot_type=plot_type, show_others=False)

def plot_coadoption_upset(
    df: pd.DataFrame,
    min_subset_size: int = 10,
    min_freq: int = 10,
    orientation: Literal["horizontal", "vertical"] = "vertical",
    rotate_matrix_labels: int = -30,
    rotate_totals_labels: int = 45,
) -> plt.Figure:
    """Plots an upset plot of tool co-adoption, with options for vertical layout and rotated labels."""

    if upsetplot is None:
        fig, ax = plt.subplots()
        ax.text(
            0.5, 0.5,
            "upsetplot library not installed.\nRun 'pip install upsetplot'",
            ha="center", va="center", fontsize=12, color="red"
        )
        return fig

    # ---- Filter to keep only tools above frequency threshold ----
    df = df[df["tool"].map(df["tool"].value_counts()) > min_freq]

    # Map each tool to the list of project IDs
    tool_to_projects = {
        tool: df.loc[df["tool"] == tool, "project_id"].unique().tolist()
        for tool in df["tool"].unique()
    }

    # Build upset data
    upset_data = upsetplot.from_contents(tool_to_projects)

    # Create figure
    figsize = (15, 8) if orientation == "horizontal" else (8, 15)
    fig = plt.figure(figsize=figsize)

    # Generate the UpSet plot
    plot = upsetplot.plot(
        upset_data,
        show_counts=True,
        min_subset_size=min_subset_size,
        orientation=orientation,
        fig=fig,
    )

    plt.suptitle(
        f"Tool Co-Adoption Matrix (min. {min_subset_size} projects)",
        fontsize=16,
    )

    plt.tight_layout()
    return fig


def load_file_new(args):
    report = load_from_report(args, ['commit_use', 'tool_use', 'ignored_tools', 'since_adoption_commits', 'adoption_ratio'])
    dataframes = load_data_basic(args.input, "adoption_dates.csv")
    df = pd.concat(dataframes, ignore_index=True)
    df['adoption'] = pd.to_datetime(df['adoption'], format="mixed") # utc=True)
    now = pd.Timestamp.utcnow()
    df = df[(df['adoption'] >= args.min_date) & (df['adoption'] < now)].copy()


    # Find rows where 'adoption' is in the future
    #future_mask = combined_df['adoption'] > pd.Timestamp.utcnow()
    #combined_df = combined_df.loc[~future_mask].copy()
    df = pd.merge(df, report, on='project', how='inner')
    top_orgs = load_top_organizations()
    top_orgs = {x.lower() for x in top_orgs}

    orgs_to_groups = pd.read_csv("../data/org_repo_counts.csv")
    orgs_to_groups = orgs_to_groups.applymap(lambda x: x.lower() if isinstance(x, str) else x)

    orgs_with_groups = orgs_to_groups[orgs_to_groups['group'].notna()]
    group_dict = dict(zip(orgs_with_groups['organization'], orgs_with_groups['group']))

    def get_org(github_url): return github_url.split("/")[3].lower()
    def org_or_group(github_url):
        org = get_org(github_url)
        if org in group_dict: return group_dict[org]
        return org

    df['org'] = df['github_url'].apply(lambda url: org_or_group(url))
    df['top_org'] = df['github_url'].apply(lambda url: get_org(url) in top_orgs)
    df['project_id'] = df['project']
    df['adoption'] = pd.to_datetime(df['adoption'], format="mixed") # utc=True)
    df.to_csv(args.time_file)
    return df

def main():
    """Main function to find data, generate plots, and create a report."""
    parser = default_args("Make timeline figures and stuff")
    parser.add_argument("--output", type=str, default="adoption_report.pdf", help="Output PDF file name.")
    parser.add_argument("--min-date", type=str, default="2025-01-01", help="Start date for analysis (YYYY-MM-DD).")
    parser.add_argument("--min-upset-size", type=int, default=30, help="Minimum intersection size for upset plot.")
    parser.add_argument("--read-file", action='store_true', default=False)
    parser.add_argument("--time-file", type=str, default="timeline_info.csv")

    args = parser.parse_args()
    min_date = pd.to_datetime(args.min_date).tz_localize('UTC')
    input_path = Path(args.input)
    output_path = input_path / args.output

    if args.read_file:
        df = pd.read_csv(args.time_file)
        df['adoption'] = pd.to_datetime(df['adoption'], format="mixed") # utc=True)
    else:
        df = load_file_new(args)

    figures = [
        plot_overall_adoption(df, min_date),
        plot_stacked_adoption_by_tool(df, min_date, plot_type='ridgeline'),
        plot_stacked_adoption_by_organization(df, min_date, plot_type='ridgeline'),
        plot_coadoption_upset(df, min_subset_size=30, min_freq=100, orientation="horizontal"),

    ]
    generate_visualization_report(figures, output_path)

if __name__ == "__main__":
    main()
