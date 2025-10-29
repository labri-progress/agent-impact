import pandas as pd
import pltpublish as pub
import sys
import os
import numpy as np
import argparse
from reports.common import load_data
from reports.spiky import detect_spiky_activity

# Optional: pip install plotly if needed
import plotly.graph_objects as go


MIN_COMMITS_PER_MONTH = 20


def make_commit_ratio_sankey(
    df: pd.DataFrame,
    date_col: str = "period_start",
    value_col: str = "commit_ratio",
    freq: str = "M",
    binning: str = "fixed",  # "fixed" in quarters of [0,1] or "quantile"
    labels: list[str] | None = None,
    bins: list[float] | None = None
):
    """
    Build a Sankey figure showing transitions of commit_ratio category over time.

    Parameters
    ----------
    df : DataFrame with columns [period_start, commit_ratio]
    date_col : name of datetime column
    value_col : name of ratio column in [0,100]
    freq : pandas offset alias for time bucketing, e.g. "W", "M", "Q", "Y"
    binning : "fixed" => [0, .25, .5, .75, 1], "quantile" => quartiles from data
    labels : optional custom labels for the 4 categories

    Returns
    -------
    plotly.graph_objects.Figure
    """

    if labels is None:
        labels = ["0–25%", "25–50%", "50–75%", "75–100%"]

    # --- 1) clean & bucket time ---
    d = df.copy()
    d[date_col] = pd.to_datetime(d[date_col], utc=True, errors="coerce")
    d[value_col] = (d[value_col] / 100).clip(0, 1)
    d = d.dropna(subset=[date_col, value_col]).copy()

    # snap each row to period "bucket" (e.g., month start)
    if freq == "2M":
        d["month"] = d[date_col].dt.month
        d["year"] = d[date_col].dt.year
        d["period_month"] = ((d["month"] - 1) // 2) * 2 + 1
        d["period"] = pd.to_datetime(d["year"].astype(str) + '-' + d["period_month"].astype(str).str.zfill(2) + '-01')
    else:
        d["period"] = d[date_col].dt.tz_convert(None).dt.to_period(freq).dt.start_time

    # --- 2) make 4 categories ---
    if freq == "2M":
        # For 2-month periods, compute average commit_ratio per project per period
        d = d.groupby(["project", "period"])[value_col].mean().reset_index()

    # ensure commit_ratio within [0,1]
    d[value_col] = d[value_col].clip(0, 100)

    if binning == "quantile":
        # Use quartiles of *observed* data
        qs = d[value_col].quantile([0, 0.25, 0.5, 0.75, 1.0]).values
        # Guard against identical quantiles (e.g., many zeros)
        qs = np.unique(qs)
        # If duplicates collapse bins, fall back to fixed
        if len(qs) < 5:
            bins = [0, 0.25, 0.5, 0.75, 1.0]
        else:
            bins = qs
    else:
        bins = bins or [0, 0.25, 0.5, 0.75, 1.0]

    d["cat"] = pd.cut(d[value_col], bins=bins, include_lowest=True, labels=labels)

    # --- 3) for each adjacent period, count transitions cat_t -> cat_{t+1} ---
    # We'll build nodes as (period, category), and links between consecutive periods
    periods = np.sort(d["period"].unique())
    periods = pd.to_datetime(periods, errors="coerce")

    # Category color map (consistent over time)
    # Feel free to swap these hex codes to your palette:
    cat_palette = {
        labels[0]: "#1f77b4",  # blue
        labels[1]: "#2ca02c",  # green
        labels[2]: "#ff7f0e",  # orange
        labels[3]: "#d62728",  # red
    }

    def rgba(hex_color, alpha=0.35):
        hex_color = hex_color.lstrip("#")
        r = int(hex_color[0:2], 16)
        g = int(hex_color[2:4], 16)
        b = int(hex_color[4:6], 16)
        return f"rgba({r},{g},{b},{alpha})"

    # Build category distributions per period

    dist = (
        d.groupby(["period", "cat"])
        .size()
        .unstack("cat")
        .reindex(index=periods, columns=labels, fill_value=0)
        .astype(float)
    )


    # Force vertical order of categories: top = low commit_ratio, bottom = high
    # y positions: fixed vertical order (top=low bin → bottom=high bin)
    outer_margin = 0.04  # top/bottom breathing room
    y_by_period_cat = {}
    for p in periods:
        counts = dist.loc[p, labels].values.astype(float)
        total = counts.sum()
        if total <= 0:
            # fallback: evenly spaced centers (respect order)
            centers = (np.arange(len(labels)) + 0.5) / len(labels)
        else:
            cum = np.cumsum(np.concatenate([[0.0], counts]))  # size n+1
            centers = (cum[:-1] + counts / 2.0) / total       # size n
            print(centers)
        # map to [outer_margin, 1 - outer_margin]
        y_scaled = outer_margin + (1 - 2 * outer_margin) * centers
        for lab, y in zip(labels, y_scaled):
            y_by_period_cat[(p, lab)] = float(y)

    # x positions: evenly spaced per period
    n_cols = max(1, len(periods))

    def x_for_col(i):
        return 0 if n_cols == 1 else 1.5 * i / (n_cols - 1)


    node_id = {}
    node_labels, node_colors, node_x, node_y = [], [], [], []
    idx = 0
    for i, p in enumerate(periods):
        for lab in labels:
            # Create period string
            month_start = p.strftime('%b')
            if freq == "M":
                period_str = month_start
            elif freq == "2M":
                next_month = p + pd.offsets.MonthBegin(2)
                month_end = (next_month - pd.offsets.Day(1)).strftime('%b')
                period_str = f"{month_start}-{month_end}"
            else:
                period_str = month_start  # fallback
            node_id[(p, lab)] = idx
            node_labels.append(f"{period_str} • {lab}")
            node_colors.append(cat_palette[lab])
            node_x.append(x_for_col(i))
            node_y.append(y_by_period_cat[(p, lab)])
            idx += 1
    # Count transitions
    links_src, links_tgt, links_val, link_colors = [], [], [], []

    # We align rows by entity across periods only if you have an ID per entity.
    # If you *don’t* have an entity id, we treat the data as distributions:
    # transition counts are computed by comparing category counts between periods
    # via a naive “mass flow” assumption (proportional reallocation).
    #
    # If you DO have an entity id (e.g., 'repo' or 'author'), pass it and use a true
    # per-entity shift. For now we’ll do distribution-to-distribution flows.



    # Convert each pair of adjacent distributions into flows
    for i in range(len(periods) - 1):
        p_cur, p_nxt = periods[i], periods[i + 1]
        cur_counts = dist.loc[p_cur].values
        nxt_counts = dist.loc[p_nxt].values

        cur_total = cur_counts.sum()
        nxt_total = nxt_counts.sum()

        if cur_total == 0 and nxt_total == 0:
            continue

        cur_probs = (cur_counts / cur_total) if cur_total > 0 else np.ones_like(cur_counts) / len(cur_counts)
        flow = np.outer(cur_probs, nxt_counts)  # shape (4,4)

        for ci, src_lab in enumerate(labels):
            for cj, tgt_lab in enumerate(labels):
                val = flow[ci, cj]
                if val <= 0:
                    continue
                src = node_id[(p_cur, src_lab)]
                tgt = node_id[(p_nxt, tgt_lab)]
                links_src.append(src)
                links_tgt.append(tgt)
                links_val.append(float(val))
                # link inherits the source category color with some transparency
                link_colors.append(rgba(cat_palette[src_lab], 0.35))

    # --- 4) Build the Sankey figure ---
    fig = go.Figure(
        go.Sankey(
            arrangement="snap",
            orientation="h",
            node=dict(
                label=node_labels,
                pad=20,
                thickness=14,
                color=node_colors,  # <- consistent category color per node
            ),
            link=dict(
                source=links_src,
                target=links_tgt,
                value=links_val,
                color=link_colors,  # <- same color family as the source bin
            ),
        )
    )

    fig.update_layout(
        title="Commit ratio flow over time (4 categories)", font=dict(size=12)
    )
    return fig


def filter_at_least(df: pd.DataFrame) -> pd.DataFrame:
    min_monthly_counts = (
        df.groupby(["project"]).min()
    )

    # Projects whose minimum monthly count is >= 5
    eligible_projects = (
        min_monthly_counts["commits"]
        .pipe(lambda s: s[s >= MIN_COMMITS_PER_MONTH])
        .index
    )
    # Keep only those projects (either project-month table or original rows)
    return df[df["project"].isin(eligible_projects)]

# -----------------------
# Example usage:
# -----------------------
# df = pd.DataFrame({
#     "period_start": pd.date_range("2024-01-01", periods=500, freq="D"),
#     "commit_ratio": np.random.beta(2, 5, 500),  # dummy data in [0,1]
# })
# fig = make_commit_ratio_sankey(df, freq="M", binning="fixed")
# fig.show()


if __name__ == "__main__":
    pub.setup()
    parser = argparse.ArgumentParser(description="Generate Sankey diagram for commit ratios.")
    parser.add_argument('root_folder', help='Path to the main folder containing data')
    parser.add_argument('--no-spiky', action='store_true', help='Exclude spiky projects from analysis')
    parser.add_argument('--two-months', action='store_true', help='Use 2-month periods instead of monthly')
    args = parser.parse_args()

    root_folder = args.root_folder
    csv_dst = os.path.join(root_folder, "merged_ratio.csv")
    if os.path.exists(csv_dst):
        print("Existing data, loading from there!")
        df = pd.read_csv(csv_dst)
        df["period_start"] = pd.to_datetime(df["period_start"])

    else:
        print("No data, creating from scratch!")
        df = load_data(root_folder)
        df.to_csv(csv_dst, index=False)

    if args.no_spiky:
        # Detect and exclude spiky projects
        grouped = df.groupby(['project', 'class'])
        spiky_projects = []
        for (project, class_name), group_df in grouped:
            result = detect_spiky_activity(group_df)
            if result['is_spiky']:
                spiky_projects.append(project)
        df = df[~df['project'].isin(spiky_projects)]
        print(f"Excluded {len(spiky_projects)} spiky projects: {spiky_projects}")

    df = filter_at_least(df)
    freq = "2M" if args.two_months else "M"
    make_commit_ratio_sankey(
        df,
        freq=freq,
        bins=[0, 0.00001, 0.05, 0.2, 1.0],
        labels=["Non-Adopter", "Experimental", "User", "Vibe-Coder"],
    ).show()
