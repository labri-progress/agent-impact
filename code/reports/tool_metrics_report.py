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
from reports.common import get_deciles, load_data, generate_visualization_report


def load_and_aggregate_tool_metrics(base_dir: str) -> pd.DataFrame:
    """
    Load tool_metrics.csv files from subdirectories and aggregate metrics per project.
    Args: base_dir: Root directory to search for tool_metrics.csv files
    Returns: DataFrame with columns: project, total_files, total_lines, total_changes
    """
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
    sns.set_style("whitegrid")
    fig, axes = plt.subplots(3, 1, figsize=(14, 12))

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
        ax.set_title(f"{title} (Skew: {stats.skew(data):.2f})", fontsize=16, fontweight='bold')
        ax.set_xlabel(metric.replace("_", " ").title(), fontsize=14)
        ax.set_ylabel("Density", fontsize=14)
        plt.xticks(fontsize=12)
        plt.yticks(fontsize=12)

    plt.tight_layout()
    return fig


def plot_scatter(df: pd.DataFrame) -> plt.Figure:
    """Scatter plot of total_lines vs total_changes with log scales."""
    sns.set_style("whitegrid")
    fig, ax = plt.subplots(figsize=(14, 8))

    x = df["total_lines"]
    y = df["total_changes"]

    # Use regplot on log-transformed data, filtering both
    valid = (x > 0) & (y > 0)
    x_log = np.log10(x[valid])
    y_log = np.log10(y[valid])
    sns.regplot(x=x_log, y=y_log, ax=ax, scatter_kws={'alpha':0.5}, line_kws={'color':'red'})
    ax.set_xlabel("Total Lines (log)", fontsize=14)
    ax.set_ylabel("Total Changes (log)", fontsize=14)
    ax.set_title("Total Lines vs Total Changes per Project (Log-Log)", fontsize=16, fontweight='bold')
    plt.xticks(fontsize=12)
    plt.yticks(fontsize=12)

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
    sns.set_style("whitegrid")
    # Select relevant columns and filter for positive values
    pair_df = df[['total_files', 'total_lines', 'total_changes']].dropna()
    pair_df = pair_df[(pair_df > 0).all(axis=1)]  # Ensure all values > 0 for log
    # Log transform
    pair_df_log = pair_df.apply(np.log10)
    g = sns.pairplot(pair_df_log, diag_kind='kde', plot_kws={'alpha':0.5})
    g.fig.suptitle("Pairwise Relationships Between Metrics (Log Scales)", y=1.02, fontsize=16, fontweight='bold')
    # Set axis labels to indicate log
    for ax in g.axes.flat:
        if ax:
            ax.set_xlabel(ax.get_xlabel() + " (log)")
            ax.set_ylabel(ax.get_ylabel() + " (log)")
    return g.fig


def plot_binned_histograms(df: pd.DataFrame) -> plt.Figure:
    """Binned histograms for total_files, total_lines, total_changes."""
    sns.set_style("whitegrid")
    fig, axes = plt.subplots(3, 1, figsize=(14, 12))

    # Define bins
    bins_files = [1, 2, 3, 4, 5, 10, 20, float('inf')]
    labels_files = ['1', '2', '3', '4', '5-9', '10-20', '20+']

    bins_lines = [0, 10, 20, 50, 100, 500, 1000, 10000, float('inf')]
    labels_lines = ['0-10', '11-20', '21-50', '51-100', '101-500', '501-1000', '1001-10000', '10000+']

    bins_changes = [1, 2, 3, 4, 5, 10, 20, float('inf')]
    labels_changes = ['1', '2', '3', '4', '5-9', '10-20', '20+']

    metrics = ["total_files", "total_lines", "total_changes"]
    bins_list = [bins_files, bins_lines, bins_changes]
    labels_list = [labels_files, labels_lines, labels_changes]
    titles = ["Binned Distribution of Total Files per Project", "Binned Distribution of Total Lines per Project", "Binned Distribution of Total Changes per Project"]

    for i, (metric, bins, labels, title) in enumerate(zip(metrics, bins_list, labels_list, titles)):
        ax = axes[i]
        data = df[metric].dropna()
        binned = pd.cut(data, bins=bins, labels=labels, right=False)
        counts = binned.value_counts().reindex(labels, fill_value=0)
        sns.barplot(x=counts.index, y=counts.values, ax=ax, palette="viridis")
        ax.set_title(title, fontsize=16, fontweight='bold')
        ax.set_xlabel(metric.replace("_", " ").title(), fontsize=14)
        ax.set_ylabel("Frequency", fontsize=14)
        plt.xticks(rotation=45, fontsize=12)
        plt.yticks(fontsize=12)

    plt.tight_layout()
    return fig


def plot_top_n(df: pd.DataFrame, n: int = 20) -> plt.Figure:
    """Bar chart of top-N projects by total_files."""
    sns.set_style("whitegrid")
    fig, ax = plt.subplots(figsize=(14, 8))

    top_df = df.nlargest(n, "total_files")
    sns.barplot(data=top_df, y="project", x="total_files", palette="viridis", ax=ax)
    ax.set_xlabel("Total Files", fontsize=14)
    ax.set_ylabel("Project", fontsize=14)
    ax.set_title(f"Top {n} Projects by Total Files", fontsize=16, fontweight='bold')
    plt.xticks(fontsize=12)
    plt.yticks(fontsize=10)

    # Add text annotations
    for i, v in enumerate(top_df["total_files"]):
        ax.text(v + 0.5, i, f"{v:.0f}", ha='left', va='center', fontsize=12, fontweight='bold')

    plt.tight_layout()
    return fig


def to_deciles(df: pd.DataFrame, metric: str):
    edges = pd.qcut(df[metric], q=10, duplicates='drop', retbins=True)[1]
    df[f'{metric}_decile'] = pd.cut(df[metric], bins=edges, include_lowest=True, labels=False) + 1


def generate_report(base_dir: str, output_pdf: str, output_csv: str):
    """Main function to generate the report."""
    print("Loading and aggregating data...")
    df = load_and_aggregate_tool_metrics(base_dir)

    if df.empty:
        print("No data to process.")
        return

    file_metrics = ['total_files', 'total_lines', 'total_changes']
    print(f"Aggregated data for {len(df)} projects.")
    print(df.head())
    print("\nSummary Statistics:")
    print(df[file_metrics].describe())
    for m in file_metrics:
        to_deciles(df, m)
    df['file_intensity'] = df['total_files_decile'] + df['total_lines_decile'] + df['total_changes_decile']
    s = df['file_intensity']
    df['file_intensity'] = (s - s.min()) / (s.max() - s.min())


    # Save CSV
    df.to_csv(output_csv, index=False)
    print(f"Aggregated data saved to {output_csv}")

    # Create figures
    figures = []
    figures.append(plot_histograms(df))
    figures.append(plot_binned_histograms(df))
    figures.append(plot_scatter(df))
    figures.append(plot_pairplot(df))
    figures.append(plot_top_n(df))

    # Generate PDF
    generate_visualization_report(figures, Path(output_pdf))


if __name__ == "__main__":
    pub.setup()

    parser = argparse.ArgumentParser(description="Generate tool metrics visualization report")
    parser.add_argument("base_dir", default="../temp/october-31", help="Base directory to search for tool_metrics.csv files")
    parser.add_argument("--output_pdf", default="tool_metrics_report.pdf", help="Output PDF file path")
    parser.add_argument("--output_csv", default="tool_metrics_aggregated.csv", help="Output CSV file path")

    args = parser.parse_args()

    generate_report(args.base_dir, args.output_pdf, args.output_csv)
