import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pltpublish as pub
import sys
import os
from reports.common import load_data

MIN_COMMITS_PER_MONTH = 5


def plot_velocity(df: pd.DataFrame):
    DATE_COL = "period_start"
    # Pivot to wide for easy plotting (each project becomes a series)
    parent_daily = (
        df.groupby([DATE_COL, "class"], as_index=False)["velocity"]
        .mean()
        .sort_values([DATE_COL, "class"])
    )

    parent_wide = parent_daily.pivot(
        index=DATE_COL, columns="class", values="velocity"
    ).fillna(0)
    plt.figure(figsize=(14, 7))

    # Choose a pleasant colormap (you can try 'tab10', 'viridis', 'coolwarm', 'Set2', etc.)
    colors = plt.cm.tab10.colors[: len(parent_wide.columns)]

    # Plot stacked area
    for i, col in enumerate(parent_wide.columns):
        plt.plot(
            parent_wide.index,
            parent_wide[col],
            label=str(col),
            color=colors[i % len(colors)],
            linewidth=2,
        )

    # Titles & labels
    plt.title(
        "📈 Mean Velocity Evolution Over Time by class",
        fontsize=16,
        pad=20,
        weight="bold",
    )
    plt.xlabel("Date", fontsize=12)
    plt.ylabel("Mean Velocity", fontsize=12)

    # Format x-axis as months/years for readability
    plt.gca().xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    plt.gca().xaxis.set_major_locator(mdates.MonthLocator(interval=1))
    plt.xticks(rotation=45, ha="right")

    # Light gridlines
    plt.grid(axis="y", linestyle="--", alpha=0.4)

    # Legend outside the chart for clarity
    plt.legend(
        title="Class",
        loc="upper left",
        bbox_to_anchor=(1.02, 1),
        frameon=False,
        fontsize=10,
        title_fontsize=11,
    )

    # Add a soft background
    plt.gca().set_facecolor("#f9f9f9")
    plt.tight_layout()
    plt.show()



def plot_commit_ratio(df: pd.DataFrame):
    df = df[df["class"] == "tool_commit_adopters"]

    DATE_COL = "period_start"
    # Pivot to wide for easy plotting (each project becomes a series)
    parent_daily = (
        df.groupby([DATE_COL], as_index=False)["commit_ratio"]
        .mean()
        .sort_values([DATE_COL])
    )
    plt.figure(figsize=(14, 7))

    plt.plot(
        parent_daily[DATE_COL],
        parent_daily["commit_ratio"],
        linewidth=2,
    )
    # Titles & labels
    plt.title(
        "Commit Ratio Over Time",
        fontsize=16,
        pad=20,
        weight="bold",
    )
    plt.xlabel("Date", fontsize=12)
    plt.ylabel("Commit Ratio", fontsize=12)

    # Format x-axis as months/years for readability
    plt.gca().xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    plt.gca().xaxis.set_major_locator(mdates.MonthLocator(interval=1))
    plt.xticks(rotation=45, ha="right")

    # Light gridlines
    plt.grid(axis="y", linestyle="--", alpha=0.4)

    # Add a soft background
    plt.gca().set_facecolor("#f9f9f9")
    plt.tight_layout()
    plt.show()

def filter_at_least(df: pd.DataFrame) -> pd.DataFrame:
    min_monthly_counts = df.groupby(["project"]).min()

    # Projects whose minimum monthly count is >= 5
    eligible_projects = (
        min_monthly_counts["commits"]
        .pipe(lambda s: s[s >= MIN_COMMITS_PER_MONTH])
        .index
    )
    # Keep only those projects (either project-month table or original rows)
    return df[df["project"].isin(eligible_projects)]

if __name__ == "__main__":
    pub.setup()
    # Path to your main folder
    root_folder = sys.argv[1]
    csv_dst = os.path.join(root_folder, "merged_ratio.csv")
    if os.path.exists(csv_dst):
        print("Existing data, loading from there!")
        df = pd.read_csv(csv_dst)
        df["period_start"] = pd.to_datetime(df["period_start"])

    else:
        print("No data, creating from scratch!")
        df = load_data(root_folder)
        df.to_csv(csv_dst, index=False)
    df = filter_at_least(df)
    plot_velocity(df)
    plot_commit_ratio(df)
