import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np

from plotting_utils import (
    create_bar_plot,
    create_stacked_bar_plot,
    create_subplot_grid,
    apply_categorical_order
)
from data_processing import find_columns_by_prefix

def create_per_tool_adoption_breakdown_grid_plot_rg(df: pd.DataFrame, adoption_level_type='file_adoption_level_name', threshold=200):
    """
    Report-generation version: Generates a grid of small plots, one for each tool, showing the breakdown of adoption levels.
    Tools with at least 'threshold' projects adopting them are included.
    """
    adoption_cols = find_columns_by_prefix(df, 'adoption_')
    if not adoption_cols:
        print("Skipping per-tool adoption breakdown grid plot: No 'adoption_*' columns found.")
        return False

    relevant_tools = []
    for col in adoption_cols:
        tool_name = col.replace('adoption_', '')
        if df[col].notna().sum() >= threshold:
            relevant_tools.append(tool_name)

    if not relevant_tools:
        print(f"Skipping per-tool adoption breakdown grid plot: No tools met the adoption threshold of {threshold}.")
        return False

    if adoption_level_type == 'file_adoption_level_name':
        level_order = [
            "No Configuration", "Superficial Config", "Static Config",
            "Managed Config", "Highly Managed Config"
        ]
        title_prefix = "File-Based"
    elif adoption_level_type == 'post_adoption_level_name':
        level_order = [
            "No Post-Adoption Commits", "Experimental Post-Adoption",
            "Limited Post-Adoption Use", "Consistent Post-Adoption Use",
            "Pervasive Post-Adoption Use"
        ]
        title_prefix = "Commit-Based (Post-Adoption)"
    else:
        print(f"Unknown adoption level type: {adoption_level_type}")
        return False

    plot_configs = []
    for tool_name in relevant_tools:
        tool_adoption_col = f'adoption_{tool_name}'
        tool_adopters_df = df[df[tool_adoption_col].notna()].copy()

        if tool_adopters_df.empty:
            plot_configs.append({
                'title': f'{tool_name} ({title_prefix})',
                'x': [], 'y': [], # Empty data to show 'No adopters'
                'plot_kwargs': {'ax': None} # Indicate no plot for this config
            })
            continue

        tool_adopters_df = apply_categorical_order(tool_adopters_df, adoption_level_type, level_order)
        breakdown = tool_adopters_df[adoption_level_type].value_counts(normalize=True).mul(100).reindex(level_order, fill_value=0)
        breakdown_df = breakdown.reset_index()
        breakdown_df.columns = ['Adoption Level', 'Percentage (%)']

        plot_configs.append({
            'title': f'{tool_name} ({title_prefix})',
            'x': 'Adoption Level',
            'y': 'Percentage (%)',
            'xlabel': '',
            'ylabel': 'Percentage (%)',
            'x_tick_rotation': 45,
            'data': breakdown_df, # Pass the specific DataFrame for this subplot
            'plot_kwargs': {'palette': 'viridis_r', 'hue': 'Adoption Level', 'legend': False}
        })

    fig = create_subplot_grid(
        df=pd.DataFrame(), # Pass an empty df, as data is prepared per subplot
        plot_func=sns.barplot, # Use seaborn's barplot directly
        plot_configs=plot_configs,
        n_cols=3,
        fig_size_per_plot=(6, 5),
        suptitle=f'Per-Tool Adoption Breakdown by {title_prefix} Level (Tools with >={threshold} Adopters)',
        suptitle_y=1.02,
        shared_y=True,
        legend_loc='upper left',
        legend_title='Adoption Level'
    )
    return fig

def create_per_tool_adoption_breakdown_stacked_bar_plot_rg(df: pd.DataFrame, adoption_level_type='file_adoption_level_name', threshold=200):
    """
    Report-generation version: Generates a single stacked bar chart showing the breakdown of adoption levels for each tool.
    Tools with at least 'threshold' projects adopting them are included.
    """
    adoption_cols = find_columns_by_prefix(df, 'adoption_')
    if not adoption_cols:
        print("Skipping per-tool adoption breakdown stacked bar plot: No 'adoption_*' columns found.")
        return False

    relevant_tools = []
    for col in adoption_cols:
        tool_name = col.replace('adoption_', '')
        if df[col].notna().sum() >= threshold:
            relevant_tools.append(tool_name)

    if not relevant_tools:
        print(f"Skipping per-tool adoption breakdown stacked bar plot: No tools met the adoption threshold of {threshold}.")
        return False

    if adoption_level_type == 'file_adoption_level_name':
        level_order = [
            "No Configuration", "Superficial Config", "Static Config",
            "Managed Config", "Highly Managed Config"
        ]
        title_prefix = "File-Based"
    elif adoption_level_type == 'post_adoption_level_name':
        level_order = [
            "No Post-Adoption Commits", "Experimental Post-Adoption",
            "Limited Post-Adoption Use", "Consistent Post-Adoption Use",
            "Pervasive Post-Adoption Use"
        ]
        title_prefix = "Commit-Based (Post-Adoption)"
    else:
        print(f"Unknown adoption level type: {adoption_level_type}")
        return False

    stacked_data = pd.DataFrame(index=level_order)

    for tool_name in relevant_tools:
        tool_adoption_col = f'adoption_{tool_name}'
        tool_adopters_df = df[df[tool_adoption_col].notna()].copy()

        if not tool_adopters_df.empty:
            breakdown = tool_adopters_df[adoption_level_type].value_counts(normalize=True).mul(100)
            stacked_data[tool_name] = breakdown.reindex(level_order, fill_value=0)
        else:
            stacked_data[tool_name] = 0

    stacked_data = stacked_data.T

    if stacked_data.empty:
        print("Skipping per-tool adoption breakdown stacked bar plot: No data to plot.")
        return False

    fig = create_stacked_bar_plot(
        data=stacked_data,
        index=stacked_data.index.name, # This will be 'tool_name' implicitly
        columns=level_order,
        title=f'Per-Tool Adoption Breakdown by {title_prefix} Level (Tools with >={threshold} Adopters)',
        xlabel='Tool',
        ylabel='Percentage of Adopting Projects (%)',
        legend_title=f'{title_prefix} Adoption Level',
        colormap='viridis'
    )
    return fig
