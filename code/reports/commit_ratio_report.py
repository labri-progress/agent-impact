import pandas as pd
import matplotlib.pyplot as plt
import math
import seaborn as sns
import numpy as np
import scipy.stats as stats
import sys
import os
import argparse
from pathlib import Path
from reports.common import generate_visualization_report, default_args, filter_df

def to_deciles(df: pd.DataFrame, metric: str):
    edges = pd.qcut(df[metric], q=10, duplicates='drop', retbins=True)[1]
    df[f'{metric}_decile'] = pd.cut(df[metric], bins=edges, include_lowest=True, labels=False) + 1

def add_intensity_metric(df):
    file_metrics = ['total_files', 'total_lines', 'total_changes']
    for m in file_metrics:
        to_deciles(df, m)
    df['file_intensity'] = df['total_files_decile'] + df['total_lines_decile'] + df['total_changes_decile']
    s = df['file_intensity']
    df['file_intensity'] = (s - s.min()) / (s.max() - s.min())

def plot_scatter_vs_ratio(df: pd.DataFrame, metrics) -> plt.Figure:
    """Scatter plots of each tool metric vs commit_ratio."""
    sns.set_style("white")
    fig, axes = plt.subplots(2, 2, figsize=(18, 6))

    for i, metric in enumerate(metrics):
        ax = axes[i]
        plot_data = df[df[metric] > 0].copy()  # Ensure positive for log
        sns.regplot(data=plot_data, x=metric, y="overall_r", ax=ax, scatter_kws={'alpha':0.5}, line_kws={'color':'red'})
        ax.set_xscale('log')
        ax.set_xlabel(f"{metric.replace('_', ' ').title()} (log)", fontsize=14)
        ax.set_title(f"{metric.replace('_', ' ').title()} vs Commit Ratio", fontsize=16, fontweight='bold')
        ax.set_ylabel("Commit Ratio", fontsize=14)
        plt.xticks(fontsize=12)
        plt.yticks(fontsize=12)

    plt.tight_layout()
    return fig


def plot_correlation_heatmap(df: pd.DataFrame, metrics) -> plt.Figure:
    """Correlation heatmap of all metrics."""
    sns.set_style("whitegrid")
    fig, ax = plt.subplots(figsize=(8, 6))

    corr = df[metrics].corr()
    sns.heatmap(corr, annot=True, cmap="coolwarm", ax=ax, square=True)
    ax.set_title("Correlation Heatmap", fontsize=16, fontweight='bold')

    plt.tight_layout()
    return fig

def plot_violin(df: pd.DataFrame, metrics) -> plt.Figure:
    """Violin plot comparing distributions of the three metrics."""
    fig, ax = plt.subplots(figsize=(10, 6))

    # Melt for seaborn
    melted = df[metrics].melt(var_name='Metric', value_name='Value')
    sns.violinplot(data=melted, x='Metric', y='Value', ax=ax, inner='quartile')
    ax.set_title("Comparison of Metric Distributions", fontsize=14, weight="bold")
    ax.set_ylabel("Values (log for Lines/Changes)")
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    plt.tight_layout()
    return fig



def plot_violin_sep(df: pd.DataFrame, metrics, sharey=False, trim_outliers=True) -> plt.Figure:
    """
    Create violin plots for each metric in subplots.
    - Layout adapts automatically based on the number of metrics.
    - Optionally trims extreme outliers for clearer visualization.
    - Optionally shares the y-axis for comparison.
    """
    n = len(metrics)

    # Determine grid layout
    n_cols = math.ceil(math.sqrt(n))
    n_rows = math.ceil(n / n_cols)

    fig, axes = plt.subplots(
        n_rows, n_cols, figsize=(5 * n_cols, 5 * n_rows), sharey=sharey
    )
    axes = axes.flatten() if n > 1 else [axes]

    for i, metric in enumerate(metrics):
        data = df[metric].dropna()

        # Optionally trim outliers for visualization (1st–99th percentile)
        if trim_outliers and len(data) > 0:
            lower, upper = np.percentile(data, [1, 99])
            data = data[(data >= lower) & (data <= upper)]

        sns.violinplot(y=data, ax=axes[i], inner='quartile', cut=0)
        axes[i].set_title(metric, fontsize=13, weight='bold')
        axes[i].set_xlabel("")
        axes[i].set_ylabel("Value (log for Lines/Changes)")
        axes[i].grid(axis="y", linestyle="--", alpha=0.4)

    # Hide unused subplots
    for j in range(len(metrics), len(axes)):
        axes[j].set_visible(False)

    fig.suptitle("Comparison of Metric Distributions", fontsize=15, weight="bold")
    plt.tight_layout(rect=[0, 0, 1, 0.95])

    return fig

def plot_binned_histograms(df: pd.DataFrame, metrics, bins) -> plt.Figure:
    """Binned histograms showing percentage distribution for each metric."""
    sns.set_style("white")
    n = len(metrics)

    # Determine grid layout
    n_cols = math.ceil(math.sqrt(n))
    n_rows = math.ceil(n / n_cols)

    fig, axes = plt.subplots(
        n_rows, n_cols, figsize=(5 * n_cols, 5 * n_rows), sharey=True
    )
    axes = axes.flatten() if n > 1 else [axes]

    labels = bins_to_labels(bins)
    all_max = 0  # track the maximum percentage across all metrics

    # First pass: plot histograms and find global max
    for i, metric in enumerate(metrics):
        ax = axes[i]
        data = df[metric].dropna()

        # Bin and compute percentage per bin
        binned = pd.cut(data, bins=bins, labels=labels, right=False)
        counts = binned.value_counts().reindex(labels, fill_value=0)
        percentages = counts / counts.sum() * 100
        all_max = max(all_max, percentages.max())

        sns.barplot(x=percentages.index, y=percentages.values, ax=ax, palette="viridis")

        ax.set_title(metric, fontsize=16, fontweight='bold')
        ax.set_xlabel(metric.replace("_", " ").title(), fontsize=14)
        ax.set_ylabel("Percentage (%)", fontsize=14)
        ax.grid(axis="y", linestyle="--", alpha=0.4)

        ax.tick_params(axis='x', rotation=45, labelsize=12)
        ax.tick_params(axis='y', labelsize=12)

    # Second pass: apply a shared y-limit with a bit of headroom
    ymax = all_max * 1.15 if all_max > 0 else 1
    for ax in axes[:len(metrics)]:
        ax.set_ylim(0, ymax)

    # Hide unused subplots
    for j in range(len(metrics), len(axes)):
        axes[j].set_visible(False)

    plt.tight_layout()
    return fig

def plot_binned_histograms_by_bin(df: pd.DataFrame, metrics, bins) -> plt.Figure:
    """
    Creates one subplot per bin range.
    Each subplot compares the percentage of values from each metric that fall into that bin.
    """
    sns.set_style("white")

    labels = bins_to_labels(bins)
    n = len(labels)

    # Determine grid layout based on number of bins
    n_cols = math.ceil(math.sqrt(n))
    n_rows = math.ceil(n / n_cols)

    fig, axes = plt.subplots(
        n_rows, n_cols, figsize=(5 * n_cols, 5 * n_rows), sharey=True
    )
    axes = axes.flatten() if n > 1 else [axes]

    # Calculate percentage per bin for each metric
    percentages_df = pd.DataFrame(index=labels, columns=metrics)
    for metric in metrics:
        data = df[metric].dropna()
        binned = pd.cut(data, bins=bins, labels=labels, right=False)
        counts = binned.value_counts().reindex(labels, fill_value=0)
        percentages = counts / counts.sum() * 100
        percentages_df[metric] = percentages

    # Track global maximum for consistent y-axis
    all_max = percentages_df.max().max()

    # Plot one graph per bin
    for i, bin_label in enumerate(labels):
        if i >= len(axes):
            break
        ax = axes[i]
        sns.barplot(
            x=percentages_df.columns,
            y=percentages_df.loc[bin_label].values,
            ax=ax,
            palette="viridis"
        )
        ax.set_title(f"Bin: {bin_label}", fontsize=15, fontweight='bold')
        ax.set_xlabel("Metric", fontsize=13)
        ax.set_ylabel("Percentage (%)", fontsize=13)
        ax.set_ylim(0, all_max * 1.15 if all_max > 0 else 1)
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        ax.tick_params(axis='x', rotation=45, labelsize=11)
        ax.tick_params(axis='y', labelsize=11)

    # Hide unused subplots
    for j in range(len(labels), len(axes)):
        axes[j].set_visible(False)

    fig.suptitle("Distribution of Metrics Across Bins", fontsize=16, fontweight="bold")
    plt.tight_layout(rect=[0, 0, 1, 0.95])

    return fig

def bins_to_labels(bins):
    tuples = zip(bins[:-1],bins[1:])
    #tuples = list(tuples)[1:]
    return [f"{a}--{b}" for a,b in tuples]

def generate_report(df: pd.DataFrame, output_pdf: str):
    """Main function to generate the report."""
    add_intensity_metric(df)
    df = df[df['overall_r'] > 0]
    # Create figures
    figures = []
    figures.append(plot_violin_sep(df,  ['total_files', 'total_lines', 'total_changes',  'file_intensity', 'overall_r']))
    figures.append(plot_violin_sep(df,  ['overall_r', 'code_r', 'documentation_r',  'configuration_r', 'files_r',
            'contributors_r','lines_added_r', 'lines_deleted_r', 'velocity_r']))
    figures.append(plot_binned_histograms(df,  ['overall_r', 'code_r', 'documentation_r',  'configuration_r', 'files_r',
            'contributors_r','lines_added_r', 'lines_deleted_r', 'velocity_r'], [0, 1, 5, 10, 20, 50, 100]))
    figures.append(plot_binned_histograms_by_bin(df,  ['overall_r', 'code_r', 'documentation_r',  'configuration_r', 'files_r',
            'contributors_r','lines_added_r', 'lines_deleted_r', 'velocity_r'], [0, 1, 5, 10, 20, 50, 100]))

    figures.append(plot_correlation_heatmap(df, ['total_files', 'total_lines', 'total_changes',  'file_intensity', 'overall_r']))

    # Generate PDF
    generate_visualization_report(figures, Path(output_pdf))

languages = ["JavaScript", "TypeScript", "Go", "Rust", "Java", "Pascal", "HTML", "CSS", "JSON", "PHP", "Kotlin", "Swift", "Ruby", "Dart", "TSX", "Markdown"]

def generate_report_pl(df: pd.DataFrame, output_pdf: str):
    """Main function to generate the report."""
    # df = df[df['overall_r'] > 0]
    # Create figures
    figures = []
    lits = ["r", "f", "add", "del"]
    figures.append(plot_binned_histograms(df, [f"{lg}_{lit}"  for lit in lits for lg in languages], [1, 5, 10, 20, 50, 100]))
    for lit in lits:
        figures.append(plot_binned_histograms_by_bin(df,  [f"{lg}_{lit}" for lg in languages], [1, 5, 10, 20, 50, 100]))

    #figures.append(plot_correlation_heatmap(df, ['total_files', 'total_lines', 'total_changes',  'file_intensity', 'overall_r']))

    # Generate PDF
    generate_visualization_report(figures, Path(output_pdf))


if __name__ == "__main__":
    parser = default_args("Computes basic adoption statistics ")
    _ = parser.add_argument('--output', type=str, default='../temp/reports/commit_ratio_report', help='Comma-separated list of patterns to select from github_url')

    args = parser.parse_args()
    df: pd.DataFrame = pd.read_csv(args.input)
    df = filter_df(df, args, "github_url")
    if "main" in args.input:
        generate_report(df, f"{args.output}_main.pdf")
    else:
        generate_report_pl(df, f"{args.output}_pl.pdf")
