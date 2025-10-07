import pandas as pd
import matplotlib.pyplot as plt
import numpy as np

from plotting_utils import (
    create_line_plot,
    create_stacked_area_plot,
    create_subplot_grid,
    apply_categorical_order,
)
from data_processing import find_columns_by_prefix

def create_cumulative_adoption_timeline_plot_rg(data: pd.DataFrame, threshold=100):
    df = data
    """Report-generation version: Plots the cumulative adoption of tools over time as a stacked area chart."""
    adoption_cols = find_columns_by_prefix(df, 'adoption_')
    if not adoption_cols:
        print("Skipping cumulative adoption plot: No 'adoption_*' columns found.")
        return False

    tool_adoptions = {}
    for col in adoption_cols:
        tool_name = col.replace('adoption_', '')
        count = df[col].notna().sum()
        if count > 0:
            tool_adoptions[tool_name] = count

    main_tools = {tool: count for tool, count in tool_adoptions.items() if count >= threshold}
    other_tools = {tool: count for tool, count in tool_adoptions.items() if count < threshold}

    tool_data = {}
    for tool in main_tools:
        dates = pd.to_datetime(df[f'adoption_{tool}'].dropna(), utc=True)
        tool_data[tool] = dates

    if other_tools:
        other_dates = []
        for tool in other_tools:
            dates = pd.to_datetime(df[f'adoption_{tool}'].dropna(), utc=True)
            other_dates.extend(dates)
        if other_dates:
            tool_data['Other'] = pd.Series(other_dates)

    if not tool_data:
        print("Skipping cumulative adoption plot: No adoption dates found.")
        return False

    all_dates = pd.concat(list(tool_data.values()))
    if all_dates.empty:
        print("Skipping cumulative adoption plot: No adoption dates found after processing.")
        return False

    start_date = pd.to_datetime('2025-01-01', utc=True)
    end_date = pd.to_datetime('2025-08-31', utc=True)

    if start_date > end_date:
        print("Skipping cumulative adoption plot: Start date is after end date.")
        return False

    date_range = pd.date_range(start=start_date, end=end_date, freq='D')
    cumulative_df = pd.DataFrame(index=date_range)

    for tool, dates in tool_data.items():
        initial_count = dates[dates < start_date].count()
        daily_counts = dates.dt.floor('D').value_counts()
        reindexed_counts = daily_counts.reindex(date_range, fill_value=0)
        cumulative_df[tool] = reindexed_counts.cumsum() + initial_count

    cumulative_df.ffill(inplace=True)

    if cumulative_df.empty or cumulative_df.iloc[-1].sum() == 0:
        print("Skipping cumulative adoption plot: No adoption data within the specified date range.")
        return False

    sorted_columns = cumulative_df.iloc[-1].sort_values(ascending=False).index
    cumulative_df = cumulative_df[sorted_columns]

    fig = create_stacked_area_plot(
        data=cumulative_df.reset_index().rename(columns={'index': 'Date'}),
        x='Date',
        y_cols=cumulative_df.columns.tolist(),
        labels=cumulative_df.columns.tolist(),
        title=f'Cumulative Tool Adoption Over Time (Tools with <{threshold} adoptions in "Other")',
        xlabel='Date',
        ylabel='Cumulative Adopting Projects',
        colormap=plt.cm.tab20 # Use tab20 colormap
    )
    return fig

def create_overall_adoption_timeline_plot_rg(data: pd.DataFrame):
    df = data
    """Report-generation version: Plots the cumulative adoption of any tool across all projects."""
    df['unified_adoption_date'] = pd.to_datetime(df['unified_adoption_date'], utc=True)
    adoption_dates = df['unified_adoption_date'].dropna()

    if adoption_dates.empty:
        print("Skipping overall adoption timeline: No adoption dates found.")
        return False

    start_date = pd.to_datetime('2025-01-01', utc=True)
    end_date = pd.to_datetime('2025-08-31', utc=True)
    date_range = pd.date_range(start=start_date, end=end_date, freq='D')

    initial_count = adoption_dates[adoption_dates < start_date].count()
    daily_counts = adoption_dates.dt.floor('D').value_counts().reindex(date_range, fill_value=0)
    cumulative_counts = daily_counts.cumsum() + initial_count

    cumulative_df = cumulative_counts.reset_index()
    cumulative_df.columns = ['Date', 'Cumulative Adopting Projects']

    fig = create_line_plot(
        data=cumulative_df,
        x='Date',
        y='Cumulative Adopting Projects',
        title='Overall Cumulative Tool Adoption Over Time',
        xlabel='Date',
        ylabel='Cumulative Adopting Projects',
        grid=True
    )
    return fig

def create_adoption_timeline_by_maturity_plot_rg(data: pd.DataFrame):
    df = data
    """Report-generation version: Plots cumulative adoption timelines for each project maturity level as a percentage of the category."""
    if 'repository_maturity_level' not in df.columns or 'unified_adoption_date' not in df.columns:
        print("Skipping adoption timeline by maturity: Missing required columns.")
        return False

    maturity_order = ["Experimental", "Rising Star", "Developing", "Established", "Mature", "Veteran"]
    df = apply_categorical_order(df, 'repository_maturity_level', maturity_order)

    maturity_counts = df['repository_maturity_level'].value_counts()
    maturity_levels = [level for level in maturity_order if level in maturity_counts.index]

    if not maturity_levels:
        print("Skipping adoption timeline by maturity: No maturity levels found.")
        return False

    start_date = pd.to_datetime('2025-01-01', utc=True)
    end_date = pd.to_datetime('2025-08-31', utc=True)
    date_range = pd.date_range(start=start_date, end=end_date, freq='D')

    plot_configs = []
    colors = plt.cm.viridis(np.linspace(0, 1, len(maturity_order)))
    color_map = dict(zip(maturity_order, colors))

    for level in maturity_levels:
        total_projects_in_level = maturity_counts.get(level, 0)
        color = color_map.get(level, 'gray')

        level_df = df[df['repository_maturity_level'] == level]
        adoption_dates = pd.to_datetime(level_df['unified_adoption_date'], utc=True).dropna()

        cumulative_percentage = pd.Series(np.zeros_like(date_range), index=date_range)
        if not adoption_dates.empty and total_projects_in_level > 0:
            initial_count = adoption_dates[adoption_dates < start_date].count()
            daily_counts = adoption_dates.dt.floor('D').value_counts().reindex(date_range, fill_value=0)
            cumulative_counts = daily_counts.cumsum() + initial_count
            cumulative_percentage = (cumulative_counts / total_projects_in_level) * 100

        plot_df_level = cumulative_percentage.reset_index()
        plot_df_level.columns = ['Date', 'Adoption Percentage (%)']

        plot_configs.append({
            'title': f'{level} ({total_projects_in_level} projects)',
            'x': 'Date',
            'y': 'Adoption Percentage (%)',
            'data': plot_df_level, # Pass the specific DataFrame for this subplot
            'plot_kwargs': {'color': color, 'alpha': 0.7},
            'fill_between': True # Enable fill_between
        })

    fig = create_subplot_grid(
        df=pd.DataFrame(), # Pass an empty df, as data is prepared per subplot
        plot_func=lambda data, x, y, ax, **kwargs: (
            ax.plot(data[x], data[y], **{k: v for k, v in kwargs.items() if k not in ['x', 'y', 'data']}) or \
            ax.fill_between(data[x], 0, data[y], color=kwargs.get('color', 'blue'), alpha=kwargs.get('alpha', 0.3))
        ) if not data.empty else ax.text(0.5, 0.5, 'No adoption data', horizontalalignment='center', verticalalignment='center', transform=ax.transAxes),
        plot_configs=plot_configs,
        n_cols=3,
        fig_size_per_plot=(5, 4),
        suptitle='Cumulative Tool Adoption Percentage by Project Maturity',
        suptitle_y=0.95,
        shared_x=True,
        shared_y=True
    )
    fig.text(0.01, 0.5, 'Adoption Percentage (%)', va='center', rotation='vertical', fontsize=12)
    return fig

def create_stacked_adoption_by_maturity_plot_rg(data: pd.DataFrame):
    df = data
    """Report-generation version: Plots a stacked area chart of cumulative adoption by project maturity."""
    df['unified_adoption_date'] = pd.to_datetime(df['unified_adoption_date'], utc=True)
    adopters = df.dropna(subset=['unified_adoption_date', 'repository_maturity_level'])

    if adopters.empty:
        print("Skipping stacked adoption by maturity: No adoption data found.")
        return False

    start_date = pd.to_datetime('2025-01-01', utc=True)
    end_date = pd.to_datetime('2025-08-31', utc=True)
    date_range = pd.date_range(start=start_date, end=end_date, freq='D')

    cumulative_df = pd.DataFrame(index=date_range)
    maturity_levels = adopters['repository_maturity_level'].unique()

    for level in maturity_levels:
        level_adopters = adopters[adopters['repository_maturity_level'] == level]
        adoption_dates = level_adopters['unified_adoption_date']

        initial_count = adoption_dates[adoption_dates < start_date].count()
        daily_counts = adoption_dates.dt.floor('D').value_counts().reindex(date_range, fill_value=0)
        cumulative_df[level] = daily_counts.cumsum() + initial_count

    cumulative_df.ffill(inplace=True)

    fig = create_stacked_area_plot(
        data=cumulative_df.reset_index().rename(columns={'index': 'Date'}),
        x='Date',
        y_cols=cumulative_df.columns.tolist(),
        labels=cumulative_df.columns.tolist(),
        title='Stacked Cumulative Adoption by Project Maturity',
        xlabel='Date',
        ylabel='Cumulative Adopting Projects',
        colormap=plt.cm.viridis
    )
    return fig

def create_adoption_timeline_per_tool_plot_rg(data: pd.DataFrame, threshold=100):
    df = data
    """Report-generation version: Plots cumulative adoption timelines for each tool individually, grouping small adopters into 'Other'."""
    adoption_cols = find_columns_by_prefix(df, 'adoption_')
    if not adoption_cols:
        print("Skipping adoption timeline per tool: No 'adoption_*' columns found.")
        return False

    tool_adoptions = {}
    for col in adoption_cols:
        tool_name = col.replace('adoption_', '')
        count = df[col].notna().sum()
        if count > 0:
            tool_adoptions[tool_name] = count

    main_tools = {tool: count for tool, count in tool_adoptions.items() if count >= threshold}
    other_tools = {tool: count for tool, count in tool_adoptions.items() if count < threshold}

    tool_data = {}
    for tool in main_tools:
        dates = pd.to_datetime(df[f'adoption_{tool}'].dropna(), utc=True)
        tool_data[tool] = dates

    if other_tools:
        other_dates = []
        for tool in other_tools:
            dates = pd.to_datetime(df[f'adoption_{tool}'].dropna(), utc=True)
            other_dates.extend(dates)
        if other_dates:
            tool_data['Other'] = pd.Series(other_dates)

    if not tool_data:
        print("Skipping adoption timeline per tool: No adoption dates found.")
        return False

    all_dates_for_range = pd.concat(list(tool_data.values()))
    if all_dates_for_range.empty:
        print("Skipping adoption timeline per tool: No adoption dates found after processing.")
        return False

    start_date = pd.to_datetime('2025-01-01', utc=True)
    end_date = pd.to_datetime('2025-08-31', utc=True)

    if start_date > end_date:
        print("Skipping adoption timeline per tool: Start date is after end date.")
        return False

    date_range = pd.date_range(start=start_date, end=end_date, freq='D')
    cumulative_df = pd.DataFrame(index=date_range)

    for tool, dates in tool_data.items():
        initial_count = dates[dates < start_date].count()
        daily_counts = dates.dt.floor('D').value_counts()
        reindexed_counts = daily_counts.reindex(date_range, fill_value=0)
        cumulative_df[tool] = reindexed_counts.cumsum() + initial_count

    cumulative_df.ffill(inplace=True)

    if cumulative_df.empty or cumulative_df.iloc[-1].sum() == 0:
        print("Skipping adoption timeline per tool: No adoption data within the specified date range.")
        return False

    sorted_columns = cumulative_df.iloc[-1].sort_values(ascending=False).index
    cumulative_df = cumulative_df[sorted_columns]

    n_tools_to_plot = len(cumulative_df.columns)
    colors = plt.cm.tab20(np.linspace(0, 1, n_tools_to_plot))
    color_map = dict(zip(cumulative_df.columns, colors))
    max_y_value = cumulative_df.max().max() * 1.1

    plot_configs = []
    for tool_name in cumulative_df.columns:
        cumulative_counts = cumulative_df[tool_name]
        color = color_map.get(tool_name, 'gray')

        plot_df_tool = cumulative_counts.reset_index()
        plot_df_tool.columns = ['Date', 'Cumulative Adopting Projects']

        plot_configs.append({
            'title': f'{tool_name} ({cumulative_counts.iloc[-1]:.0f} adopters)',
            'x': 'Date',
            'y': 'Cumulative Adopting Projects',
            'data': plot_df_tool, # Pass the specific DataFrame for this subplot
            'plot_kwargs': {'color': color, 'alpha': 0.7},
            'fill_between': True # Enable fill_between
        })

    fig = create_subplot_grid(
        df=pd.DataFrame(), # Pass an empty df, as data is prepared per subplot
        plot_func=lambda data, x, y, ax, **kwargs: (
            ax.plot(data[x], data[y], **{k: v for k, v in kwargs.items() if k not in ['x', 'y', 'data']}) or \
            ax.fill_between(data[x], 0, data[y], color=kwargs.get('color', 'blue'), alpha=kwargs.get('alpha', 0.3))
        ) if not data.empty else ax.text(0.5, 0.5, 'No adoption data', horizontalalignment='center', verticalalignment='center', transform=ax.transAxes),
        plot_configs=plot_configs,
        n_cols=3,
        fig_size_per_plot=(5, 4),
        suptitle=f'Cumulative Adoption per Tool (Tools with <{threshold} adoptions in "Other")',
        suptitle_y=0.95,
        shared_x=True,
        shared_y=True
    )
    fig.text(0.01, 0.5, 'Cumulative Adopting Projects', va='center', rotation='vertical', fontsize=12)
    return fig
