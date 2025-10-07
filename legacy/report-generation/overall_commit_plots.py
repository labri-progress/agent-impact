import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np

from plotting_utils import (
    create_bar_plot,
    create_boxplot,
    create_stacked_bar_plot,
    create_subplot_grid,
    apply_categorical_order
)

def create_ai_commit_ratio_distribution_plot_rg(df: pd.DataFrame):
    """
    Report-generation version: Plots the distribution of AI commit ratio across different adoption levels.
    """
    level_order = [
        "No Post-Adoption Commits", "Experimental Post-Adoption",
        "Limited Post-Adoption Use", "Consistent Post-Adoption Use",
        "Pervasive Post-Adoption Use"
    ]
    df = apply_categorical_order(df, 'post_adoption_level_name', level_order)

    fig = create_boxplot(
        data=df,
        x='post_adoption_level_name',
        y='AI_commit_ratio',
        title='Distribution of AI Commit Ratio by Adoption Level',
        xlabel='Post-Adoption Level',
        ylabel='AI Commit Ratio',
        palette='viridis',
        showfliers=False
    )
    return fig

def create_average_commit_volume_plot_rg(df: pd.DataFrame):
    """
    Report-generation version: Plots a stacked bar chart of average human vs. AI commit counts per adoption level.
    """
    commit_vols = df.groupby('post_adoption_level_name')[['human_commit_count', 'AI_commit_count']].mean()

    level_order = [
        "No Post-Adoption Commits", "Experimental Post-Adoption",
        "Limited Post-Adoption Use", "Consistent Post-Adoption Use",
        "Pervasive Post-Adoption Use"
    ]
    commit_vols = commit_vols.reindex(level_order)

    fig = create_stacked_bar_plot(
        data=commit_vols,
        index=commit_vols.index.name,
        columns=['human_commit_count', 'AI_commit_count'],
        title='Average Commit Volume by Author Type and Adoption Level',
        xlabel='Post-Adoption Level',
        ylabel='Average Number of Commits',
        colormap=sns.color_palette("coolwarm", 2),
        y_lim=None # Allow y-axis to scale automatically
    )
    return fig

def create_ai_vs_human_contribution_ratio_plot_rg(df: pd.DataFrame, metric: str, title_metric: str):
    """
    Report-generation version: Plots a grouped bar chart comparing the percentage of a given metric by AI vs. Humans.
    """
    human_col = f'human_{metric}'
    ai_col = f'AI_{metric}'
    total_col = f'total_{metric}'

    if not all(col in df.columns for col in [human_col, ai_col, total_col]):
        print(f"Skipping '{title_metric}' plot due to missing one or more required columns: {human_col}, {ai_col}, {total_col}")
        return False

    df_plot = df.copy()
    df_plot = df_plot[df_plot[total_col] > 0]

    if df_plot.empty:
        print(f"Skipping '{title_metric}' plot as there is no data to show after filtering.")
        return False

    df_plot['human_ratio'] = df_plot[human_col] / df_plot[total_col]
    df_plot['ai_ratio'] = df_plot[ai_col] / df_plot[total_col]

    ratios = df_plot.groupby('post_adoption_level_name')[['human_ratio', 'ai_ratio']].mean()

    level_order = [
        "No Post-Adoption Commits", "Experimental Post-Adoption",
        "Limited Post-Adoption Use", "Consistent Post-Adoption Use",
        "Pervasive Post-Adoption Use"
    ]
    ratios = ratios.reindex(level_order)

    fig = create_bar_plot(
        data=ratios.reset_index().melt(id_vars='post_adoption_level_name', var_name='Author Type', value_name='Average Percentage'),
        x='post_adoption_level_name',
        y='Average Percentage',
        hue='Author Type',
        title=f'Percentage of {title_metric} by AI vs. Human Authors',
        xlabel='Post-Adoption Level',
        ylabel=f'Average Percentage of {title_metric}',
        palette={'human_ratio': 'skyblue', 'ai_ratio': 'coral'},
        legend_title='Author Type'
    )
    return fig

def create_contribution_by_file_type_plot_rg(df: pd.DataFrame, metric_suffix: str, title_metric: str):
    """
    Report-generation version: Creates a grid of plots, one for each file type, showing the percentage of a metric by AI vs. Human authors.
    """
    file_types_to_plot = ['source_code', 'documentation', 'configuration', 'build']

    level_order = [
        "No Post-Adoption Commits", "Experimental Post-Adoption",
        "Limited Post-Adoption Use", "Consistent Post-Adoption Use",
        "Pervasive Post-Adoption Use"
    ]

    plot_configs = []
    for ftype in file_types_to_plot:
        df_plot = df.copy()
        ai_col = f'AI_{ftype}_{metric_suffix}'
        human_col = f'human_{ftype}_{metric_suffix}'

        if ai_col not in df_plot.columns or human_col not in df_plot.columns:
            plot_configs.append({
                'title': f'{ftype.replace("_", " ").title()}',
                'x': [], 'y': [], # Empty data to show 'Missing data'
                'plot_kwargs': {'ax': None} # Indicate no plot for this config
            })
            continue

        total_col = f'total_{ftype}_{metric_suffix}'
        df_plot[total_col] = df_plot[ai_col] + df_plot[human_col]

        df_plot_filtered = df_plot[df_plot[total_col] > 0].copy()

        if df_plot_filtered.empty:
            plot_configs.append({
                'title': f'{ftype.replace("_", " ").title()}',
                'x': [], 'y': [], # Empty data to show 'No contribution data'
                'plot_kwargs': {'ax': None} # Indicate no plot for this config
            })
            continue

        df_plot_filtered['ai_ratio'] = df_plot_filtered[ai_col] / df_plot_filtered[total_col]
        df_plot_filtered['human_ratio'] = df_plot_filtered[human_col] / df_plot_filtered[total_col]

        ratios = df_plot_filtered.groupby('post_adoption_level_name')[['human_ratio', 'ai_ratio']].mean()
        ratios = ratios.reindex(level_order)

        plot_configs.append({
            'title': f'Contribution to {ftype.replace("_", " ").title()}',
            'x': 'post_adoption_level_name',
            'y': 'Average Percentage',
            'hue': 'Author Type',
            'xlabel': '',
            'ylabel': f'Average Percentage of {title_metric}',
            'x_tick_rotation': 45,
            'data': ratios.reset_index().melt(id_vars='post_adoption_level_name', var_name='Author Type', value_name='Average Percentage'),
            'plot_kwargs': {'palette': {'human_ratio': 'skyblue', 'ai_ratio': 'coral'}, 'legend': False},
            'data_filter': None # Filter already applied
        })

    fig = create_subplot_grid(
        df=pd.DataFrame(), # Pass an empty df, as data is prepared per subplot
        plot_func=sns.barplot, # Use seaborn's barplot directly
        plot_configs=plot_configs,
        n_cols=2,
        fig_size_per_plot=(7, 6),
        suptitle=f'Percentage of {title_metric} by AI vs. Human Authors by File Type',
        suptitle_y=0.95,
        shared_y=True,
        legend_loc='upper right',
        legend_title='Author Type'
    )
    return fig

def create_metric_distribution_plot_rg(df: pd.DataFrame, file_type: str, title_metric: str):
    """
    Report-generation version: Generates box plots for a given file type and metric, comparing AI and Human contributions.
    """
    ai_col = f'AI_{file_type}_{metric_suffix}'
    human_col = f'human_{file_type}_{metric_suffix}'

    if not all(col in df.columns for col in [ai_col, human_col]):
        print(f"Skipping '{title_metric}' distribution plot for '{file_type}' due to missing one or more required columns.")
        return False

    df_plot = df[['post_adoption_level_name', ai_col, human_col]].copy()
    df_plot = df_plot.melt(id_vars='post_adoption_level_name', var_name='Author Type', value_name=title_metric)
    df_plot['Author Type'] = df_plot['Author Type'].apply(lambda x: 'AI' if 'AI_' in x else 'Human')

    level_order = [
        "No Post-Adoption Commits", "Experimental Post-Adoption",
        "Limited Post-Adoption Use", "Consistent Post-Adoption Use",
        "Pervasive Post-Adoption Use"
    ]
    df_plot = apply_categorical_order(df_plot, 'post_adoption_level_name', level_order)

    fig = create_boxplot(
        data=df_plot,
        x='post_adoption_level_name',
        y=title_metric,
        hue='Author Type',
        title=f'Distribution of {file_type.replace("_", " ").title()} {title_metric}',
        xlabel='Adoption Level',
        ylabel=f'{title_metric} (Log Scale)',
        y_scale='log',
        palette={'AI': 'coral', 'Human': 'skyblue'},
        showfliers=False
    )
    return fig

def create_human_authors_using_ai_ratio_plot_rg(df: pd.DataFrame):
    """
    Report-generation version: Plots the distribution of the ratio of human authors using AI.
    """
    level_order = [
        "No Post-Adoption Commits", "Experimental Post-Adoption",
        "Limited Post-Adoption Use", "Consistent Post-Adoption Use",
        "Pervasive Post-Adoption Use"
    ]
    df = apply_categorical_order(df, 'post_adoption_level_name', level_order)

    fig = create_boxplot(
        data=df,
        x='post_adoption_level_name',
        y='human_authors_using_ai_ratio',
        title='Ratio of Human Authors Using AI by Adoption Level',
        xlabel='Post-Adoption Level',
        ylabel='Ratio of Human Authors Using AI',
        palette='coolwarm',
        showfliers=False
    )
    return fig

def create_ai_vs_human_contribution_ratio_boxplot_rg(df: pd.DataFrame, metric: str, title_metric: str):
    """
    Report-generation version: Plots a boxplot comparing the distribution of a given metric by AI vs. Humans.
    """
    human_col = f'human_{metric}'
    ai_col = f'AI_{metric}'
    total_col = f'total_{metric}'

    if not all(col in df.columns for col in [human_col, ai_col, total_col]):
        print(f"Skipping '{title_metric}' boxplot due to missing one or more required columns: {human_col}, {ai_col}, {total_col}")
        return False

    df_plot = df.copy()
    df_plot = df_plot[df_plot[total_col] > 0]

    if df_plot.empty:
        print(f"Skipping '{title_metric}' boxplot as there is no data to show after filtering.")
        return False

    df_plot['Human'] = df_plot[human_col] / df_plot[total_col]
    df_plot['AI'] = df_plot[ai_col] / df_plot[total_col]

    melted_df = df_plot.melt(
        id_vars=['post_adoption_level_name'],
        value_vars=['Human', 'AI'],
        var_name='Author Type',
        value_name='Contribution Ratio'
    )

    level_order = [
        "No Post-Adoption Commits", "Experimental Post-Adoption",
        "Limited Post-Adoption Use", "Consistent Post-Adoption Use",
        "Pervasive Post-Adoption Use"
    ]
    melted_df = apply_categorical_order(melted_df, 'post_adoption_level_name', level_order)

    fig = create_boxplot(
        data=melted_df,
        x='post_adoption_level_name',
        y='Contribution Ratio',
        hue='Author Type',
        title=f'Distribution of {title_metric} Ratio by AI vs. Human Authors',
        xlabel='Post-Adoption Level',
        ylabel=f'Contribution Ratio of {title_metric}',
        palette={'AI': 'coral', 'Human': 'skyblue'},
        showfliers=False
    )
    return fig

def create_contribution_by_file_type_boxplot_rg(df: pd.DataFrame, metric_suffix: str, title_metric: str):
    """
    Report-generation version: Creates a grid of boxplots, one for each file type, showing the distribution of a metric by AI vs. Human authors.
    """
    file_types_to_plot = ['source_code', 'documentation', 'configuration', 'build']

    level_order = [
        "No Post-Adoption Commits", "Experimental Post-Adoption",
        "Limited Post-Adoption Use", "Consistent Post-Adoption Use",
        "Pervasive Post-Adoption Use"
    ]

    all_ai_cols = [f'AI_{ftype}_{metric_suffix}' for ftype in file_types_to_plot if f'AI_{ftype}_{metric_suffix}' in df.columns]
    all_human_cols = [f'human_{ftype}_{metric_suffix}' for ftype in file_types_to_plot if f'human_{ftype}_{metric_suffix}' in df.columns]

    df[f'AI_total_{metric_suffix}'] = df[all_ai_cols].sum(axis=1)
    df[f'human_total_{metric_suffix}'] = df[all_human_cols].sum(axis=1)

    plot_configs = []
    for ftype in file_types_to_plot:
        df_plot = df.copy()
        ai_col = f'AI_{ftype}_{metric_suffix}'
        human_col = f'human_{ftype}_{metric_suffix}'

        if ai_col not in df_plot.columns or human_col not in df_plot.columns:
            plot_configs.append({
                'title': f'{ftype.replace("_", " ").title()}',
                'x': [], 'y': [], # Empty data to show 'Missing data'
                'plot_kwargs': {'ax': None} # Indicate no plot for this config
            })
            continue

        df_plot_ai = df_plot[df_plot[f'AI_total_{metric_suffix}'] > 0].copy()
        df_plot_human = df_plot[df_plot[f'human_total_{metric_suffix}'] > 0].copy()

        if df_plot_ai.empty and df_plot_human.empty:
            plot_configs.append({
                'title': f'{ftype.replace("_", " ").title()}',
                'x': [], 'y': [], # Empty data to show 'No contribution data'
                'plot_kwargs': {'ax': None} # Indicate no plot for this config
            })
            continue

        if not df_plot_ai.empty:
            df_plot_ai['Percentage'] = df_plot_ai[ai_col] / df_plot_ai[f'AI_total_{metric_suffix}']
            df_plot_ai['Author Type'] = 'AI'

        if not df_plot_human.empty:
            df_plot_human['Percentage'] = df_plot_human[human_col] / df_plot_human[f'human_total_{metric_suffix}']
            df_plot_human['Author Type'] = 'Human'

        combined_df = pd.concat([df_plot_ai, df_plot_human], ignore_index=True)
        combined_df = apply_categorical_order(combined_df, 'post_adoption_level_name', level_order)

        plot_configs.append({
            'title': f'Contribution to {ftype.replace("_", " ").title()}',
            'x': 'post_adoption_level_name',
            'y': 'Percentage',
            'hue': 'Author Type',
            'xlabel': '',
            'ylabel': f'Percentage of Author\'s Total {title_metric}',
            'x_tick_rotation': 45,
            'data': combined_df,
            'plot_kwargs': {'palette': {'AI': 'coral', 'Human': 'skyblue'}, 'showfliers': False, 'legend': False},
            'data_filter': None # Filter already applied
        })

    fig = create_subplot_grid(
        df=pd.DataFrame(), # Pass an empty df, as data is prepared per subplot
        plot_func=sns.boxplot, # Use seaborn's boxplot directly
        plot_configs=plot_configs,
        n_cols=2,
        fig_size_per_plot=(7, 6),
        suptitle=f'Distribution of Author Contribution by File Type ({title_metric})',
        suptitle_y=0.95,
        shared_y=True,
        legend_loc='upper right',
        legend_title='Author Type'
    )
    return fig

def create_ai_ratio_distribution_by_metric_plot_rg(df: pd.DataFrame, file_type: str, title_file_type: str):
    """
    Report-generation version: Creates a grouped boxplot showing the distribution of AI ratio for a file type,
    broken down by metric, across different adoption levels.
    """
    metrics = ['added_lines', 'deleted_lines', 'files_added', 'files_deleted', 'files_modified']

    ratio_cols = {}
    for metric in metrics:
        if file_type == 'overall':
            col_name = f'AI_ratio_{metric}'
        else:
            col_name = f'AI_ratio_{file_type}_{metric}'

        if col_name in df.columns:
            ratio_cols[col_name] = metric.replace('_', ' ').title()

    if not ratio_cols:
        print(f"Skipping AI ratio distribution plot for '{title_file_type}': No AI ratio columns found.")
        return False

    melted_df = df.melt(
        id_vars=['post_adoption_level_name'],
        value_vars=ratio_cols.keys(),
        var_name='Metric',
        value_name='AI Ratio'
    )
    melted_df['Metric'] = melted_df['Metric'].map(ratio_cols)

    level_order = [
        "No Post-Adoption Commits", "Experimental Post-Adoption",
        "Limited Post-Adoption Use", "Consistent Post-Adoption Use",
        "Pervasive Post-Adoption Use"
    ]
    melted_df = apply_categorical_order(melted_df, 'post_adoption_level_name', level_order)

    fig = create_boxplot(
        data=melted_df,
        x='post_adoption_level_name',
        y='AI Ratio',
        hue='Metric',
        title=f'Distribution of AI Contribution Ratio for {title_file_type} by Metric',
        xlabel='Post-Adoption Level',
        ylabel='AI Contribution Ratio',
        palette='tab10',
        showfliers=False,
        figsize=(16, 9)
    )
    return fig
