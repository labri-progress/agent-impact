import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
from matplotlib.patches import Patch
from scipy.stats import mannwhitneyu
from scipy.stats import rankdata
import matplotlib.colors as mcolors

# --- Helper functions for statistical analysis and coloring ---
def cliffs_delta(x, y):
    """
    Calculates Cliff's Delta for two independent samples x and y.
    Efficient implementation using rank statistics (O(n log n)).

    Returns a value in [-1, 1]:
      -1 = all values in y > x
       0 = distributions completely overlap
       1 = all values in x > y
    """
    x = np.asarray(x)
    y = np.asarray(y)
    if x.size == 0 or y.size == 0:
        return np.nan

    # Combine and rank all values
    all_values = np.concatenate([x, y])
    ranks = rankdata(all_values, method="average")

    # Ranks for x
    rx = ranks[:len(x)]

    # Mann–Whitney U statistic for x vs y
    U = rx.sum() - len(x) * (len(x) + 1) / 2

    # Convert U to Cliff's Delta
    delta = (2 * U) / (len(x) * len(y)) - 1
    return delta

# Base colors for significance
SIG_COLORS = {
    'ns': (0.7, 0.7, 0.7),  # Grey for non-significant
    'p_05': (0.6, 0.8, 1.0), # Light Blue for p < 0.05
    'p_01': (0.4, 0.9, 0.4), # Green for p < 0.01
    'p_001': (1.0, 0.7, 0.2), # Orange for p < 0.001
    'p_0001': (1.0, 0.2, 0.2) # Red for p < 0.0001
}

def get_color_for_significance(p_value):
    if p_value < 0.0001:
        return SIG_COLORS['p_0001']
    elif p_value < 0.001:
        return SIG_COLORS['p_001']
    elif p_value < 0.01:
        return SIG_COLORS['p_01']
    elif p_value < 0.05:
        return SIG_COLORS['p_05']
    else:
        return SIG_COLORS['ns']

def adjust_color_by_effect_size(rgb_color, effect_size):
    """Adjust brightness of an RGB color based on effect size (-1 to 1)."""
    darkening_factor = np.clip(abs(effect_size), 0, 1)

    # Interpolate fully toward black:
    # d=0 → no change, d=1 → completely black
    return tuple(c * (1 - darkening_factor) for c in rgb_color)

def add_stats_annotation(ax, p_value, effect_size, x_pos, y_pos, color='black', fontsize=8):
    """Adds statistical significance and effect size annotations to a plot."""
    sig_text = ''
    if p_value < 0.0001: sig_text = '****'
    elif p_value < 0.001: sig_text = '***'
    elif p_value < 0.01: sig_text = '**'
    elif p_value < 0.05: sig_text = '*'

    ax.text(x_pos, y_pos, f'{sig_text} (p={p_value:.4f}, d={effect_size:.4f})',
            horizontalalignment='center', verticalalignment='top', fontsize=fontsize, color=color)

# --- Generic Plotting Functions ---

def create_bar_plot(df, x_col, y_col, hue_col=None, title='', xlabel='', ylabel='',
                    x_tick_rotation=45, y_lim=None, palette='viridis', legend_title=None,
                    figsize=(12, 7), ax=None, **kwargs):
    """Creates a generic bar plot."""
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    sns.barplot(data=df, x=x_col, y=y_col, hue=hue_col, palette=palette, ax=ax, **kwargs)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis='x', rotation=x_tick_rotation, ha='right')
    if y_lim:
        ax.set_ylim(y_lim)
    if hue_col and legend_title:
        ax.legend(title=legend_title)
    # Do not call tight_layout here, it will be handled by create_subplot_grid or the main script
    return ax # Return the axis for subplotting

def create_boxplot(df, x_col, y_col, hue_col=None, title='', xlabel='', ylabel='',
                   x_tick_rotation=45, y_scale='linear', palette='pastel', showfliers=False,
                   figsize=(12, 7), ax=None, **kwargs):
    """Creates a generic box plot."""
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    if hue_col is None and palette is not None:
        sns.boxplot(data=df, x=x_col, y=y_col, hue=x_col, palette=palette, showfliers=showfliers, legend=False, ax=ax, **kwargs)
    else:
        sns.boxplot(data=df, x=x_col, y=y_col, hue=hue_col, palette=palette, showfliers=showfliers, ax=ax, **kwargs)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if y_scale == 'log':
        ax.set_yscale('log')
    ax.tick_params(axis='x', rotation=x_tick_rotation, ha='right')
    # Do not call tight_layout here
    return ax

def create_violin_plot(df, x_col, y_col, hue_col=None, title='', xlabel='', ylabel='',
                       x_tick_rotation=45, y_scale='linear', palette='muted', showfliers=False,
                       figsize=(12, 7), y_lim=None, ax=None, **kwargs):
    """Creates a generic violin plot."""
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    # Ensure 'showfliers' is not passed as a generic kwarg to sns.violinplot
    kwargs.pop('showfliers', None)

    if hue_col is None and palette is not None:
        sns.violinplot(data=df, x=x_col, y=y_col, hue=x_col, palette=palette, legend=False, ax=ax, **kwargs)
    else:
        sns.violinplot(data=df, x=x_col, y=y_col, hue=hue_col, palette=palette, ax=ax, **kwargs)

    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if y_scale == 'log':
        ax.set_yscale('log')
    if y_lim:
        ax.set_ylim(y_lim)
    ax.tick_params(axis='x', rotation=x_tick_rotation)
    if x_tick_rotation != 0:
        plt.setp(ax.get_xticklabels(), ha='right')
    # Do not call tight_layout here
    return ax

def create_stacked_bar_plot(df, index_col, columns_to_stack, title='', xlabel='', ylabel='',
                            x_tick_rotation=45, y_lim=(0, 100), colormap='viridis', legend_title=None,
                            figsize=(14, 8), ax=None, **kwargs):
    """Creates a generic stacked bar plot."""
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    df[columns_to_stack].plot(kind='bar', stacked=True, figsize=figsize, colormap=colormap, ax=ax, **kwargs)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis='x', rotation=x_tick_rotation, ha='right')
    ax.set_ylim(y_lim)
    if legend_title:
        ax.legend(title=legend_title, bbox_to_anchor=(1.02, 1), loc='upper left')
        fig.tight_layout(rect=[0, 0, 0.85, 1]) # Adjust layout to make room for legend
    # Do not call tight_layout here
    return ax

def create_line_plot(df, x_col, y_col, hue_col=None, title='', xlabel='', ylabel='',
                      x_tick_rotation=45, grid=True, figsize=(14, 8), ax=None, **kwargs):
    """Creates a generic line plot."""
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    if hue_col:
        sns.lineplot(data=df, x=x_col, y=y_col, hue=hue_col, ax=ax, **kwargs)
    else:
        ax.plot(df[x_col], df[y_col], **kwargs)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis='x', rotation=x_tick_rotation, ha='right')
    if grid:
        ax.grid(True, which='both', linestyle='--', linewidth=0.5)
    # Do not call tight_layout here
    return ax

def create_stacked_area_plot(df, x_col, y_cols, labels, title='', xlabel='', ylabel='',
                             x_tick_rotation=45, legend_loc='upper left', figsize=(14, 8), ax=None, **kwargs):
    """Creates a generic stacked area plot."""
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    colormap = kwargs.pop('colormap', None)
    colors = None
    if colormap:
        colors = [colormap(i) for i in np.linspace(0, 1, len(y_cols))]

    ax.stackplot(df[x_col], df[y_cols].T, labels=labels, alpha=0.8, colors=colors, **kwargs)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis='x', rotation=x_tick_rotation, ha='right')
    ax.legend(loc=legend_loc)
    # Do not call tight_layout here
    return ax

def create_scatter_plot(df, x_col, y_col, hue_col=None, size_col=None, title='', xlabel='', ylabel='',
                        x_scale='linear', y_scale='linear', x_tick_rotation=0, legend_title=None,
                        figsize=(16, 12), ax=None, **kwargs):
    """Creates a generic scatter plot."""
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    sns.scatterplot(data=df, x=x_col, y=y_col, hue=hue_col, size=size_col, ax=ax, **kwargs)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if x_scale == 'log':
        ax.set_xscale('log')
    if y_scale == 'log':
        ax.set_yscale('log')
    ax.tick_params(axis='x', rotation=x_tick_rotation, ha='right')
    if legend_title:
        ax.legend(title=legend_title)
    # Do not call tight_layout here
    return ax

def create_heatmap(df, title='', xlabel='', ylabel='', annot=True, fmt='d', cmap='Blues',
                   cbar_label='Value', x_tick_rotation=45, y_tick_rotation=0, figsize=(16, 10), ax=None, **kwargs):
    """Creates a generic heatmap."""
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    sns.heatmap(df, annot=annot, fmt=fmt, cmap=cmap, cbar_kws={'label': cbar_label}, ax=ax, **kwargs)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis='x', rotation=x_tick_rotation, ha='right')
    ax.tick_params(axis='y', rotation=y_tick_rotation)
    # Do not call tight_layout here
    return ax

def create_split_violin_plot(df, x_col, y_col, split_col, subset1_name, subset2_name,
                             title='', xlabel='', ylabel='', y_scale='linear',
                             x_tick_rotation=45, figsize=(12, 7), ax=None, **kwargs):
    """
    Creates a split violin plot comparing two subsets of data, with coloring based on
    statistical significance and effect size. The darker side indicates higher values.

    Args:
        df (pd.DataFrame): The input DataFrame.
        x_col (str): Column to plot on the x-axis (usually a single category).
        y_col (str): Column to plot on the y-axis (the metric to compare).
        split_col (str): Column used to split the violin (e.g., 'Adopter Status').
        subset1_name (str): Name of the first subset in split_col.
        subset2_name (str): Name of the second subset in split_col.
        title (str): Plot title.
        xlabel (str): X-axis label.
        ylabel (str): Y-axis label.
        y_scale (str): 'linear' or 'log' for y-axis scaling.
        x_tick_rotation (int): Rotation for x-axis labels.
        figsize (tuple): Figure size.
        ax (matplotlib.axes.Axes, optional): The axes to plot on. If None, a new figure and axes are created.
        **kwargs: Additional keyword arguments for seaborn.violinplot.
    """
    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    else:
        fig = ax.figure

    # Filter data for the two subsets
    df_filtered = df[df[split_col].isin([subset1_name, subset2_name])].copy()

    if df_filtered.empty:
        print(f"Skipping split violin plot: No data for subsets '{subset1_name}' and '{subset2_name}'.")
        if ax is None: plt.close(fig)
        return False

    # Prepare data for statistical analysis
    data_subset1_raw = df_filtered[df_filtered[split_col] == subset1_name][y_col].dropna()
    data_subset2_raw = df_filtered[df_filtered[split_col] == subset2_name][y_col].dropna()

    if data_subset1_raw.empty and data_subset2_raw.empty:
        print(f"Skipping split violin plot: No data for statistical comparison for '{y_col}'.")
        if ax is None: plt.close(fig)
        return False

    # Apply log scale for statistical comparison if requested
    data_subset1 = np.log10(data_subset1_raw + 1) if y_scale == 'log' else data_subset1_raw
    data_subset2 = np.log10(data_subset2_raw + 1) if y_scale == 'log' else data_subset2_raw

    p_value = np.nan
    effect_size = np.nan

    if len(data_subset1) >= 2 and len(data_subset2) >= 2:
        try:
            stat, p_value = mannwhitneyu(data_subset1, data_subset2, alternative='two-sided')
            effect_size = cliffs_delta(data_subset1, data_subset2)
        except ValueError:
            p_value = 1.0
            effect_size = 0.0

    # Determine base color for significance
    base_color = get_color_for_significance(p_value)

    # Adjust colors based on effect size and which subset has higher values
    # The side with higher values should be darker
    color1 = base_color
    color2 = base_color

    if not np.isnan(effect_size):
        if effect_size > 0: # subset1 > subset2
            color1 = adjust_color_by_effect_size(base_color, effect_size)
            color2 = base_color # subset2 is lighter
        elif effect_size < 0: # subset2 > subset1
            color1 = base_color # subset1 is lighter
            color2 = adjust_color_by_effect_size(base_color, effect_size)

    palette = {subset1_name: color1, subset2_name: color2}

    sns.violinplot(
        data=df_filtered,
        x=x_col,
        y=y_col,
        hue=split_col,
        split=True,
        inner='quartile',
        palette=palette,
        ax=ax,
        **kwargs
    )

    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel + (' (log₁₀ + 1)' if y_scale == 'log' else ''))
    if y_scale == 'log':
        ax.set_yscale('log')
    ax.tick_params(axis='x', rotation=x_tick_rotation)
    if x_tick_rotation != 0:
        plt.setp(ax.get_xticklabels(), ha='right')

    # Add statistical annotation
    if not np.isnan(p_value):
        add_stats_annotation(ax, p_value, effect_size, x_pos=0, y_pos=ax.get_ylim()[1] * 0.95)

    # Create a custom legend for significance and effect size
    legend_elements = [
        Patch(facecolor=get_color_for_significance(0.1), alpha=0.7, label='p >= 0.05 (ns)'),
        Patch(facecolor=get_color_for_significance(0.04), alpha=0.7, label='p < 0.05 (*)'),
        Patch(facecolor=get_color_for_significance(0.005), alpha=0.7, label='p < 0.01 (**)\n'),
        Patch(facecolor=get_color_for_significance(0.0005), alpha=0.7, label='p < 0.001 (***)'),
        Patch(facecolor=get_color_for_significance(0.00005), alpha=0.7, label='p < 0.0001 (****)'),
        Patch(facecolor='white', edgecolor='black', label='Darker side = Higher values')
    ]
    # Only add legend if ax is not part of a subplot grid (i.e., ax was created within this function)
    if ax.get_figure().get_axes()[0] == ax: # Check if this is the only subplot
        ax.legend(handles=legend_elements, loc='upper right', bbox_to_anchor=(1.02, 1), title='Statistical Info')
        fig.tight_layout(rect=[0, 0, 0.85, 1]) # Adjust layout to make room for legend

    return ax


def create_split_violin_plot_wrapper(df, x_col, y_col, hue_col=None, title='', xlabel='', ylabel='',
                                     x_tick_rotation=45, y_scale='linear', palette='muted', showfliers=False,
                                     figsize=(12, 7), y_lim=None, ax=None, **kwargs):
    """
    Wrapper for create_split_violin_plot to act as a drop-in replacement for create_violin_plot.
    Assumes hue_col contains exactly two unique values for splitting.
    """
    if hue_col is None:
        print("Warning: hue_col is required for create_split_violin_plot_wrapper. Falling back to create_violin_plot.")
        return create_violin_plot(df, x_col, y_col, hue_col, title, xlabel, ylabel,
                                  x_tick_rotation, y_scale, palette, showfliers, figsize, y_lim, ax=ax, **kwargs)

    unique_hues = df[hue_col].dropna().unique()
    if len(unique_hues) != 2:
        print(f"Warning: Expected 2 unique values in '{hue_col}' for split violin plot, but found {len(unique_hues)}. Falling back to create_violin_plot.")
        return create_violin_plot(df, x_col, y_col, hue_col, title, xlabel, ylabel,
                                  x_tick_rotation, y_scale, palette, showfliers, figsize, y_lim, ax=ax, **kwargs)

    subset1_name = str(unique_hues[0])
    subset2_name = str(unique_hues[1])

    # Remove palette from kwargs if it's meant for the wrapper's internal handling
    kwargs.pop('palette', None)

    return create_split_violin_plot(df, x_col, y_col, hue_col, subset1_name, subset2_name,
                                    title, xlabel, ylabel, y_scale, x_tick_rotation, figsize, ax=ax, **kwargs)

def create_subplot_grid(df, plot_func, plot_configs, n_cols=2, fig_size_per_plot=(7, 6),
                        suptitle='', suptitle_fontsize=16, suptitle_y=0.98,
                        shared_x=False, shared_y=False, legend_loc='upper right', legend_title=''):
    """
    Generates a grid of subplots, applying a specified plot_func to each subplot based on configurations.

    Args:
        df (pd.DataFrame): The main DataFrame containing the data.
        plot_func (callable): The plotting function to apply to each subplot (e.g., sns.barplot, sns.boxplot).
                              It should accept 'data', 'x', 'y', 'hue' (optional), 'ax' as arguments.
        plot_configs (list of dict): A list of dictionaries, each containing parameters for a subplot.
                                      Each dict must have 'title', 'x', 'y', and can optionally have 'hue', 'data_filter', etc.
        n_cols (int): Number of columns in the subplot grid.
        fig_size_per_plot (tuple): (width, height) for each individual plot in the grid.
        suptitle (str): Super title for the entire figure.
        suptitle_fontsize (int): Font size for the super title.
        suptitle_y (float): Y-position for the super title.
        shared_x (bool): Whether subplots should share the x-axis.
        shared_y (bool): Whether subplots should share the y-axis.
        legend_loc (str): Location for the shared legend.
        legend_title (str): Title for the shared legend.
    """
    n_plots = len(plot_configs)
    n_rows = (n_plots + n_cols - 1) // n_cols

    fig, axes = plt.subplots(n_rows, n_cols, figsize=(n_cols * fig_size_per_plot[0], n_rows * fig_size_per_plot[1]),
                             sharex=shared_x, sharey=shared_y)
    axes = axes.flatten()

    all_handles = []
    all_labels = []

    for i, config in enumerate(plot_configs):
        ax = axes[i]
        plot_df = df.copy()
        if 'data_filter' in config and config['data_filter'] is not None:
            plot_df = plot_df[config['data_filter']]

        # Prepare arguments for the plot_func
        plot_args = {
            'x': config['x'],
            'y': config['y'],
            'ax': ax,
            **config.get('plot_kwargs', {}) # Allow passing additional kwargs to the plot_func
        }
        # Use specific data for the subplot if provided, otherwise use the main df
        subplot_data = config.get('data', plot_df)
        plot_args['data'] = subplot_data

        if 'hue' in config:
            plot_args['hue'] = config['hue']

        plot_func(**plot_args)

        if config.get('grid', False):
            ax.grid(True, which='both', linestyle='--', linewidth=0.5)

        if config.get('fill_between', False):
            # Ensure data, x, y are available for fill_between
            data_for_fill = plot_args.get('data')
            x_for_fill = plot_args.get('x')
            y_for_fill = plot_args.get('y')
            if data_for_fill is not None and x_for_fill is not None and y_for_fill is not None and not data_for_fill.empty:
                ax.fill_between(data_for_fill[x_for_fill], 0, data_for_fill[y_for_fill],
                                color=plot_args.get('color', 'blue'), alpha=plot_args.get('alpha', 0.3))

        ax.set_title(config.get('title', ''), fontsize=12)
        ax.set_xlabel(config.get('xlabel', ''))
        ax.set_ylabel(config.get('ylabel', ''))
        ax.tick_params(axis='x', rotation=config.get('x_tick_rotation', 45))
        # Set horizontal alignment for rotated labels separately
        if config.get('x_tick_rotation', 0) != 0:
            plt.setp(ax.get_xticklabels(), ha='right')

        # Collect legend handles and labels from each subplot
        if 'hue' in config and ax.get_legend():
            handles, labels = ax.get_legend_handles_labels()
            all_handles.extend(handles)
            all_labels.extend(labels)
            ax.get_legend().remove() # Remove individual legend

    # Remove duplicate legend entries
    unique_legend_items = dict(zip(all_labels, all_handles))

    # Create a single legend for the entire figure
    if unique_legend_items:
        fig.legend(unique_legend_items.values(), unique_legend_items.keys(),
                   loc=legend_loc, title=legend_title, bbox_to_anchor=(1.02, 1))
        plt.tight_layout(rect=[0, 0, 0.85, 1]) # Adjust layout for legend
    else:
        plt.tight_layout()

    # Hide unused subplots
    for i in range(n_plots, len(axes)):
        fig.delaxes(axes[i])

    if suptitle:
        fig.suptitle(suptitle, fontsize=suptitle_fontsize, y=suptitle_y)

    return fig

def apply_categorical_order(df, column, order_list):
    """Applies a consistent categorical order to a DataFrame column."""
    if column in df.columns:
        df[column] = pd.Categorical(df[column], categories=order_list, ordered=True)
    return df
