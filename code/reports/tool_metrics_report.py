import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
import scipy.stats as stats
import sys
import os
import argparse
from pathlib import Path
import pltpublish as pub
from reports.common import load_data, generate_visualization_report


def load_and_aggregate_tool_metrics(base_dir: str) -> pd.DataFrame:
    """
    Load tool_metrics.csv files from subdirectories and aggregate metrics per project.

    Args:
        base_dir: Root directory to search for tool_metrics.csv files

    Returns:
        DataFrame with columns: project, total_files, total_lines, total_changes
    """
    # Load data using common.load_data, but override filename
    df = load_data(base_dir, filename="tool_metrics.csv", in_subfolder=True)

    if df.empty:
        print("No tool_metrics.csv files found.")
        return pd.DataFrame()

    # Aggregate per project (project column is added by load_data based on subfolder_name)
    if "project" not in df.columns:
        print("Error: 'project' column not found in loaded data.")
        return pd.DataFrame()

    # Group by project and compute metrics
    aggregated = df.groupby("project").agg(
        total_files=("file_path", "count"),  # Count of rows (files)
        total_lines=("lines", "sum"),
        total_changes=("modifications", "sum")
    ).reset_index()

    return aggregated


def plot_histograms(df: pd.DataFrame) -> plt.Figure:
    """Create histograms with KDE for total_files, total_lines, total_changes."""
    fig, axes = plt.subplots(3, 1, figsize=(10, 12))

    metrics = ["total_files", "total_lines", "total_changes"]
    titles = ["Distribution of Total Files per Project", "Distribution of Total Lines per Project", "Distribution of Total Changes per Project"]

    for i, (metric, title) in enumerate(zip(metrics, titles)):
        ax = axes[i]
        data = df[metric].dropna()
        if not data.empty:
            # Use log scale for all skewed metrics
            log_scale = True
            sns.histplot(data, bins=50, kde=True, ax=ax, log_scale=log_scale, alpha=0.7)
            # Add median and mean lines
            median_val = data.median()
            mean_val = data.mean()
            ax.axvline(median_val, color='red', linestyle='--', label=f'Median: {median_val:.0f}')
            ax.axvline(mean_val, color='blue', linestyle='--', label=f'Mean: {mean_val:.0f}')
            ax.legend()
        ax.set_title(f"{title} (Skew: {stats.skew(data):.2f})", fontsize=14, weight="bold")
        ax.set_xlabel(metric.replace("_", " ").title())
        ax.set_ylabel("Density")
        ax.grid(axis="y", linestyle="--", alpha=0.4)

    plt.tight_layout()
    return fig


def plot_scatter(df: pd.DataFrame) -> plt.Figure:
    """Scatter plot of total_lines vs total_changes with log scales."""
    fig, ax = plt.subplots(figsize=(10, 8))

    x = df["total_lines"]
    y = df["total_changes"]

    # Use regplot on log-transformed data, filtering both
    valid = (x > 0) & (y > 0)
    x_log = np.log10(x[valid])
    y_log = np.log10(y[valid])
    sns.regplot(x=x_log, y=y_log, ax=ax, scatter_kws={'alpha':0.5}, line_kws={'color':'red'})
    ax.set_xlabel("Total Lines (log)")
    ax.set_ylabel("Total Changes (log)")
    ax.set_title("Total Lines vs Total Changes per Project (Log-Log)", fontsize=14, weight="bold")
    ax.grid(linestyle="--", alpha=0.4)

    plt.tight_layout()
    return fig


def plot_violin(df: pd.DataFrame) -> plt.Figure:
    """Violin plot comparing distributions of the three metrics."""
    fig, ax = plt.subplots(figsize=(10, 6))

    # Melt for seaborn
    melted = df[['total_files', 'total_lines', 'total_changes']].melt(var_name='Metric', value_name='Value')
    sns.violinplot(data=melted, x='Metric', y='Value', ax=ax, inner='quartile')
    ax.set_title("Comparison of Metric Distributions", fontsize=14, weight="bold")
    ax.set_ylabel("Values (log for Lines/Changes)")
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    plt.tight_layout()
    return fig


def plot_cdf(df: pd.DataFrame) -> plt.Figure:
    """Cumulative distribution function for the three metrics."""
    fig, ax = plt.subplots(figsize=(10, 6))

    for col in ['total_files', 'total_lines', 'total_changes']:
        data = df[col].dropna()
        if not data.empty:
            sns.ecdfplot(data=data, ax=ax, label=col.replace('_', ' ').title())

    ax.set_title("Cumulative Distribution of Metrics", fontsize=14, weight="bold")
    ax.set_xlabel("Value")
    ax.set_ylabel("Cumulative Probability")
    ax.legend()
    ax.grid(linestyle="--", alpha=0.4)

    plt.tight_layout()
    return fig


def plot_pairplot(df: pd.DataFrame) -> plt.Figure:
    """Pairwise scatter plots with KDE diagonals."""
    # Select relevant columns
    pair_df = df[['total_files', 'total_lines', 'total_changes']].dropna()
    g = sns.pairplot(pair_df, diag_kind='kde', plot_kws={'alpha':0.5})
    g.fig.suptitle("Pairwise Relationships Between Metrics", y=1.02, fontsize=14, weight="bold")
    return g.fig


def plot_top_n(df: pd.DataFrame, n: int = 20) -> plt.Figure:
    """Bar chart of top-N projects by total_files."""
    fig, ax = plt.subplots(figsize=(12, 8))

    top_df = df.nlargest(n, "total_files")
    ax.barh(top_df["project"], top_df["total_files"])
    ax.set_xlabel("Total Files")
    ax.set_title(f"Top {n} Projects by Total Files", fontsize=14, weight="bold")
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    plt.tight_layout()
    return fig


def generate_report(base_dir: str, output_pdf: str, output_csv: str):
    """Main function to generate the report."""
    print("Loading and aggregating data...")
    df = load_and_aggregate_tool_metrics(base_dir)

    if df.empty:
        print("No data to process.")
        return

    print(f"Aggregated data for {len(df)} projects.")
    print(df.head())

    # Save CSV
    df.to_csv(output_csv, index=False)
    print(f"Aggregated data saved to {output_csv}")

    # Create figures
    figures = []
    figures.append(plot_histograms(df))
    figures.append(plot_scatter(df))
    figures.append(plot_pairplot(df))
    figures.append(plot_top_n(df))

    # Generate PDF
    generate_visualization_report(figures, Path(output_pdf))


if __name__ == "__main__":
    pub.setup()

    parser = argparse.ArgumentParser(description="Generate tool metrics visualization report")
    parser.add_argument("--base_dir", default="../temp/october-26", help="Base directory to search for tool_metrics.csv files")
    parser.add_argument("--output_pdf", default="tool_metrics_report.pdf", help="Output PDF file path")
    parser.add_argument("--output_csv", default="tool_metrics_aggregated.csv", help="Output CSV file path")

    args = parser.parse_args()

    generate_report(args.base_dir, args.output_pdf, args.output_csv)
