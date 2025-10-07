import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import json
import numpy as np

from plotting_utils import (
    create_scatter_plot,
    create_bar_plot,
    create_boxplot,
    create_line_plot,
    create_stacked_bar_plot,
    apply_categorical_order
)
from data_processing import (
    get_significant_languages,
    get_all_languages_from_df
)

def create_stargazers_vs_forks_plot_rg(data: pd.DataFrame):
    """Report-generation version: Plot stargazers vs. forks, colored by tool adoption."""
    df = data
    fig = create_scatter_plot(
        data=df,
        x='stargazers',
        y='forks',
        hue='uses_any_tool',
        title='Stargazers vs. Forks by AI Tool Adoption',
        xlabel='Stargazers (log scale)',
        ylabel='Forks (log scale)',
        x_scale='log',
        y_scale='log',
        alpha=0.6,
        palette='magma',
        legend_title='Uses AI Tool'
    )
    return fig

def create_age_distribution_plot_rg(data: pd.DataFrame):
    """Report-generation version: Plot the distribution of repository age."""
    df = data
    plt.figure(figsize=(12, 7))
    sns.histplot(df['age_years'], bins=30, kde=True)
    plt.title('Distribution of Repository Age (in years)')
    plt.xlabel('Age in Years')
    plt.ylabel('Frequency')
    plt.tight_layout()
    return plt.gcf()

def create_adoption_by_topic_plot_rg(data: pd.DataFrame, threshold=500, exclude_experimental=False):
    """Report-generation version: Plots AI adoption percentage for the most and least adopted common topics."""
    df = data
    plot_title_suffix = " (Excluding Experimental Adopters)" if exclude_experimental else ""
    adoption_col = 'uses_any_tool'

    if exclude_experimental:
        if 'post_adoption_level_name' not in df.columns:
            print("Skipping plot: 'post_adoption_level_name' column is required to exclude experimental adopters.")
            return False
        adoption_col = 'uses_tool_non_experimental'
        df = df.copy()
        df[adoption_col] = df['uses_any_tool'] & (~df['post_adoption_level_name'].str.contains("Experimental", na=False))

    if 'topics' not in df.columns or 'uses_any_tool' not in df.columns:
        print("Skipping 'Adoption by Topic' plot due to missing 'topics' or 'uses_any_tool' column.")
        return False

    overall_adoption_rate = df[adoption_col].mean() * 100

    df_topics = df.dropna(subset=['topics']).copy()
    df_topics['topics'] = df_topics['topics'].str.split(';')
    df_exploded = df_topics.explode('topics')
    df_exploded['topics'] = df_exploded['topics'].str.strip()
    df_exploded = df_exploded[df_exploded['topics'] != '']

    if 'languages' in df.columns:
        all_languages = get_all_languages_from_df(df)
        df_exploded = df_exploded[~df_exploded['topics'].str.lower().isin(all_languages)]

    topic_counts = df_exploded['topics'].value_counts()
    common_topics = topic_counts[topic_counts >= threshold].index

    adoption_by_topic = df_exploded[df_exploded['topics'].isin(common_topics)].groupby('topics')[adoption_col].mean().mul(100)

    top_30 = adoption_by_topic.sort_values(ascending=False).head(30)
    bottom_30 = adoption_by_topic.sort_values(ascending=True).head(30)

    fig, axes = plt.subplots(1, 2, figsize=(22, 14))
    fig.suptitle(f'AI Adoption Percentage by Project Topic (Topics with >{threshold} projects){plot_title_suffix}', fontsize=18)

    sns.barplot(x=top_30.values, y=top_30.index, ax=axes[0], palette='summer', hue=top_30.index, legend=False)
    axes[0].set_title('Top 30 Topics by AI Adoption Rate', fontsize=14)
    axes[0].set_xlabel('Adoption Percentage (%)', fontsize=12)
    axes[0].set_ylabel('Topic', fontsize=12)
    axes[0].set_xlim(0, 100)
    axes[0].axvline(overall_adoption_rate, color='red', linestyle='--', linewidth=2, label=f'Overall Adoption ({overall_adoption_rate:.1f}%)')
    axes[0].legend()

    sns.barplot(x=bottom_30.values, y=bottom_30.index, ax=axes[1], palette='autumn', hue=bottom_30.index, legend=False)
    axes[1].set_title('Bottom 30 Topics by AI Adoption Rate', fontsize=14)
    axes[1].set_xlabel('Adoption Percentage (%)', fontsize=12)
    axes[1].set_ylabel(None)
    axes[1].set_xlim(0, 100)
    axes[1].axvline(overall_adoption_rate, color='red', linestyle='--', linewidth=2, label=f'Overall Adoption ({overall_adoption_rate:.1f}%)')
    axes[1].legend()

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    return fig

def create_adoption_by_language_plot_rg(data: pd.DataFrame, min_projects_threshold=250, min_percentage_threshold=0.10, exclude_experimental=False):
    """Report-generation version: Plots AI adoption percentage for the most and least adopted common languages."""
    df = data
    plot_title_suffix = " (Excluding Experimental Adopters)" if exclude_experimental else ""
    adoption_col = 'uses_any_tool'

    if exclude_experimental:
        if 'post_adoption_level_name' not in df.columns:
            print("Skipping plot: 'post_adoption_level_name' column is required to exclude experimental adopters.")
            return False
        adoption_col = 'uses_tool_non_experimental'
        df = df.copy()
        df[adoption_col] = df['uses_any_tool'] & (~df['post_adoption_level_name'].str.contains("Experimental", na=False))

    if 'languages' not in df.columns or 'uses_any_tool' not in df.columns:
        print("Skipping 'Adoption by Language' plot due to missing 'languages' or 'uses_any_tool' column.")
        return False

    overall_adoption_rate = df[adoption_col].mean() * 100

    df_lang = df.copy()
    df_lang['significant_languages'] = df_lang.apply(lambda row: get_significant_languages(row, min_percentage_threshold), axis=1)
    df_exploded = df_lang.explode('significant_languages').dropna(subset=['significant_languages'])
    df_exploded = df_exploded[df_exploded['significant_languages'] != '']

    language_counts = df_exploded['significant_languages'].value_counts()
    common_languages = language_counts[language_counts >= min_projects_threshold].index

    adoption_by_language = df_exploded[df_exploded['significant_languages'].isin(common_languages)].groupby('significant_languages')[adoption_col].mean().mul(100)

    top_30 = adoption_by_language.sort_values(ascending=False).head(20)
    bottom_30 = adoption_by_language.sort_values(ascending=True).head(20)

    fig, axes = plt.subplots(1, 2, figsize=(22, 14))
    fig.suptitle(f'AI Adoption Rate by Programming Language (>{min_percentage_threshold:.0%} of repo, >{min_projects_threshold} projects){plot_title_suffix}', fontsize=18)

    sns.barplot(x=top_30.values, y=top_30.index, ax=axes[0], palette='coolwarm', hue=top_30.index, legend=False)
    axes[0].set_title('Top 30 Languages by AI Adoption Rate', fontsize=14)
    axes[0].set_xlabel('Adoption Percentage (%)', fontsize=12)
    axes[0].set_ylabel('Language', fontsize=12)
    axes[0].set_xlim(0, 100)
    axes[0].axvline(overall_adoption_rate, color='red', linestyle='--', linewidth=2, label=f'Overall Adoption ({overall_adoption_rate:.1f}%)')
    axes[0].legend()

    sns.barplot(x=bottom_30.values, y=bottom_30.index, ax=axes[1], palette='viridis_r', hue=bottom_30.index, legend=False)
    axes[1].set_title('Bottom 30 Languages by AI Adoption Rate', fontsize=14)
    axes[1].set_xlabel('Adoption Percentage (%)', fontsize=12)
    axes[1].set_ylabel(None)
    axes[1].set_xlim(0, 100)
    axes[1].axvline(overall_adoption_rate, color='red', linestyle='--', linewidth=2, label=f'Overall Adoption ({overall_adoption_rate:.1f}%)')
    axes[1].legend()

    plt.tight_layout(rect=[0, 0, 1, 0.96])
    return fig

def create_adoption_vs_frequency_topic_plot_rg(data: pd.DataFrame, threshold=100):
    """
    Report-generation version: Plots a scatter plot of topic adoption rate vs. frequency in projects.
    Labels are added to each point, with an attempt to prevent overlap.
    """
    df = data
    if 'topics' not in df.columns or 'uses_any_tool' not in df.columns or 'estimated_numerical_intensity' not in df.columns:
        print("Skipping 'Adoption vs. Frequency (Topics)' plot due to missing 'topics', 'uses_any_tool', or 'estimated_numerical_intensity' column.")
        return False

    overall_adoption_rate = df['uses_any_tool'].mean() * 100

    df_topics = df.dropna(subset=['topics']).copy()
    df_topics['topics'] = df_topics['topics'].str.split(';')
    df_exploded = df_topics.explode('topics')
    df_exploded['topics'] = df_exploded['topics'].str.strip()
    df_exploded = df_exploded[df_exploded['topics'] != '']

    if 'languages' in df.columns:
        all_languages = get_all_languages_from_df(df)
        df_exploded = df_exploded[~df_exploded['topics'].str.lower().isin(all_languages)]

    topic_frequency = df_exploded.groupby('topics').size().reset_index(name='frequency')
    topic_adoption = df_exploded.groupby('topics')['uses_any_tool'].mean().mul(100).reset_index(name='adoption_rate')
    adopters_exploded = df_exploded[df_exploded['uses_any_tool'] == True].copy()
    topic_intensity = adopters_exploded.groupby('topics')['estimated_numerical_intensity'].mean().reset_index(name='avg_intensity')

    merged_data = pd.merge(topic_frequency, topic_adoption, on='topics')
    merged_data = pd.merge(merged_data, topic_intensity, on='topics', how='left')
    merged_data['avg_intensity'] = merged_data['avg_intensity'].fillna(0)
    merged_data = merged_data[merged_data['frequency'] >= threshold]

    if merged_data.empty:
        print(f"Skipping 'Adoption vs. Frequency (Topics)' plot: No topics met the frequency threshold of {threshold}.")
        return False

    min_intensity = merged_data['avg_intensity'].min()
    max_intensity = merged_data['avg_intensity'].max()

    if max_intensity == min_intensity:
        merged_data['bubble_size'] = 50
    else:
        merged_data['bubble_size'] = 10 + (merged_data['avg_intensity'] - min_intensity) / (max_intensity - min_intensity) * 290

    fig = create_scatter_plot(
        data=merged_data,
        x='adoption_rate',
        y='frequency',
        hue='topics',
        size='bubble_size',
        title=f'AI Adoption Rate vs. Project Frequency for Topics (Frequency >= {threshold}) \nBubble size by Average Adoption Intensity (Adopters Only)',
        xlabel='AI Adoption Rate (%)',
        ylabel='Number of Projects (Frequency)',
        x_scale='linear',
        y_scale='log',
        sizes=(10, 300),
        legend_title=None, # Legend is handled by text labels
        alpha=0.7
    )

    ax = fig.axes[0] # Get the main axes from the figure
    texts = []
    for i, row in merged_data.iterrows():
        texts.append(ax.text(row['adoption_rate'], row['frequency'], row['topics'], fontsize=9))

    # Add overall adoption rate line
    ax.axvline(overall_adoption_rate, color='red', linestyle='--', linewidth=2, label=f'Overall Adoption ({overall_adoption_rate:.1f}%)')
    ax.legend()

    plt.tight_layout()
    return fig

def create_adoption_vs_frequency_language_plot_rg(data: pd.DataFrame, min_projects_threshold=100, min_percentage_threshold=0.05):
    """
    Report-generation version: Plots a scatter plot of language adoption rate vs. frequency in projects.
    Labels are added to each point, with an attempt to prevent overlap.
    """
    df = data
    if 'languages' not in df.columns or 'uses_any_tool' not in df.columns or 'estimated_numerical_intensity' not in df.columns:
        print("Skipping 'Adoption vs. Frequency (Languages)' plot due to missing 'languages', 'uses_any_tool', or 'estimated_numerical_intensity' column.")
        return False

    overall_adoption_rate = df['uses_any_tool'].mean() * 100

    df_lang = df.copy()
    df_lang['significant_languages'] = df_lang.apply(lambda row: get_significant_languages(row, min_percentage_threshold), axis=1)
    df_exploded = df_lang.explode('significant_languages').dropna(subset=['significant_languages'])
    df_exploded = df_exploded[df_exploded['significant_languages'] != '']

    language_frequency = df_exploded.groupby('significant_languages').size().reset_index(name='frequency')
    language_adoption = df_exploded.groupby('significant_languages')['uses_any_tool'].mean().mul(100).reset_index(name='adoption_rate')
    adopters_exploded = df_exploded[df_exploded['uses_any_tool'] == True].copy()
    language_intensity = adopters_exploded.groupby('significant_languages')['estimated_numerical_intensity'].mean().reset_index(name='avg_intensity')

    merged_data = pd.merge(language_frequency, language_adoption, on='significant_languages')
    merged_data = pd.merge(merged_data, language_intensity, on='significant_languages', how='left')
    merged_data['avg_intensity'] = merged_data['avg_intensity'].fillna(0)
    merged_data = merged_data[merged_data['frequency'] >= min_projects_threshold]

    if merged_data.empty:
        print(f"Skipping 'Adoption vs. Frequency (Languages)' plot: No languages met the frequency threshold of {min_projects_threshold}.")
        return False

    min_intensity = merged_data['avg_intensity'].min()
    max_intensity = merged_data['avg_intensity'].max()

    if max_intensity == min_intensity:
        merged_data['bubble_size'] = 50
    else:
        merged_data['bubble_size'] = 10 + (merged_data['avg_intensity'] - min_intensity) / (max_intensity - min_intensity) * 290

    fig = create_scatter_plot(
        data=merged_data,
        x='adoption_rate',
        y='frequency',
        hue='significant_languages',
        size='bubble_size',
        title=f'AI Adoption Rate vs. Project Frequency for Languages (Frequency >= {min_projects_threshold}) \nBubble size by Average Adoption Intensity (Adopters Only)',
        xlabel='AI Adoption Rate (%)',
        ylabel='Number of Projects (Frequency)',
        x_scale='linear',
        y_scale='log',
        sizes=(10, 300),
        legend_title=None, # Legend is handled by text labels
        alpha=0.7
    )

    ax = fig.axes[0]
    texts = []
    for i, row in merged_data.iterrows():
        texts.append(ax.text(row['adoption_rate'], row['frequency'], row['significant_languages'], fontsize=9))

    ax.axvline(overall_adoption_rate, color='red', linestyle='--', linewidth=2, label=f'Overall Adoption ({overall_adoption_rate:.1f}%)')
    ax.legend()

    plt.tight_layout()
    return fig
