#!/usr/bin/env python3
"""
Commit sizes analysis script.

This script loads commit statistics from two CSV file types:
- commit_stats_files.csv: File-level commit statistics
- commit_stats_main.csv: Main (aggregate) commit statistics

It separates data into two categories:
1. Non-adopters: Projects in the "non_adopters" directory
2. Adopters: Projects in all other directories (excluding tool_commit_adopters,
             ignored_tools_commit_adopters, and commit_only_adopters)

Results in 4 lists of DataFrames:
- file_stats_non_adopters: File-level stats for non-adopters
- main_stats_non_adopters: Aggregate stats for non-adopters
- file_stats_adopters: File-level stats for adopters
- main_stats_adopters: Aggregate stats for adopters
"""

import pandas as pd
import os
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns
from reports.common import default_args, load_data_basic, generate_visualization_report


def get_include_dirs(base_dir: str, exclude_list: list[str]) -> list[str]:
    """
    List all directories in base_dir and filter out the ones in exclude_list.

    Args:
        base_dir: Root directory to scan
        exclude_list: List of directory names to exclude

    Returns:
        List of directory paths to include
    """
    include_dirs = []
    try:
        for entry in os.scandir(base_dir):
            if entry.is_dir() and entry.name not in exclude_list:
                include_dirs.append(entry.name)
    except PermissionError:
        pass
    return include_dirs


def prepare_distribution_data(commits_adopters: pd.DataFrame, commits_non_adopters: pd.DataFrame) -> dict:
    """
    Prepare data for distribution comparison.

    For non-adopters: separates into author_type == "Human" and "Bot"
    For adopters: separates into author_type == "AI", "Bot", and "Human"

    Also computes total files involved (sum of all file type counts).

    Args:
        commits_adopters: DataFrame with adopter commits
        commits_non_adopters: DataFrame with non-adopter commits

    Returns:
        Dictionary with filtered DataFrames for each category
    """
    data = {}

    # Non-adopters: separate Human and Bot commits
    if commits_non_adopters is not None and not commits_non_adopters.empty:
        non_adopters_human = commits_non_adopters[
            commits_non_adopters['auth_type'] == 'Human'
        ].copy()
        non_adopters_bot = commits_non_adopters[
            commits_non_adopters['auth_type'] == 'Bot'
        ].copy()

        # Calculate total files involved
        file_cols = [col for col in commits_non_adopters.columns if col.startswith('files_')]
        if file_cols:
            non_adopters_human['total_files'] = non_adopters_human[file_cols].sum(axis=1)
            non_adopters_bot['total_files'] = non_adopters_bot[file_cols].sum(axis=1)

        data['non_adopters_human'] = non_adopters_human
        data['non_adopters_bot'] = non_adopters_bot

    # Adopters: separate AI, Bot, and Human commits
    if commits_adopters is not None and not commits_adopters.empty:
        adopters_ai = commits_adopters[
            commits_adopters['auth_type'] == 'AI'
        ].copy()
        adopters_bot = commits_adopters[
            commits_adopters['auth_type'] == 'Bot'
        ].copy()
        adopters_human = commits_adopters[
            commits_adopters['auth_type'] == 'Human'
        ].copy()

        # Calculate total files involved
        file_cols = [col for col in commits_adopters.columns if col.startswith('files_')]
        if file_cols:
            adopters_ai['total_files'] = adopters_ai[file_cols].sum(axis=1)
            adopters_bot['total_files'] = adopters_bot[file_cols].sum(axis=1)
            adopters_human['total_files'] = adopters_human[file_cols].sum(axis=1)

        data['adopters_ai'] = adopters_ai
        data['adopters_bot'] = adopters_bot
        data['adopters_human'] = adopters_human

    return data


def filter_outliers_iqr(data: np.ndarray, multiplier: float = 1.5) -> np.ndarray:
    """
    Filter outliers using IQR (Interquartile Range) method.

    Args:
        data: Array of values
        multiplier: IQR multiplier (default 1.5 for standard boxplot definition)

    Returns:
        Array with outliers removed
    """
    if len(data) == 0:
        return data

    q1 = np.percentile(data, 25)
    q3 = np.percentile(data, 75)
    iqr = q3 - q1
    lower_bound = q1 - multiplier * iqr
    upper_bound = q3 + multiplier * iqr

    return data[(data >= lower_bound) & (data <= upper_bound)]


# ============================================================================
# PHASE 1: Core Data Extraction Helper
# ============================================================================

def extract_metric_values(
    data: dict,
    key: str,
    metric: str,
    filter_positives: bool = True,
    filter_outliers: bool = True,
    threshold: float = 0
) -> tuple[np.ndarray, int]:
    """
    Extract and filter metric values from a category.

    Args:
        data: Dictionary with category DataFrames
        key: Category key (e.g., 'non_adopters_human')
        metric: Metric name (e.g., 'added_lines')
        filter_positives: If True, keep only positive values (for log scale)
        filter_outliers: If True, apply IQR outlier filtering
        threshold: Minimum threshold to apply (values > threshold)

    Returns:
        (filtered_values_array, original_count)
    """
    if key not in data:
        return np.array([]), 0

    df = data[key]
    if metric not in df.columns:
        return np.array([]), 0

    values = df[metric].dropna().values

    # Apply threshold filter
    if threshold > 0:
        values = values[values > threshold]

    # Filter positive values for log scale
    if filter_positives:
        values = values[values > 0]

    # Filter outliers
    if filter_outliers:
        values = filter_outliers_iqr(values)

    count = len(values)
    return values, count


# ============================================================================
# PHASE 2: Category Configuration System
# ============================================================================

def get_default_categories() -> list[tuple[str, str, str]]:
    """
    Get default category configuration.

    Returns:
        List of (key, label, color) tuples
    """
    return [
        ('non_adopters_human', 'Non-adopters\n(Human)', '#1f77b4'),
        ('non_adopters_bot', 'Non-adopters\n(Bot)', '#2ca02c'),
        ('adopters_human', 'Adopters\n(Human)', '#ff7f0e'),
        ('adopters_bot', 'Adopters\n(Bot)', '#d62728'),
        ('adopters_ai', 'Adopters\n(AI)', '#9467bd')
    ]


def iterate_categories_for_metric(
    data: dict,
    metric: str,
    categories: list[tuple] = None,
    filter_outliers: bool = True,
    threshold: float = 0
) -> list[tuple]:
    """
    Iterate categories and extract data for a metric.

    Args:
        data: Dictionary with category DataFrames
        metric: Metric name to extract
        categories: List of (key, label, color) tuples. If None, uses defaults.
        filter_outliers: If True, apply IQR outlier filtering
        threshold: Minimum threshold to apply

    Returns:
        List of (values, label, color, count) tuples
    """
    if categories is None:
        categories = get_default_categories()

    results = []
    for key, label, color in categories:
        values, count = extract_metric_values(
            data, key, metric,
            filter_positives=True,
            filter_outliers=filter_outliers,
            threshold=threshold
        )
        results.append((values, label, color, count))

    return results


# ============================================================================
# PHASE 3 & 4: Unified Plotting Functions
# ============================================================================

def plot_distribution_comparison(
    data: dict,
    filter_outliers: bool = True,
    thresholds: dict[str, float] = None,
    categories: list[tuple] = None
) -> plt.Figure:
    """
    Create boxplots comparing distributions with log scale.

    Args:
        data: Dictionary with filtered DataFrames from prepare_distribution_data()
        filter_outliers: If True, filter outliers using IQR method
        thresholds: Dict mapping metric names to minimum thresholds
                   e.g., {'added_lines': 10, 'total_files': 1}
        categories: List of (key, label, color) tuples. If None, uses defaults.

    Returns:
        matplotlib Figure object
    """
    if thresholds is None:
        thresholds = {}

    if categories is None:
        categories = get_default_categories()

    fig, axes = plt.subplots(1, 3, figsize=(16, 5))
    metrics = ['added_lines', 'deleted_lines', 'total_files']

    for ax, metric in zip(axes, metrics):
        threshold = thresholds.get(metric, 0)

        # Extract data for all categories
        category_data = iterate_categories_for_metric(
            data, metric, categories, filter_outliers, threshold
        )

        # Prepare for boxplot
        box_data = [values for values, _, _, _ in category_data]
        labels = [label for _, label, _, _ in category_data]
        colors = [color for _, _, color, _ in category_data]
        counts = [count for _, _, _, count in category_data]

        # Create boxplot
        bp = ax.boxplot(box_data, labels=labels, patch_artist=True, showfliers=False)

        # Apply colors
        for patch, color in zip(bp['boxes'], colors):
            patch.set_facecolor(color)

        # Style median lines
        for median in bp['medians']:
            median.set_color('black')
            median.set_linewidth(2)

        # Configure axis
        ax.set_yscale('log')
        labels_with_counts = [f"{label}\n(n={count})" for label, count in zip(labels, counts)]
        ax.set_xticklabels(labels_with_counts)
        ax.set_ylabel(metric.replace('_', ' ').title(), fontsize=12)

        # Title with threshold info
        title = metric.replace('_', ' ').title()
        if threshold > 0:
            title += f' (> {threshold})'
        ax.set_title(title, fontsize=13, fontweight='bold')
        ax.grid(axis='y', alpha=0.3, which='both')

    plt.tight_layout()
    return fig


def plot_distribution_comparison_violin(
    data: dict,
    filter_outliers: bool = True,
    categories: list[tuple]|None = None
) -> plt.Figure:
    """
    Create violin plots comparing distributions with log scale.

    Args:
        data: Dictionary with filtered DataFrames from prepare_distribution_data()
        filter_outliers: If True, filter outliers using IQR method
        categories: List of (key, label, color) tuples. If None, uses defaults.

    Returns:
        matplotlib Figure object
    """
    if categories is None:
        categories = get_default_categories()

    sns.set_style("white")
    fig, axes = plt.subplots(1, 3, figsize=(18, 7))
    metrics = ['added_lines', 'deleted_lines', 'total_files']

    for ax, metric in zip(axes, metrics):
        # Extract data for all categories
        category_data = iterate_categories_for_metric(
            data, metric, categories, filter_outliers
        )

        plot_data = [values for values, _, _, _ in category_data]
        labels = [label for _, label, _, _ in category_data]
        colors = [color for _, _, color, _ in category_data]

        if not plot_data:
            continue

        # Create violin plot
        parts = ax.violinplot(
            plot_data,
            positions=range(len(plot_data)),
            showmeans=True,
            showmedians=True,
            widths=0.7
        )

        # Apply colors and styling
        for i, pc in enumerate(parts['bodies']):
            pc.set_facecolor(colors[i])
            pc.set_alpha(0.8)
            pc.set_edgecolor('black')
            pc.set_linewidth(1)

        # Style other elements
        for partname in ('cbars', 'cmins', 'cmaxes', 'cmedians', 'cmeans'):
            if partname in parts:
                parts[partname].set_edgecolor('black')
                parts[partname].set_linewidth(1.5)

        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels(labels, fontsize=11)
        ax.set_yscale('log')
        ax.set_ylabel(metric.replace('_', ' ').title(), fontsize=13, fontweight='bold')
        ax.set_title(metric.replace('_', ' ').title(), fontsize=14, fontweight='bold')
        ax.grid(axis='y', alpha=0.3, which='both', linestyle='--')

    plt.tight_layout()
    return fig


# ============================================================================
# PHASE 5: Binned Plot with Configuration
# ============================================================================

def get_default_bins_config() -> dict:
    """
    Get default bin configurations for each metric.

    Returns:
        Dict mapping metric names to {'bins': [...], 'labels': [...]}
    """
    return {
        'added_lines': {
            'bins': [0, 1, 5, 20, 50, 100, 500, 1000, float('inf')],
            'labels': ['<1', '1-5', '5-20', '20-50', '50-100', '100-500', '500-1000', '1000+']
        },
        'deleted_lines': {
            'bins': [0, 1, 5, 20, 50, 100, 500, 1000, float('inf')],
            'labels': ['<1', '1-5', '5-20', '20-50', '50-100', '100-500', '500-1000', '1000+']
        },
        'total_files': {
            'bins': [0, 1, 2, 5, 10, 20, 50, float('inf')],
            'labels': ['<1', '1-2', '2-5', '5-10', '10-20', '20-50', '50+']
        }
    }


def plot_distribution_comparison_binned(
    data: dict,
    bins_config: dict = None,
    categories: list[tuple] = None
) -> plt.Figure:
    """
    Create binned bar charts comparing distributions.

    Args:
        data: Dictionary with filtered DataFrames from prepare_distribution_data()
        bins_config: Dict mapping metric to {'bins': [...], 'labels': [...]}
                    If None, uses default configuration.
        categories: List of (key, label, color) tuples. If None, uses defaults.

    Returns:
        matplotlib Figure object
    """
    if bins_config is None:
        bins_config = get_default_bins_config()

    if categories is None:
        categories = get_default_categories()

    sns.set_style("white")
    fig, axes = plt.subplots(1, 3, figsize=(18, 7))
    metrics = ['added_lines', 'deleted_lines', 'total_files']

    for ax, metric in zip(axes, metrics):
        config = bins_config[metric]
        bins = config['bins']
        bin_labels = config['labels']

        # Collect binned data for each category
        bin_percentages = {label: [] for label in bin_labels}
        category_labels = []

        for key, category_label, color in categories:
            values, _ = extract_metric_values(
                data, key, metric,
                filter_positives=True,
                filter_outliers=False,
                threshold=0
            )

            if len(values) == 0:
                continue

            # Bin the values
            binned = pd.cut(values, bins=bins, labels=bin_labels, right=False)
            counts = binned.value_counts().reindex(bin_labels, fill_value=0)
            percentages = (counts / len(values) * 100).values

            for label, pct in zip(bin_labels, percentages):
                bin_percentages[label].append(pct)

            category_labels.append(category_label)

        # Create grouped bar chart
        if not category_labels:
            continue

        x = np.arange(len(category_labels))
        bar_width = 0.85 / len(bin_labels)

        # Use viridis for bins
        bin_colors = plt.cm.viridis(np.linspace(0, 1, len(bin_labels)))

        for i, bin_label in enumerate(bin_labels):
            values = bin_percentages[bin_label]
            x_offset = x + (i - len(bin_labels) / 2 + 0.5) * bar_width
            ax.bar(
                x_offset, values, bar_width,
                label=bin_label,
                color=bin_colors[i],
                edgecolor='black',
                linewidth=0.5
            )

        ax.set_xticks(x)
        ax.set_xticklabels(category_labels, fontsize=11)
        ax.set_ylabel('Percentage of Commits (%)', fontsize=13, fontweight='bold')
        ax.set_title(metric.replace('_', ' ').title(), fontsize=14, fontweight='bold')
        ax.legend(
            title=f'{metric.replace("_", " ").title()} Bins',
            fontsize=9,
            title_fontsize=10,
            ncol=2
        )
        ax.grid(axis='y', alpha=0.3, linestyle='--')
        ax.set_ylim(0, 100)

    plt.tight_layout()
    return fig


# ============================================================================
# Data Processing Functions (Unchanged)
# ============================================================================

def compute_commit_statistics(files_df: pd.DataFrame, main_df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute commit-level statistics by aggregating file-level data.

    For each commit (identified by commit_sha):
    - Sum added_lines and deleted_lines across all files
    - Count files by type (added, modified, renamed, deleted)
    - Join with main_df to get auth_type information

    Args:
        files_df: File-level statistics DataFrame
        main_df: Main (aggregate) statistics DataFrame

    Returns:
        DataFrame with commit-level statistics including auth_type
    """
    if files_df.empty or main_df.empty:
        return pd.DataFrame()

    # Group by commit_sha and aggregate file-level statistics
    commit_stats = files_df.groupby('commit_sha').agg(
        added_lines=('added_lines', 'sum'),
        deleted_lines=('deleted_lines', 'sum'),
    ).reset_index()

    # Count files by type for each commit
    file_counts = files_df.groupby(['commit_sha', 'type']).size().unstack(fill_value=0)
    file_counts = file_counts.reset_index()

    # Rename columns to indicate they are file counts
    for col in file_counts.columns:
        if col != 'commit_sha':
            file_counts.rename(columns={col: f'files_{col}'}, inplace=True)

    # Merge the two aggregated DataFrames
    commit_stats = commit_stats.merge(file_counts, on='commit_sha', how='left')

    if 'commit_sha' not in main_df.columns:
        main_df['commit_sha'] = main_df['sha']

    # Join with main_df to get auth_type
    commit_stats = commit_stats.merge(
        main_df[['commit_sha', 'auth_type']],
        on='commit_sha',
        how='left'
    )

    return commit_stats

def generate_visualizations(args, commits_adopters, commits_non_adopters):
    print("="*80)
    print("Generating distribution comparisons...")
    print("="*80 + "\n")

    dist_data = prepare_distribution_data(commits_adopters, commits_non_adopters)

    figures = []
    if dist_data:
        # Standard distribution
        fig_boxplot = plot_distribution_comparison(dist_data)
        figures.append(fig_boxplot)

        # Filtered distribution
        #fig_filtered = plot_distribution_comparison(
        #    dist_data,
        #    thresholds={'added_lines': 10, 'deleted_lines': 10, 'total_files': 1}
        #)
        #figures.append(fig_filtered)

        # Violin plot
        #fig_violin = plot_distribution_comparison_violin(dist_data)
        #figures.append(fig_violin)

        # Binned plot
        fig_binned = plot_distribution_comparison_binned(dist_data)
        figures.append(fig_binned)

    if figures:
        generate_visualization_report(figures, Path(args.output_pdf))
        print(f"Saved visualizations to {args.output_pdf}\n")

# ============================================================================
# PHASE 6: Updated Main Function
# ============================================================================

def main():
    parser = default_args("Analyzes commit sizes by category (adopters vs non-adopters)")
    parser.add_argument('--cache-dir', type=str, default='./commit_stats_cache',
                        help='Directory to cache computed commit statistics')
    parser.add_argument('--no-cache', action='store_true',
                        help='Skip loading from cache and recompute statistics')
    parser.add_argument('--output-pdf', type=str, default='commit_sizes_report.pdf',
                        help='Output PDF file path for visualizations')
    args = parser.parse_args()

    base_dir = args.input
    cache_dir = Path(args.cache_dir)
    cache_adopters = cache_dir / 'commits_adopters.csv'
    cache_non_adopters = cache_dir / 'commits_non_adopters.csv'

    print(f"Loading commit statistics from {base_dir}\n")

    # Try to load from cache if available
    commits_adopters = None
    commits_non_adopters = None

    if not args.no_cache and cache_adopters.exists() and cache_non_adopters.exists():
        print("Loading from cache...\n")
        try:
            commits_adopters = pd.read_csv(cache_adopters)
            commits_non_adopters = pd.read_csv(cache_non_adopters)
            print(f"Loaded adopters commits: {commits_adopters.shape[0]} rows")
            print(f"Loaded non-adopters commits: {commits_non_adopters.shape[0]} rows\n")
        except Exception as e:
            print(f"Warning: Could not load from cache: {e}\n")
            print("Recomputing statistics...\n")

    # If data was loaded from cache, generate visualizations and return
    if commits_adopters is not None and commits_non_adopters is not None:
        generate_visualizations(args, commits_adopters, commits_non_adopters)

        return

    # Get directories to include for adopters (everything except the excluded ones)
    exclude_dirs_1 = get_include_dirs(base_dir, ["tool_commit_adopters","ignored_tools_commit_adopters","commit_only_adopters"])
    exclude_dirs_2 = get_include_dirs(base_dir, ["non_adopters"])

    # Load file-level stats for adopters
    print("Loading commit_stats_files.csv for adopters...")
    file_stats_adopters = load_data_basic(
        base_dir,
        filename="commit_stats_files.csv",
        exclude_dirs=exclude_dirs_1
    )
    print(f"Loaded {len(file_stats_adopters)} file stat DataFrames from adopters\n")

    # Load aggregate stats for adopters
    print("Loading commit_stats_main.csv for adopters...")
    main_stats_adopters = load_data_basic(
        base_dir,
        filename="commit_stats_main.csv",
        exclude_dirs=exclude_dirs_1
    )
    print(f"Loaded {len(main_stats_adopters)} main stat DataFrames from adopters\n")

    # Load file-level stats for non-adopters
    print("Loading commit_stats_files.csv for non-adopters...")
    non_adopters_path = os.path.join(base_dir, "non_adopters")
    file_stats_non_adopters = load_data_basic(
        non_adopters_path,
        filename="commit_stats_files.csv",
        exclude_dirs=exclude_dirs_2
    )
    print(f"Loaded {len(file_stats_non_adopters)} file stat DataFrames from non-adopters\n")

    # Load aggregate stats for non-adopters
    print("Loading commit_stats_main.csv for non-adopters...")
    main_stats_non_adopters = load_data_basic(
        non_adopters_path,
        filename="commit_stats_main.csv",
        exclude_dirs=exclude_dirs_2
    )
    print(f"Loaded {len(main_stats_non_adopters)} main stat DataFrames from non-adopters\n")

    # Combine and display basic stats
    if file_stats_non_adopters:
        file_non_adopters_combined = pd.concat(file_stats_non_adopters, ignore_index=True)
        print(f"Non-adopters (file stats): {file_non_adopters_combined.shape[0]} rows")
        print(f"  Columns: {list(file_non_adopters_combined.columns)}\n")

    if main_stats_non_adopters:
        main_non_adopters_combined = pd.concat(main_stats_non_adopters, ignore_index=True)
        print(f"Non-adopters (main stats): {main_non_adopters_combined.shape[0]} rows")
        print(f"  Columns: {list(main_non_adopters_combined.columns)}\n")

    if file_stats_adopters:
        file_adopters_combined = pd.concat(file_stats_adopters, ignore_index=True)
        print(f"Adopters (file stats): {file_adopters_combined.shape[0]} rows")
        print(f"  Columns: {list(file_adopters_combined.columns)}\n")

    if main_stats_adopters:
        main_adopters_combined = pd.concat(main_stats_adopters, ignore_index=True)
        print(f"Adopters (main stats): {main_adopters_combined.shape[0]} rows")
        print(f"  Columns: {list(main_adopters_combined.columns)}\n")

    # Compute commit statistics
    print("="*80)
    print("Computing commit-level statistics...")
    print("="*80 + "\n")

    if file_stats_non_adopters and main_stats_non_adopters:
        print("Computing commit statistics for non-adopters...")
        commits_non_adopters = compute_commit_statistics(
            file_non_adopters_combined,
            main_non_adopters_combined
        )
        print(f"Non-adopters (commit stats): {commits_non_adopters.shape[0]} commits")
        print(f"  Columns: {list(commits_non_adopters.columns)}\n")

    if file_stats_adopters and main_stats_adopters:
        print("Computing commit statistics for adopters...")
        commits_adopters = compute_commit_statistics(
            file_adopters_combined,
            main_adopters_combined
        )
        print(f"Adopters (commit stats): {commits_adopters.shape[0]} commits")
        print(f"  Columns: {list(commits_adopters.columns)}\n")

    # Save to cache
    print("="*80)
    print("Saving results to cache...")
    print("="*80 + "\n")

    cache_dir.mkdir(parents=True, exist_ok=True)

    if commits_non_adopters is not None and not commits_non_adopters.empty:
        commits_non_adopters.to_csv(cache_non_adopters, index=False)
        print(f"Saved non-adopters commits to {cache_non_adopters}\n")

    if commits_adopters is not None and not commits_adopters.empty:
        commits_adopters.to_csv(cache_adopters, index=False)
        print(f"Saved adopters commits to {cache_adopters}\n")

    # Generate distribution comparisons
    generate_visualizations(args, commits_adopters, commits_non_adopters)

if __name__ == "__main__":
    main()
