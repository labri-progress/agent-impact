import pandas as pd
from pandas.core.reshape.merge import MergeHow, Suffixes
import seaborn as sns
import matplotlib.pyplot as plt
from matplotlib.pyplot import Figure
from matplotlib.ticker import PercentFormatter
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
import os
import platform
import argparse
from pathlib import Path
from typing import List, Optional, Tuple


def _prepare_and_filter_data(
    df: pd.DataFrame,
    metrics: List[str],
    target: Optional[str] = None,
    filter_dict: Optional[dict] = None,
) -> pd.DataFrame:
    """
    Consolidates data cleaning, filtering, and type conversion.
    """
    df = df.copy()

    # Apply filters if provided
    if filter_dict:
        for col, val in filter_dict.items():
            if col not in df.columns:
                raise ValueError(f"Filter column '{col}' not found in DataFrame.")

            if isinstance(val, dict):
                df[col] = pd.to_numeric(df[col], errors='coerce')
                if 'min' in val:
                    df = df[df[col] >= val['min']]
                if 'max' in val:
                    df = df[df[col] <= val['max']]
            else:
                if isinstance(val, bool):
                    df[col] = df[col].astype(bool)
                df = df[df[col] == val]

    # Convert metric and target columns to appropriate types
    columns_to_process = metrics + ([target] if target else [])
    for col in columns_to_process:
        if df[col].dtype == 'bool' or col == target:
            df[col] = df[col].astype(bool)
        else:
            df[col] = pd.to_numeric(df[col], errors='coerce')

    # Drop rows with NaN values in the specified columns
    df = df.dropna(subset=columns_to_process)

    if len(df) == 0:
        raise ValueError(f"No valid data after cleaning for metrics: {', '.join(columns_to_process)}.")

    return df


def _calculate_deciles(df: pd.DataFrame, decile_metric: str) -> Tuple[pd.DataFrame, List[str]]:
    """
    Bins a metric into deciles and generates corresponding labels.
    """
    bins = pd.qcut(df[decile_metric], q=10, duplicates='drop', retbins=True)
    decile_labels, bin_edges = bins[0], bins[1]

    range_labels = [f"{bin_edges[i]:,.0f}–{bin_edges[i+1]:,.0f}" for i in range(len(bin_edges) - 1)]

    decile_to_range = dict(zip(decile_labels.cat.categories, range_labels))
    df['range_label'] = df[decile_labels.name].map(decile_to_range)
    df['range_label'] = pd.Categorical(df['range_label'], categories=range_labels, ordered=True)

    return df, range_labels


def merge_dataframes_by_github_url(file1_path: Path, file2_path: Path, how: MergeHow='inner', suffixes: Suffixes=('_left', '_right')):
    """
    Reads two CSV files as pandas DataFrames and merges them on the 'github_url' column.
    """
    df1 = pd.read_csv(file1_path)
    df2 = pd.read_csv(file2_path)

    if 'github_url' not in df1.columns:
        raise ValueError(f"'github_url' column not found in {file1_path}")
    if 'github_url' not in df2.columns:
        raise ValueError(f"'github_url' column not found in {file2_path}")

    return pd.merge(df1, df2, on='github_url', how=how, suffixes=suffixes)

def print_basic_report(df):
    bool_columns = ['tool_use', 'commit_use', 'sampled', 'ignored_tools']
    for col in bool_columns:
        if col in df.columns:
            df[col] = df[col].astype(bool)

    total_projects = len(df)
    tool_use_true_count = df['tool_use'].sum()
    percent_tool_use = (tool_use_true_count / total_projects) * 100
    print(f"1. Percent of projects where tool_use is True: {percent_tool_use:.2f}%")

    tool_use_true_df = df[df['tool_use']]
    if not tool_use_true_df.empty:
        commit_use_and_tool_use_true = tool_use_true_df['commit_use'].sum()
        percent_commit_given_tool_use = (commit_use_and_tool_use_true / len(tool_use_true_df)) * 100
    else:
        percent_commit_given_tool_use = 0.0
    print(f"2. Percent of tool_use=True projects where commit_use is also True: {percent_commit_given_tool_use:.2f}%")

    sampled_and_not_tool_use = df[(df['sampled']) & (~df['tool_use'])]
    if not sampled_and_not_tool_use.empty:
        commit_use_in_this_group = sampled_and_not_tool_use['commit_use'].sum()
        percent_commit_given_sampled_not_tool = (commit_use_in_this_group / len(sampled_and_not_tool_use)) * 100
    else:
        percent_commit_given_sampled_not_tool = 0.0
    print(f"3. Percent of sampled=True and tool_use=False projects where commit_use is True: {percent_commit_given_sampled_not_tool:.2f}%")

    non_tool_users_total = (~df['tool_use']).sum()
    sampled_non_tool = df[(df['sampled']) & (~df['tool_use'])]
    commit_use_rate_in_sample = 0.0
    if not sampled_non_tool.empty:
        commit_use_rate_in_sample = sampled_non_tool['commit_use'].sum() / len(sampled_non_tool)

    extrapolated_commit_users_non_tool = non_tool_users_total * commit_use_rate_in_sample
    total_users = tool_use_true_count + extrapolated_commit_users_non_tool
    overall_user_percent = (total_users / total_projects) * 100
    print(f"4. Extrapolated overall % of users (tool_users + extrapolated commit-only from non-tool): {overall_user_percent:.2f}%")
    print(f"   - Total tool users: {tool_use_true_count}")
    print(f"   - Total non-tool users: {non_tool_users_total}")
    print(f"   - Extrapolated commit-only users from non-tool: {extrapolated_commit_users_non_tool:.2f}")
    print(f"   - Total users (tool + extrapolated commit): {total_users:.2f}")

    if 'ignored_tools' in df.columns:
        ignored_tools_count = df['ignored_tools'].sum()
        percent_ignored_tools = (ignored_tools_count / total_projects) * 100
        print(f"5. Percent of projects with ignored tools: {percent_ignored_tools:.2f}%")

        hidden_users_count = df[(~df['tool_use']) & (df['ignored_tools'])].shape[0]
        if total_projects > 0:
            percent_hidden_users = (hidden_users_count / total_projects) * 100
            print(f"6. Percent of projects with tool_use=False but ignored_tools=True (potential hidden users): {percent_hidden_users:.2f}%")

        if tool_use_true_count > 0:
            overlap_count = df[df['tool_use'] & df['ignored_tools']].shape[0]
            percent_overlap = (overlap_count / tool_use_true_count) * 100
            print(f"7. Percent of tool_use=True projects that also have ignored_tools=True: {percent_overlap:.2f}%")

        # Refined user calculation: count tool_use or ignored_tools as known users,
        # then extrapolate commit_use from the remainder.
        known_users_count = df[df['tool_use'] | df['ignored_tools']].shape[0]

        # Group for extrapolation: projects with no tool use and no ignored tools.
        extrapolation_group_total = df[(~df['tool_use']) & (~df['ignored_tools'])].shape[0]
        sampled_extrapolation_group = df[(df['sampled']) & (~df['tool_use']) & (~df['ignored_tools'])]

        commit_use_rate_in_sample = 0.0
        if not sampled_extrapolation_group.empty:
            commit_use_rate_in_sample = sampled_extrapolation_group['commit_use'].sum() / len(sampled_extrapolation_group)

        extrapolated_commit_users = extrapolation_group_total * commit_use_rate_in_sample

        total_users_refined = known_users_count + extrapolated_commit_users
        overall_user_percent_refined = (total_users_refined / total_projects) * 100 if total_projects > 0 else 0.0

        print(f"8. Refined extrapolated overall % of users (using ignored_tools): {overall_user_percent_refined:.2f}%")
        print(f"   - Known users (tool_use=True or ignored_tools=True): {known_users_count}")
        print(f"   - Extrapolated commit-only users from remaining projects: {extrapolated_commit_users:.2f}")
        print(f"   - Total refined users (known + extrapolated): {total_users_refined:.2f}")

        # Calculate projects with ignored tools but no tool or commit use
        no_tool_or_commit_use_with_ignored = df[
            (df['ignored_tools']) & (~df['tool_use']) & (~df['commit_use'])
        ].shape[0]
        if total_projects > 0:
            percent_no_tool_or_commit_use = (no_tool_or_commit_use_with_ignored / total_projects) * 100
            print(f"9. Percent of projects with ignored_tools=True, tool_use=False, and commit_use=False: {percent_no_tool_or_commit_use:.2f}%")


def compute_adoption_by_metric(df, metric):
    """
    Computes tool adoption rate across deciles of a given metric.
    """
    df = _prepare_and_filter_data(df, metrics=[metric], target='tool_use')
    df, _ = _calculate_deciles(df, metric)

    adoption_by_decile = df.groupby('range_label')['tool_use'].mean().reset_index()
    adoption_by_decile['tool_adoption_rate'] = adoption_by_decile['tool_use'] * 100

    print("\n" + "="*80)
    print(f"TOOL ADOPTION RATE BY {metric.upper()} DECILES (10 groups)")
    print("="*80)
    for _, row in adoption_by_decile.iterrows():
        print(f"Decile: [{row['range_label']}] → {row['tool_adoption_rate']:.2f}% ({row['tool_use']:.4f} ratio)")

    return adoption_by_decile


def plot_adoption_by_metric(data, metric):
    """
    Plots tool adoption rate from pre-computed decile data.
    """
    sns.set_style("whitegrid")
    fig, ax = plt.subplots(figsize=(14, 8))

    sns.barplot(data=data, x='range_label', y='tool_adoption_rate', palette="viridis", edgecolor='black', linewidth=1, ax=ax)

    ax.set_title(f'Tool Adoption Rate by {metric.replace("_", " ").title()} Deciles', fontsize=18, fontweight='bold')
    ax.set_xlabel(f'{metric.replace("_", " ").title()} Range', fontsize=14)
    ax.set_ylabel('Tool Adoption Rate (%)', fontsize=14)
    plt.xticks(rotation=45, ha='right', fontsize=12)

    for i, v in enumerate(data['tool_adoption_rate']):
        ax.text(i, v + 0.5, f"{v:.1f}%", ha='center', va='bottom', fontsize=12, fontweight='bold')

    plt.tight_layout()
    return fig


def compute_adoption_heatmap_data(df, metric_x, metric_y, target='tool_use', bins=10):
    """
    Computes the data needed for an adoption heatmap.
    """
    df = _prepare_and_filter_data(df, metrics=[metric_x, metric_y], target=target)

    x_edges = pd.qcut(df[metric_x], q=bins, duplicates='drop', retbins=True)[1]
    y_edges = pd.qcut(df[metric_y], q=bins, duplicates='drop', retbins=True)[1]

    x_range_labels = [f"{x_edges[i]:,.0f}–{x_edges[i+1]:,.0f}" for i in range(len(x_edges)-1)]
    y_range_labels = [f"{y_edges[i]:,.0f}–{y_edges[i+1]:,.0f}" for i in range(len(y_edges)-1)]

    df['x_decile'] = pd.cut(df[metric_x], bins=x_edges, include_lowest=True, labels=False) + 1
    df['y_decile'] = pd.cut(df[metric_y], bins=y_edges, include_lowest=True, labels=False) + 1

    heatmap_data = df.groupby(['x_decile', 'y_decile']).agg(adoption_rate=(target, 'mean'), count=(target, 'count')).reset_index()
    pivot_adoption = heatmap_data.pivot(index='y_decile', columns='x_decile', values='adoption_rate')
    pivot_count = heatmap_data.pivot(index='y_decile', columns='x_decile', values='count')

    return pivot_adoption, pivot_count, x_range_labels, y_range_labels, len(df)

def plot_adoption_heatmap(pivot_adoption, pivot_count, x_range_labels, y_range_labels, total_projects, metric_x, metric_y, figsize=(12, 10), cmap="plasma"):
    """
    Creates a clean heatmap of tool adoption rate from pre-computed data.
    """
    fig, ax = plt.subplots(figsize=figsize)
    sns.heatmap(pivot_adoption, annot=pivot_count, fmt='f', cmap=cmap, cbar_kws={'label': 'Tool Adoption Rate', 'shrink': 0.8}, square=True, ax=ax, annot_kws={"size": 9, "color": "white", "fontweight": "bold"})
    ax.set_xticks(np.arange(len(x_range_labels)) + 0.5)
    ax.set_yticks(np.arange(len(y_range_labels)) + 0.5)
    ax.set_xticklabels(x_range_labels, rotation=45, ha='right', fontsize=9)
    ax.set_yticklabels(y_range_labels, rotation=0, fontsize=9)
    ax.set_xlabel(f'{metric_x.replace("_", " ").title()}', fontsize=12)
    ax.set_ylabel(f'{metric_y.replace("_", " ").title()}', fontsize=12)
    ax.set_title(f'Tool Adoption Rate by {metric_x.replace("_", " ").title()} and {metric_y.replace("_", " ").title()} Deciles\n(Total projects: {total_projects:,})', fontsize=16, fontweight='bold', pad=20)
    plt.tight_layout()
    return fig

def compute_metric_distribution_data(df, decile_metric, value_metric, filter_dict: dict | None = None):
    """
    Prepares data for plotting metric distribution by deciles.
    """
    df = _prepare_and_filter_data(df, metrics=[decile_metric, value_metric], filter_dict=filter_dict)
    df, range_labels = _calculate_deciles(df, decile_metric)

    print("\n" + "="*80)
    print(f"{value_metric.replace('_', ' ').title()} Distribution by {decile_metric.replace('_', ' ').title()} Deciles")
    print("="*80)
    summary_stats = df.groupby('range_label')[value_metric].agg(['count', 'mean', 'median', 'std']).reindex(range_labels)
    print(summary_stats)

    return df, range_labels

def plot_metric_distribution(data, range_labels, decile_metric, value_metric, show_outliers=False):
    """
    Creates violin plots from pre-computed distribution data, with an option to show outliers.
    """
    sns.set_style("whitegrid")
    fig, ax = plt.subplots(figsize=(16, 8))

    sns.violinplot(data=data, x='range_label', y=value_metric, hue='range_label', order=range_labels, palette="plasma", inner="box", linewidth=1.5, cut=0, ax=ax, inner_kws=dict(box_width=8, whis_width=2, color="darkgray"), legend=False)

    if show_outliers:
        outlier_data = []
        for label in range_labels:
            subset = data[data['range_label'] == label]
            if not subset.empty:
                q1, q3 = subset[value_metric].quantile(0.25), subset[value_metric].quantile(0.75)
                upper_bound = q3 + 1.5 * (q3 - q1)
                outliers = subset[subset[value_metric] > upper_bound]
                if not outliers.empty:
                    outlier_data.append(outliers)

        if outlier_data:
            outlier_df = pd.concat(outlier_data)
            sns.stripplot(data=outlier_df, x='range_label', y=value_metric, order=range_labels, color='red', edgecolor='black', linewidth=0, s=8, alpha=0.5, jitter=True, ax=ax)

    if "ratio" in value_metric:
        ax.set_ylim(-5, 105)
        ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))

    title_suffix = " (with Outliers)" if show_outliers else ""
    ax.set_title(f'{value_metric.replace("_", " ").title()} Distribution by {decile_metric.replace("_", " ").title()} Deciles{title_suffix}', fontsize=18, fontweight='bold')
    ax.set_xlabel(f'{decile_metric.replace("_", " ").title()} Range', fontsize=14)
    ax.set_ylabel(value_metric.replace("_", " ").title(), fontsize=14)
    plt.xticks(rotation=45, ha='right', fontsize=11)
    plt.yticks(fontsize=12)
    plt.tight_layout()
    return fig


def plot_metric_chart(data, range_labels, decile_metric, value_metric):
    """
    Creates a stacked bar chart of metric distribution by deciles using custom bins.
    """
    sns.set_style("whitegrid")
    fig, ax = plt.subplots(figsize=(16, 8))

    # Define the custom bins and labels
    bins = [-1, 1, 5, 20, 50, 101]
    bin_labels = ['0-1%', '1-5%', '5-20%', '20-50%', '50-100%']
    data['distribution_bin'] = pd.cut(data[value_metric], bins=bins, labels=bin_labels, right=True)

    # Calculate the percentage of projects in each bin for each decile
    chart_data = data.groupby(['range_label', 'distribution_bin'], observed=False).size().unstack(fill_value=0)
    chart_data_percent = chart_data.apply(lambda x: 100 * x / x.sum() if x.sum() > 0 else x, axis=1)

    # Plot the stacked bar chart
    chart_data_percent.plot(kind='bar', stacked=True, ax=ax, colormap='viridis', width=0.8)

    ax.set_title(f'{value_metric.replace("_", " ").title()} Distribution by {decile_metric.replace("_", " ").title()} Deciles', fontsize=18, fontweight='bold')
    ax.set_xlabel(f'{decile_metric.replace("_", " ").title()} Range', fontsize=14)
    ax.set_ylabel('Percentage of Projects (%)', fontsize=14)
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))
    plt.xticks(rotation=45, ha='right', fontsize=11)
    plt.yticks(fontsize=12)
    ax.legend(title=f'{value_metric.replace("_", " ").title()} Bins', bbox_to_anchor=(1.02, 1), loc='upper left')

    plt.tight_layout()
    return fig


def compute_comparison_distribution_data(df, decile_metric, value_metric1, value_metric2, filter_dict: dict | None = None):
    """
    Prepares 'melted' data for plotting a side-by-side comparison of two metric distributions.
    """
    df = _prepare_and_filter_data(df, metrics=[decile_metric, value_metric1, value_metric2], filter_dict=filter_dict)
    df, range_labels = _calculate_deciles(df, decile_metric)

    melted_df = df.melt(id_vars=['range_label'], value_vars=[value_metric1, value_metric2], var_name='Ratio Type', value_name='Ratio Value')
    melted_df['Ratio Type'] = melted_df['Ratio Type'].str.replace('_', ' ').str.title()

    return melted_df, range_labels

def plot_comparison_distribution(data, range_labels, decile_metric, value_metric1, value_metric2):
    """
    Creates split violin plots to compare two distributions side-by-side.
    """
    sns.set_style("whitegrid")
    fig, ax = plt.subplots(figsize=(16, 8))

    sns.violinplot(data=data, x='range_label', y='Ratio Value', hue='Ratio Type', order=range_labels, split=True, palette="plasma", inner="quartile", linewidth=1.5, cut=0, ax=ax, inner_kws=dict(linewidth=2,color="white", alpha=0.8))

    ax.set_ylim(-5, 105)
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))
    title1 = value_metric1.replace("_", " ").title()
    title2 = value_metric2.replace("_", " ").title()
    ax.set_title(f'{title1} vs. {title2} by {decile_metric.replace("_", " ").title()} Deciles', fontsize=18, fontweight='bold')
    ax.set_xlabel(f'{decile_metric.replace("_", " ").title()} Range', fontsize=14)
    ax.set_ylabel('Adoption Ratio', fontsize=14)
    plt.xticks(rotation=45, ha='right', fontsize=11)
    plt.yticks(fontsize=12)
    ax.legend(title='Ratio Type')
    plt.tight_layout()
    return fig


def plot_comparison_bar_chart(data, range_labels, decile_metric, value_metric1, value_metric2):
    """
    Creates a grouped, stacked bar chart to compare the distribution of two metrics side-by-side.
    """
    sns.set_style("whitegrid")
    fig, ax = plt.subplots(figsize=(16, 8))

    # Define the custom bins and labels for the distribution
    bins = [-1, 1, 5, 20, 50, 101]
    bin_labels = ['0-1%', '1-5%', '5-20%', '20-50%', '50-100%']
    data['distribution_bin'] = pd.cut(data['Ratio Value'], bins=bins, labels=bin_labels, right=True)

    # Calculate the percentage of projects in each bin for each group
    counts = data.groupby(['range_label', 'Ratio Type', 'distribution_bin'], observed=False).size()
    totals = data.groupby(['range_label', 'Ratio Type'], observed=False).size()
    # Avoid division by zero if a group is empty
    with np.errstate(divide='ignore', invalid='ignore'):
        percentages = (100 * counts / totals)
    percentages = percentages.unstack(level='distribution_bin', fill_value=0).fillna(0)
    percentages = percentages.reindex(columns=bin_labels, fill_value=0)


    # Prepare for plotting
    ratio_counts = data.groupby('Ratio Type').size()
    ratio_types = sorted(ratio_counts.index)
    x = np.arange(len(range_labels))
    n_groups = len(ratio_types)
    total_width = 0.8
    bar_width = total_width / n_groups
    colors = plt.cm.viridis(np.linspace(0, 1, len(bin_labels)))

    # Loop over each ratio type to create a group of bars
    for i, ratio_type in enumerate(ratio_types):
        x_pos = x - total_width/2 + i*bar_width + bar_width/2
        
        # Filter data for the current ratio type and ensure it's ordered correctly
        subset = percentages.xs(ratio_type, level='Ratio Type').reindex(range_labels, fill_value=0)
        
        bottom = np.zeros(len(range_labels))
        # Loop over each distribution bin to stack them
        for j, bin_label in enumerate(bin_labels):
            values = subset[bin_label].values
            ax.bar(x_pos, values, width=bar_width, bottom=bottom, color=colors[j], label=bin_label if i == 0 else "")
            bottom += values

    # Set titles and labels
    title1 = value_metric1.replace("_", " ").title()
    title2 = value_metric2.replace("_", " ").title()
    ax.set_title(f'Distribution of {title1} vs. {title2} by {decile_metric.replace("_", " ").title()} Deciles', fontsize=18, fontweight='bold')
    ax.set_xlabel(f'{decile_metric.replace("_", " ").title()} Range', fontsize=14)
    ax.set_ylabel('Percentage of Projects (%)', fontsize=14)
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))
    ax.set_xticks(x)
    ax.set_xticklabels(range_labels, rotation=45, ha='right', fontsize=11)
    plt.yticks(fontsize=12)

    # Create a custom legend for both ratio types and distribution bins
    from matplotlib.patches import Patch
    
    # Legend for colors (distribution bins)
    color_legend_handles = [Patch(facecolor=color, label=label) for color, label in zip(colors, bin_labels)]
    legend1 = ax.legend(handles=color_legend_handles, title='Ratio Bins', bbox_to_anchor=(1.02, 1), loc='upper left')
    ax.add_artist(legend1)

    # Legend for bar groups (ratio types)
    group_legend_labels = [f"{ratio_type} (n={ratio_counts[ratio_type]})" for ratio_type in ratio_types]
    group_legend_handles = [Patch(facecolor='gray', label=label) for label in group_legend_labels]
    ax.legend(handles=group_legend_handles, title='Ratio Type', bbox_to_anchor=(1.02, 0), loc='lower left')


    plt.tight_layout(rect=[0, 0, 0.85, 1]) # Adjust layout to make space for legends
    return fig


def generate_visualization_report(figures: list[Figure], output_path: Path):
    """
    Generates a multi-page PDF report with one matplotlib Figure per page.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(figures, list) or not all(isinstance(fig, plt.Figure) for fig in figures):
        raise TypeError("figures must be a list of matplotlib Figure objects.")
    if not figures:
        raise ValueError("No figures provided. Cannot generate empty report.")

    print(f"📊 Generating PDF report with {len(figures)} visualizations...")
    with PdfPages(output_path) as pdf:
        for i, fig in enumerate(figures):
            print(f"🖼️  Adding page {i+1}...")
            pdf.savefig(fig, bbox_inches='tight', dpi=300)
            plt.close(fig)
    print(f"✅ Multi-page report saved as: {output_path}")

    try:
        if platform.system() == "Darwin":
            os.system(f"open '{output_path}'")
        elif platform.system() == "Windows":
            os.startfile(output_path)
        elif platform.system() == "Linux":
            os.system(f"xdg-open '{output_path}'")
        print("🔓 PDF opened automatically.")
    except Exception:
        print(f"📄 Could not open PDF automatically. You can open it at: {output_path}")

def all_metric_report(df, path: Path, name: str):
    metrics_to_plot = ['code_lines', 'age_years', 'contributors', 'commits', 'total_issues', 'total_pull_requests']
    heatmap_pairs = [('code_lines', 'age_years'), ('total_pull_requests', 'contributors'), ('code_lines', 'commits'), ('code_lines', 'contributors'), ('age_years', 'commits'), ('age_years', 'total_pull_requests'), ('total_pull_requests', 'commits'), ('total_issues', 'total_pull_requests')]
    ratio_metrics = ["adoption_ratio", "recent_ratio"]

    figs_adoption = [plot_adoption_by_metric(compute_adoption_by_metric(df, m), m) for m in metrics_to_plot]

    figs_heatmaps = [plot_adoption_heatmap(*compute_adoption_heatmap_data(df, m1, m2), metric_x=m1, metric_y=m2) for m1, m2 in heatmap_pairs]

    figs_dist = [plot_metric_distribution(*compute_metric_distribution_data(df, m, ratio, filter_dict={'commit_use': True}), decile_metric=m, value_metric=ratio, show_outliers=True) for m in metrics_to_plot for ratio in ratio_metrics]

    figs_dist_chart = [plot_metric_chart(*compute_metric_distribution_data(df, m, ratio, filter_dict={'commit_use': True}), decile_metric=m, value_metric=ratio) for m in metrics_to_plot for ratio in ratio_metrics]

    filter_dicts = [{'commit_use': True, 'recent_ai_commits': {'min': x}} for x in [10]] #[0, 5, 10, 20]]

    figs_comp = [plot_comparison_distribution(*compute_comparison_distribution_data(df, m, 'adoption_ratio', 'recent_ratio', filter_dict=fd), decile_metric=m, value_metric1='adoption_ratio', value_metric2='recent_ratio') for m in metrics_to_plot for fd in filter_dicts ]

    figs_comp_bar = [plot_comparison_bar_chart(*compute_comparison_distribution_data(df, m, 'adoption_ratio', 'recent_ratio', filter_dict=fd), decile_metric=m, value_metric1='adoption_ratio', value_metric2='recent_ratio') for m in metrics_to_plot for fd in filter_dicts ]

    all_figs = figs_adoption + figs_dist + figs_dist_chart + figs_heatmaps + figs_comp + figs_comp_bar
    generate_visualization_report(all_figs, path / name)



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the data visualization report")
    parser.add_argument("input", help="CSV file or dir containing overall metrics of projects to analyse")
    parser.add_argument("--metric-file", default="../data/projects-29-08.csv", help="Path where project metrics are, if needed")
    args = parser.parse_args()

    path = Path(args.input)
    metrics_path = Path(args.metric_file)

    if path.is_file():
        dir_path = path.parent
        report_path = dir_path / "metrics_report.csv"
        print(f"Loading from {path} and {metrics_path}, merging to {report_path}...")
        df = merge_dataframes_by_github_url(metrics_path, path)
        df.to_csv(report_path, index=False)
    else:
        dir_path = path
        report_path = dir_path / "metrics_report.csv"
        print(f"Loading metrics from {report_path}...")
        df = pd.read_csv(report_path)
    all_metric_report(df, dir_path, 'reports/adoption_report.pdf')
    df_copy = df.copy()
    df_copy['tool_use'] = df_copy['tool_use'] | df_copy['ignored_tools']
    all_metric_report(df_copy, dir_path, 'reports/adoption_report_ignored_tools.pdf')
    print_basic_report(df)
