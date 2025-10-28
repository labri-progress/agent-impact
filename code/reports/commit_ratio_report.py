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


def load_commit_ratios(base_dir: str) -> pd.DataFrame:
    """
    Load ratios.csv files and extract commit_ratio per project.

    Args:
        base_dir: Root directory to search for ratios.csv files

    Returns:
        DataFrame with columns: project, commit_ratio
    """
    df = load_data(base_dir, filename="ratios.csv")

    if df.empty:
        print("No ratios.csv files found.")
        return pd.DataFrame()

    # Aggregate commit_ratio per project, e.g., mean
    if "commit_ratio" in df.columns and "project" in df.columns:
        aggregated = df.groupby("project")["commit_ratio"].mean().reset_index()
        return aggregated
    else:
        print("commit_ratio or project column not found.")
        return pd.DataFrame()


def merge_data(tool_df: pd.DataFrame, ratio_df: pd.DataFrame) -> pd.DataFrame:
    """
    Merge tool metrics and commit ratios on project, excluding zero commit_ratio.

    Args:
        tool_df: DataFrame from tool_metrics
        ratio_df: DataFrame from ratios

    Returns:
        Merged DataFrame
    """
    merged = pd.merge(tool_df, ratio_df, on="project", how="inner")
    merged = merged[merged['commit_ratio'] > 0]  # Exclude zero commit_ratio
    return merged


def plot_scatter_vs_ratio(df: pd.DataFrame) -> plt.Figure:
    """Scatter plots of each tool metric vs commit_ratio."""
    sns.set_style("whitegrid")
    fig, axes = plt.subplots(1, 3, figsize=(18, 6))

    metrics = ["total_files", "total_lines", "total_changes"]
    for i, metric in enumerate(metrics):
        ax = axes[i]
        plot_data = df[df[metric] > 0].copy()  # Ensure positive for log
        sns.regplot(data=plot_data, x=metric, y="commit_ratio", ax=ax, scatter_kws={'alpha':0.5}, line_kws={'color':'red'})
        ax.set_xscale('log')
        ax.set_xlabel(f"{metric.replace('_', ' ').title()} (log)", fontsize=14)
        ax.set_title(f"{metric.replace('_', ' ').title()} vs Commit Ratio", fontsize=16, fontweight='bold')
        ax.set_ylabel("Commit Ratio", fontsize=14)
        plt.xticks(fontsize=12)
        plt.yticks(fontsize=12)

    plt.tight_layout()
    return fig


def plot_correlation_heatmap(df: pd.DataFrame) -> plt.Figure:
    """Correlation heatmap of all metrics."""
    sns.set_style("whitegrid")
    fig, ax = plt.subplots(figsize=(8, 6))

    corr = df[['total_files', 'total_lines', 'total_changes', 'commit_ratio']].corr()
    sns.heatmap(corr, annot=True, cmap="coolwarm", ax=ax, square=True)
    ax.set_title("Correlation Heatmap", fontsize=16, fontweight='bold')

    plt.tight_layout()
    return fig


def generate_report(base_dir: str, output_pdf: str, output_csv: str):
    """Main function to generate the report."""
    print("Loading tool metrics...")
    tool_df = load_and_aggregate_tool_metrics(base_dir)

    print("Loading commit ratios...")
    ratio_df = load_commit_ratios(base_dir)

    if tool_df.empty or ratio_df.empty:
        print("Data loading failed.")
        return

    print("Merging data...")
    df = merge_data(tool_df, ratio_df)

    if df.empty:
        print("No merged data.")
        return

    print(f"Merged data for {len(df)} projects.")
    print(df.head())

    print("\nCorrelations with Commit Ratio:")
    for col in ['total_files', 'total_lines', 'total_changes']:
        corr = df[col].corr(df['commit_ratio'])
        print(f"{col}: {corr:.2f}")

    # Save CSV
    df.to_csv(output_csv, index=False)
    print(f"Merged data saved to {output_csv}")

    # Create figures
    figures = []
    figures.append(plot_scatter_vs_ratio(df))
    figures.append(plot_correlation_heatmap(df))

    # Generate PDF
    generate_visualization_report(figures, Path(output_pdf))


if __name__ == "__main__":
    pub.setup()

    parser = argparse.ArgumentParser(description="Generate commit ratio relationship report")
    parser.add_argument("--base_dir", default="../temp/october-26", help="Base directory to search for CSV files")
    parser.add_argument("--output_pdf", default="commit_ratio_report.pdf", help="Output PDF file path")
    parser.add_argument("--output_csv", default="commit_ratio_merged.csv", help="Output CSV file path")

    args = parser.parse_args()

    generate_report(args.base_dir, args.output_pdf, args.output_csv)
