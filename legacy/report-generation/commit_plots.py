import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
import json

from plotting_utils import (
    create_bar_plot,
    create_violin_plot,
    create_heatmap,
    add_stats_annotation,
    apply_categorical_order
)

def create_overall_vs_recent_adoption_plot_rg(data: pd.DataFrame):
    """Report-generation version: Compares the distribution of overall vs. recent AI adoption levels for mature adopters."""
    df = data
    df['unified_adoption_date'] = pd.to_datetime(df['unified_adoption_date'], utc=True)
    df['recent_period_start_date'] = pd.to_datetime(df['recent_period_start_date'], utc=True)
    end_date = pd.to_datetime('2025-08-31', utc=True)
    filtered_df = df[df['ai_commit_ratio_since_adoption'] > 0].copy()
    overall_duration = (end_date - filtered_df['unified_adoption_date']).dt.days
    recent_duration = (end_date - filtered_df['recent_period_start_date']).dt.days
    filtered_df = filtered_df[overall_duration > (recent_duration * 1.5)]

    if filtered_df.empty:
        print("Skipping 'Overall vs Recent Adoption' plot: No projects met the filtering criteria.")
        return False

    overall_counts = filtered_df['post_adoption_level_name'].value_counts().rename('count').rename_axis('level').reset_index()
    overall_counts['period'] = 'Overall (Post-Adoption)'
    overall_counts['level'] = overall_counts['level'].str.replace(' Post-Adoption', '').str.replace(' Use', '')

    recent_counts = filtered_df['recent_adoption_level_name'].value_counts().rename('count').rename_axis('level').reset_index()
    recent_counts['period'] = 'Recent'
    recent_counts['level'] = recent_counts['level'].str.replace(' Recent', '').str.replace(' Use', '')

    combined_df = pd.concat([overall_counts, recent_counts])

    level_order = ["No Commits", "Experimental", "Limited", "Consistent", "Pervasive"]
    combined_df = apply_categorical_order(combined_df, 'level', level_order)

    fig = create_bar_plot(
        data=combined_df,
        x='level',
        y='count',
        hue='period',
        title='Comparison of Overall vs. Recent AI Adoption Levels (Mature Adopters)',
        xlabel='Adoption Level',
        ylabel='Number of Projects',
        palette='rocket',
        legend_title='Measurement Period'
    )
    return fig

def create_commit_ratio_comparison_plot_rg(data: pd.DataFrame):
    """Report-generation version: Compares the distribution of overall vs. recent AI commit ratios for mature adopters."""
    df = data
    df['unified_adoption_date'] = pd.to_datetime(df['unified_adoption_date'], utc=True)
    df['recent_period_start_date'] = pd.to_datetime(df['recent_period_start_date'], utc=True)
    end_date = pd.to_datetime('2025-08-31', utc=True)
    filtered_df = df[df['ai_commit_ratio_since_adoption'] > 0].copy()
    overall_duration = (end_date - filtered_df['unified_adoption_date']).dt.days
    recent_duration = (end_date - filtered_df['recent_period_start_date']).dt.days
    filtered_df = filtered_df[overall_duration > (recent_duration * 1.5)]

    if filtered_df.empty:
        print("Skipping 'Commit Ratio Comparison' plot: No projects met the filtering criteria.")
        return False

    ratios_df = filtered_df[['ai_commit_ratio_since_adoption', 'ai_commit_ratio_recent']].copy()
    ratios_df.rename(columns={
        'ai_commit_ratio_since_adoption': 'Overall (Post-Adoption)',
        'ai_commit_ratio_recent': 'Recent'
    }, inplace=True)

    melted_df = ratios_df.melt(var_name='Measurement Period', value_name='AI Commit Ratio')

    fig = create_violin_plot(
        data=melted_df,
        x='Measurement Period',
        y='AI Commit Ratio',
        title='Distribution of AI Commit Ratios: Overall vs. Recent (Mature Adopters)',
        xlabel='Measurement Period',
        ylabel='AI Commit Ratio',
        y_lim=(0, None), # Set bottom to 0, top auto
        palette='muted'
    )
    return fig

def create_commit_ratio_difference_plot_rg(data: pd.DataFrame):
    """Report-generation version: Plots the distribution of the difference between recent and overall commit ratios for mature adopters."""
    df = data
    df['unified_adoption_date'] = pd.to_datetime(df['unified_adoption_date'], utc=True)
    df['recent_period_start_date'] = pd.to_datetime(df['recent_period_start_date'], utc=True)
    end_date = pd.to_datetime('2025-08-31', utc=True)

    filtered_df = df[df['ai_commit_ratio_since_adoption'] > 0].copy()
    overall_duration = (end_date - filtered_df['unified_adoption_date']).dt.days
    recent_duration = (end_date - filtered_df['recent_period_start_date']).dt.days
    filtered_df = filtered_df[overall_duration > (recent_duration * 1.5)]

    if filtered_df.empty:
        print("Skipping 'Commit Ratio Difference' plot: No projects met the filtering criteria.")
        return False

    filtered_df['ratio_difference'] = filtered_df['ai_commit_ratio_recent'] - filtered_df['ai_commit_ratio_since_adoption']

    plt.figure(figsize=(12, 7))
    sns.histplot(filtered_df['ratio_difference'], bins=30, kde=True)
    plt.axvline(0, color='red', linestyle='--')
    plt.title('Change in AI Commit Ratio (Recent vs. Overall) for Mature Adopters', fontsize=16)
    plt.xlabel('Difference (Recent Ratio - Overall Ratio)', fontsize=12)
    plt.ylabel('Number of Projects', fontsize=12)
    plt.tight_layout()
    return plt.gcf()

def create_adoption_levels_comparison_matrix_rg(data: pd.DataFrame):
    """Report-generation version: Create a comparison matrix between file_adoption_level and post_adoption_level."""
    df = data
    required_cols = ['file_adoption_level', 'post_adoption_level']
    missing_cols = [col for col in required_cols if col not in df.columns]
    if missing_cols:
        print(f"Skipping adoption levels comparison matrix due to missing columns: {missing_cols}")
        return False

    df_filtered = df.dropna(subset=required_cols).copy()

    if df_filtered.empty:
        print("Skipping adoption levels comparison matrix: No data with both adoption levels.")
        return False

    file_level_mapping = {
        "F0": ("No Configuration", 0),
        "F1": ("Superficial Config", 1),
        "F2": ("Static Config", 2),
        "F3": ("Managed Config", 3),
        "F4": ("Highly Managed Config", 4)
    }

    post_level_mapping = {
        "P0": ("No Post-Adoption Commits", 0),
        "P1": ("Experimental Post-Adoption", 1),
        "P2": ("Limited Post-Adoption Use", 2),
        "P3": ("Consistent Post-Adoption Use", 3),
        "P4": ("Pervasive Post-Adoption Use", 4)
    }

    def extract_file_level(val):
        if isinstance(val, str):
            if val.startswith('F') and len(val) == 2:
                return val
            if val.startswith("'F") and "'" in val:
                return val.split("'")[1]
            if val.startswith("F") and len(val) == 2:
                return val
            if val.startswith("('F") and "'" in val:
                return val.split("'")[1]
        elif isinstance(val, tuple) and len(val) >= 1:
            return val[0]
        return str(val)

    df_filtered['file_level_code'] = df_filtered['file_adoption_level'].apply(extract_file_level)
    df_filtered['file_level_name'] = df_filtered['file_level_code'].map(
        lambda x: file_level_mapping.get(x, (f"Unknown-{x}", -1))[0]
    )
    df_filtered['file_level_numeric'] = df_filtered['file_level_code'].map(
        lambda x: file_level_mapping.get(x, (f"Unknown-{x}", -1))[1]
    )

    df_filtered['post_level_name'] = df_filtered['post_adoption_level'].map(
        lambda x: post_level_mapping.get(x, (f"Unknown-{x}", -1))[0]
    )
    df_filtered['post_level_numeric'] = df_filtered['post_adoption_level'].map(
        lambda x: post_level_mapping.get(x, (f"Unknown-{x}", -1))[1]
    )

    df_clean = df_filtered[
        (df_filtered['file_level_numeric'] >= 0) &
        (df_filtered['post_level_numeric'] >= 0)
    ].copy()

    if df_clean.empty:
        print("Skipping comparison matrix: No valid mapped data.")
        return False

    comparison_matrix = pd.crosstab(
        index=df_clean['file_level_name'],
        columns=df_clean['post_level_name'],
        margins=True,
        margins_name="Total"
    )

    file_order = [name for code, (name, num) in sorted(file_level_mapping.items(), key=lambda x: x[1][1])]
    post_order = [name for code, (name, num) in sorted(post_level_mapping.items(), key=lambda x: x[1][1])]

    available_file_levels = [level for level in file_order if level in comparison_matrix.index]
    available_post_levels = [level for level in post_order if level in comparison_matrix.columns]

    matrix_ordered = comparison_matrix.reindex(
        index=available_file_levels + ['Total'],
        columns=available_post_levels + ['Total']
    )

    matrix_no_totals = matrix_ordered.iloc[:-1, :-1]

    # Create count-based heatmap
    fig1 = create_heatmap(
        data=matrix_no_totals,
        title='File-Based vs Post-Adoption Level Classification Comparison',
        xlabel='Post-Adoption Level (Activity-Based)',
        ylabel='File-Based Level (Configuration-Based)',
        cbar_label='Number of Projects',
        figsize=(16, 10)
    )

    df_clean['agreement'] = df_clean['file_level_numeric'] == df_clean['post_level_numeric']
    exact_agreement = df_clean['agreement'].mean()
    df_clean['diff'] = abs(df_clean['file_level_numeric'] - df_clean['post_level_numeric'])
    within_1_agreement = (df_clean['diff'] <= 1).mean()
    total_projects = len(df_clean)
    exact_matches = df_clean['agreement'].sum()
    stats_text = f'Total Projects: {total_projects}\nExact Agreement: {exact_matches} ({exact_agreement:.1%})\nWithin ±1 Level: {within_1_agreement:.1%}'

    # Add stats text to the first figure
    fig1.axes[0].text(1.02, 0.5, stats_text, transform=fig1.axes[0].transAxes,
             verticalalignment='center', bbox=dict(boxstyle='round', facecolor='white', alpha=0.8))
    fig1.tight_layout(rect=[0, 0, 0.85, 1])

    # Create percentage-based heatmap (row-normalized)
    matrix_percentages = matrix_no_totals.div(matrix_no_totals.sum(axis=1), axis=0) * 100
    matrix_percentages = matrix_percentages.fillna(0)

    fig2 = create_heatmap(
        data=matrix_percentages,
        title='File-Based vs Post-Adoption Level Classification (Percentages)',
        xlabel='Post-Adoption Level (Activity-Based)',
        ylabel='File-Based Level (Configuration-Based)',
        fmt='.1f',
        cbar_label='Percentage of Row Total (%)',
        figsize=(16, 10)
    )

    # Add stats text to the second figure
    fig2.axes[0].text(1.02, 0.5, stats_text, transform=fig2.axes[0].transAxes,
             verticalalignment='center', bbox=dict(boxstyle='round', facecolor='white', alpha=0.8))
    fig2.tight_layout(rect=[0, 0, 0.85, 1])

    return [fig1, fig2] # Return a list of figures
