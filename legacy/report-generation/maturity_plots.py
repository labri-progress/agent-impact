import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
from matplotlib.patches import Patch
from scipy.stats import mannwhitneyu

from plotting_utils import (
    create_bar_plot,
    create_boxplot,
    create_split_violin_plot_wrapper,
    create_stacked_bar_plot,
    create_subplot_grid,
    apply_categorical_order,
    create_split_violin_plot,
    add_stats_annotation,
    get_color_for_significance,
    adjust_color_by_effect_size,
    cliffs_delta
)

def create_adoption_by_maturity_plot_rg(data: pd.DataFrame):
    df = data
    """Report-generation version: Plot AI tool adoption percentage by project maturity level."""
    maturity_order = ["Experimental", "Rising Star", "Developing", "Established", "Mature", "Veteran"]
    df = apply_categorical_order(df, 'repository_maturity_level', maturity_order)

    adoption_by_maturity = df.groupby('repository_maturity_level')['uses_any_tool'].mean().mul(100).reindex(maturity_order)
    adoption_by_maturity_df = adoption_by_maturity.reset_index(name='Adoption Percentage (%)')

    fig = create_bar_plot(
        data=adoption_by_maturity_df,
        x='repository_maturity_level',
        y='Adoption Percentage (%)',
        title='AI Tool Adoption Percentage by Project Maturity Level',
        xlabel='Project Maturity Level',
        ylabel='Adoption Percentage (%)',
        y_lim=(0, 100),
        palette='viridis'
    )
    return fig

def create_contributors_by_maturity_plot_rg(data: pd.DataFrame):
    df = data
    """Report-generation version: Plot distribution of contributors by project maturity level."""
    maturity_order = ["Experimental", "Rising Star", "Developing", "Established", "Mature", "Veteran"]
    df = apply_categorical_order(df, 'repository_maturity_level', maturity_order)

    fig = create_boxplot(
        data=df,
        x='repository_maturity_level',
        y='contributors',
        title='Distribution of Contributors by Project Maturity',
        xlabel='Project Maturity Level',
        ylabel='Number of Contributors (log scale)',
        y_scale='log',
        palette='pastel'
    )
    return fig

def create_adoption_breakdown_by_maturity_plot_rg(data: pd.DataFrame, adoption_level_column: str):
    """Report-generation version: Plot AI adoption level breakdown by project maturity."""
    df = data
    maturity_order = ["Experimental", "Rising Star", "Developing", "Established", "Mature", "Veteran"]

    if adoption_level_column == 'post_adoption_level_name':
        adoption_order = [
            "No Post-Adoption Commits",
            "Experimental Post-Adoption",
            "Limited Post-Adoption Use",
            "Consistent Post-Adoption Use",
            "Pervasive Post-Adoption Use"
        ]
        title_suffix = " (Commit-Based)"
        legend_title = "Commit-Based AI Adoption Level"
    elif adoption_level_column == 'file_adoption_level_name':
        adoption_order = [
            "No Configuration",
            "Superficial Config",
            "Static Config",
            "Managed Config",
            "Highly Managed Config"
        ]
        title_suffix = " (File-Based)"
        legend_title = "File-Based AI Adoption Level"
    else:
        print(f"Skipping adoption breakdown plot: Unknown adoption level column '{adoption_level_column}'.")
        return False

    if adoption_level_column not in data.columns:
        print(f"Skipping adoption breakdown plot: Missing required column '{adoption_level_column}'.")
        return False

    df = apply_categorical_order(df, 'repository_maturity_level', maturity_order)
    df = apply_categorical_order(df, adoption_level_column, adoption_order)

    cross_tab = pd.crosstab(
        index=df['repository_maturity_level'],
        columns=df[adoption_level_column],
        normalize='index'
    ).mul(100)
    cross_tab = cross_tab.reindex(columns=adoption_order, fill_value=0)

    fig = create_stacked_bar_plot(
        data=cross_tab,
        index='repository_maturity_level',
        columns=adoption_order,
        title=f'Breakdown of AI Adoption Levels by Project Maturity{title_suffix}',
        xlabel='Project Maturity Level',
        ylabel='Percentage of Projects (%)',
        legend_title=legend_title,
        colormap='viridis'
    )
    return fig

def create_adopter_comparison_by_maturity_plots_rg(data: pd.DataFrame, maturity: str):
    """Report-generation version: Create grouped split violin plots comparing adopters vs non-adopters across metrics for each maturity level."""
    df = data
    maturity_order = [maturity]

    metric_groups = [
        {
            'title': 'Community Engagement Metrics',
            'metrics': ['contributors', 'total_pull_requests', 'total_issues'],
            'labels': ['Contributors', 'Pull Requests', 'Issues'],
            'log_scale': [True, True, True]
        },
        {
            'title': 'Development Activity Metrics',
            'metrics': ['age_years', 'commits', 'code_lines'],
            'labels': ['Age (Years)', 'Commits', 'Lines of Code'],
            'log_scale': [False, True, True]
        },
        {
            'title': 'Repository Structure Metrics',
            'metrics': ['branches', 'releases', 'forks'],
            'labels': ['Branches', 'Releases', 'Forks'],
            'log_scale': [True, True, True]
        },
        {
            'title': 'Popularity Metrics',
            'metrics': ['watchers', 'stargazers'],
            'labels': ['Watchers', 'Stargazers'],
            'log_scale': [True, True]
        }
    ]

    required_cols = ['repository_maturity_level', 'uses_any_tool']
    all_metrics = []
    for group in metric_groups:
        all_metrics.extend(group['metrics'])
    required_cols.extend(all_metrics)

    missing_cols = [col for col in required_cols if col not in df.columns]
    if missing_cols:
        print(f"Skipping adopter comparison plots due to missing columns: {missing_cols}")
        return False

    df_filtered = df[df['repository_maturity_level'].isin(maturity_order)].copy()

    if df_filtered.empty:
        print("Skipping adopter comparison plots: No data with valid maturity levels.")
        return False

    maturity_data = df_filtered[df_filtered['repository_maturity_level'] == maturity].copy()

    if maturity_data.empty:
        print(f"Skipping plots for {maturity}: No data available.")
        return False

    adopter_counts = maturity_data['uses_any_tool'].value_counts()
    if len(adopter_counts) < 2:
        print(f"Skipping plots for {maturity}: Need both adopters and non-adopters.")
        return False

    generated_figures = []

    for group_def in metric_groups:
        group_metrics = group_def['metrics']
        group_labels = group_def['labels']
        group_log_scale = group_def['log_scale']

        # Filter out metrics that are not in the dataframe
        available_metrics_in_group = []
        for metric, label, use_log in zip(group_metrics, group_labels, group_log_scale):
            if metric in maturity_data.columns:
                available_metrics_in_group.append((metric, label, use_log))

        if not available_metrics_in_group:
            print(f"Skipping group '{group_def['title']}' for {maturity}: No available metrics.")
            continue

        n_plots_in_group = len(available_metrics_in_group)
        n_cols_in_group = 2 # You can adjust this if needed
        n_rows_in_group = (n_plots_in_group + n_cols_in_group - 1) // n_cols_in_group

        fig, axes = plt.subplots(n_rows_in_group, n_cols_in_group,
                                 figsize=(n_cols_in_group * 8, n_rows_in_group * 6), # Adjust figure size per group
                                 squeeze=False) # Ensure axes is always 2D
        axes = axes.flatten()

        for i, (metric, label, use_log) in enumerate(available_metrics_in_group):
            ax = axes[i]

            adopters_raw = maturity_data[maturity_data['uses_any_tool'] == True][metric].dropna()
            non_adopters_raw = maturity_data[maturity_data['uses_any_tool'] == False][metric].dropna()

            if adopters_raw.empty and non_adopters_raw.empty:
                ax.set_title(f'{label} (No Data)')
                ax.set_visible(False) # Hide empty subplot
                continue

            plot_df_metric = pd.DataFrame({
                'value': pd.concat([adopters_raw, non_adopters_raw]),
                'Adopter Status': ['Adopter'] * len(adopters_raw) + ['Non-Adopter'] * len(non_adopters_raw)
            })

            x_category_name = 'Comparison'
            plot_df_metric['x_category'] = x_category_name

            create_split_violin_plot(
                data=plot_df_metric,
                x='x_category',
                y='value',
                split_col='Adopter Status',
                subset1_name='Adopter',
                subset2_name='Non-Adopter',
                title=f'{label}',
                xlabel='',
                ylabel=f'{label} (' + ('log₁₀ + 1)' if use_log else 'linear') + ')',
                y_scale='log' if use_log else 'linear',
                x_tick_rotation=0,
                ax=ax
            )
            # Remove x-axis label for all but the bottom row plots
            if i < (n_rows_in_group - 1) * n_cols_in_group:
                ax.set_xlabel('')
            # Remove y-axis label for all but the leftmost column plots
            if i % n_cols_in_group != 0:
                ax.set_ylabel('')


        # Hide unused subplots in the current group figure
        for i in range(n_plots_in_group, len(axes)):
            fig.delaxes(axes[i])

        fig.suptitle(f'Adopters vs Non-Adopters Comparison: {maturity} Projects - {group_def['title']}', fontsize=16, y=1.02)
        fig.tight_layout(rect=[0, 0, 1, 0.98]) # Adjust layout for suptitle

        # Add a single legend for significance and effect size to the group figure
        legend_elements = [
            Patch(facecolor=get_color_for_significance(0.1), alpha=0.7, label='p >= 0.05 (ns)'),
            Patch(facecolor=get_color_for_significance(0.04), alpha=0.7, label='p < 0.05 (*)'),
            Patch(facecolor=get_color_for_significance(0.005), alpha=0.7, label='p < 0.01 (**)'),
            Patch(facecolor=get_color_for_significance(0.0005), alpha=0.7, label='p < 0.001 (***)'),
            Patch(facecolor=get_color_for_significance(0.00005), alpha=0.7, label='p < 0.0001 (****)'),
            Patch(facecolor='white', edgecolor='black', label='Darker side = Higher values')
        ]
        fig.legend(handles=legend_elements, loc='upper right', bbox_to_anchor=(0.98, 0.95), title='Statistical Significance & Effect Size')

        generated_figures.append(fig)

    return generated_figures
