# reports/repo_properties_report.py

import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import argparse
from pathlib import Path
import json
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
import platform
import os
from typing import Optional, Set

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
            os.startfile(str(output_path))
        elif platform.system() == "Linux":
            os.system(f"xdg-open '{output_path}'")
        print("🔓 PDF opened automatically.")
    except Exception as e:
        print(f"📄 Could not open PDF automatically. You can open it at: {e}")


def load_and_merge_data(metrics_file: Path, repo_info_file: Path) -> pd.DataFrame:
    """
    Loads project metrics and repo info, then merges them on github_url.
    """
    print(f"Loading metrics from {metrics_file}")
    df_metrics = pd.read_csv(metrics_file)

    print(f"Loading repo info from {repo_info_file}")
    df_repo_info = pd.read_csv(repo_info_file)

    # Create github_url from name
    if 'name' in df_repo_info.columns:
        df_repo_info['github_url'] = 'https://github.com/' + df_repo_info['name']
    else:
        raise ValueError("Repo info file must contain a 'name' column.")

    # Merge
    merged_df = pd.merge(df_metrics, df_repo_info, on='github_url', how='inner')
    print(f"Merged data has {len(merged_df)} rows.")
    return merged_df


def get_significant_languages(row, min_percentage_threshold):
    if pd.isna(row['languages']):
        return []
    try:
        # The language string is a dict-like string, not always valid JSON
        # It might contain single quotes.
        lang_str = row['languages'].replace("'", '"')
        languages_dict = json.loads(lang_str)
        total_bytes = sum(languages_dict.values())
        if total_bytes == 0:
            return []
        significant_languages = [
            lang for lang, size in languages_dict.items()
            if size / total_bytes >= min_percentage_threshold
        ]
        return significant_languages
    except (json.JSONDecodeError, TypeError):
        return []


def create_adoption_vs_frequency_plot(
    data: pd.DataFrame,
    column_name: str,
    threshold: int = 100,
    processing_type: str = 'split',
    min_lang_percentage: float = 0.05,
    adoption_metric: str = 'uses_any_tool',
    intensity_metric: Optional[str] = 'estimated_numerical_intensity',
    languages_to_filter: Set[str] = set(),
    size_by_frequency: bool = False
):
    """
    Generic function to plot adoption rate vs. frequency for a given column.
    """
    df = data.copy()

    use_intensity = intensity_metric is not None

    required_cols = [adoption_metric]
    if use_intensity:
        required_cols.append(intensity_metric)

    if column_name not in df.columns:
        print(f"Skipping plot for '{column_name}' due to missing column.")
        return None
    if not all(col in df.columns for col in required_cols):
        print(f"Skipping plot for '{column_name}' due to missing required metrics columns.")
        return None

    overall_adoption_rate = df[adoption_metric].mean() * 100
    overall_adoption_std = df[adoption_metric].std() * 100

    lower_std = max(0, overall_adoption_rate - overall_adoption_std)
    upper_std = min(100, overall_adoption_rate + overall_adoption_std)

    df_exploded = None
    plot_column_name = column_name
    if processing_type == 'split':
        df_col = df.dropna(subset=[column_name]).copy()
        # handle cases where the column might be empty string or NaN which become float
        df_col[column_name] = df_col[column_name].astype(str).str.split(';')
        df_exploded = df_col.explode(column_name)
        df_exploded[column_name] = df_exploded[column_name].str.strip()
        df_exploded = df_exploded[df_exploded[column_name] != '']

        # Filter out items that are also programming languages
        if languages_to_filter:
            initial_count = len(df_exploded)
            df_exploded = df_exploded[
                ~df_exploded[column_name].str.lower().isin(languages_to_filter)
            ]
            print(f"Filtered {initial_count - len(df_exploded)} {column_name} that were also languages.")

    elif processing_type == 'language':
        plot_column_name = 'significant_languages'
        df_lang = df.copy()
        df_lang[plot_column_name] = df_lang.apply(
            lambda row: get_significant_languages(row, min_lang_percentage), axis=1
        )
        df_exploded = df_lang.explode(plot_column_name).dropna(subset=[plot_column_name])
        df_exploded = df_exploded[df_exploded[plot_column_name] != '']
    else:
        raise ValueError(f"Unknown processing type: {processing_type}")

    if df_exploded is None or df_exploded.empty:
        print(f"No data to plot for '{column_name}' after processing.")
        return None

    item_frequency = df_exploded.groupby(plot_column_name).size().reset_index(name='frequency')
    item_adoption = df_exploded.groupby(plot_column_name)[adoption_metric].mean().mul(100).reset_index(name='adoption_rate')

    merged_data = pd.merge(item_frequency, item_adoption, on=plot_column_name)

    if use_intensity:
        adopters_exploded = df_exploded[df_exploded[adoption_metric] == True].copy()
        item_intensity = adopters_exploded.groupby(plot_column_name)[intensity_metric].mean().reset_index(name='avg_intensity')
        merged_data = pd.merge(merged_data, item_intensity, on=plot_column_name, how='left')
        merged_data['avg_intensity'] = merged_data['avg_intensity'].fillna(0)
    else:
        # Uniform intensity of 1.0 when no metric is provided
        merged_data['avg_intensity'] = 1.0

    merged_data = merged_data[merged_data['frequency'] >= threshold]

    if merged_data.empty:
        print(f"Skipping plot for '{column_name}': No items met the frequency threshold of {threshold}.")
        return None

    # --- Bubble Sizing Logic ---
    if size_by_frequency:
        # Size by frequency (number of projects) with 3x radius (9x area) constraint
        min_val = merged_data['frequency'].min()
        max_val = merged_data['frequency'].max()
        MIN_BUBBLE_AREA = 50
        MAX_BUBBLE_AREA = 9 * MIN_BUBBLE_AREA # 450

        if max_val == min_val:
            # Use a mid-range value for the internal size column
            merged_data['bubble_size'] = 150
        else:
            # Normalize frequency to the internal size range (10 to 300)
            MIN_INTERNAL_SIZE = 10
            MAX_INTERNAL_SIZE = 300
            range_internal = MAX_INTERNAL_SIZE - MIN_INTERNAL_SIZE
            merged_data['bubble_size'] = MIN_INTERNAL_SIZE + (merged_data['frequency'] - min_val) / (max_val - min_val) * range_internal

        sizes_param = (MIN_BUBBLE_AREA, MAX_BUBBLE_AREA)
    else:
        # Original logic: Size by intensity
        min_intensity = merged_data['avg_intensity'].min()
        max_intensity = merged_data['avg_intensity'].max()

        if max_intensity == min_intensity:
            merged_data['bubble_size'] = 50
        else:
            merged_data['bubble_size'] = 10 + (merged_data['avg_intensity'] - min_intensity) / (max_intensity - min_intensity) * 290

        sizes_param = (50, 1000)
    # --- End Bubble Sizing Logic ---

    fig, ax = plt.subplots(figsize=(14, 10))
    sns.scatterplot(
        data=merged_data,
        x='adoption_rate',
        y='frequency',
        hue=plot_column_name,
        size='bubble_size',
        sizes=sizes_param,
        alpha=0.7,
        ax=ax,
        legend=False
    )

    ax.set_title(f'AI Adoption Rate vs. Project Frequency for {column_name.replace("_", " ").title()} (Frequency >= {threshold})', fontsize=16)
    ax.set_xlabel('AI Adoption Rate (%)', fontsize=12)
    ax.set_ylabel('Number of Projects (Frequency)', fontsize=12)
    ax.set_yscale('log')

    # Add text labels for each point
    for i, row in merged_data.iterrows():
        ax.text(row['adoption_rate'], row['frequency'], row[plot_column_name], fontsize=9)

    ax.axvline(overall_adoption_rate, color='red', linestyle='--', linewidth=2, label=f'Overall Adoption ({overall_adoption_rate:.1f}%)')

    # Add standard deviation lines
    ax.axvline(lower_std, color='gray', linestyle='--', linewidth=1, label=f'-1 Std Dev ({lower_std:.1f}%)')
    ax.axvline(upper_std, color='green', linestyle='--', linewidth=1, label=f'+1 Std Dev ({upper_std:.1f}%)')

    ax.legend()

    plt.tight_layout()
    return fig

def generate_figs(df, args, output):

    intensity_metric = args.intensity_metric
    if intensity_metric and intensity_metric.lower() == 'none':
        intensity_metric = None

    # Calculate all significant languages for filtering topics/labels
    df_lang_temp = df.copy()
    df_lang_temp['significant_languages'] = df_lang_temp.apply(
        lambda row: get_significant_languages(row, args.lang_per_threshold), axis=1
    )
    all_languages = set(df_lang_temp.explode('significant_languages')['significant_languages'].str.lower().dropna().unique())
    print(f"Found {len(all_languages)} significant languages for filtering topics/labels.")

    figures = []

    # Plot for topics
    fig_topics = create_adoption_vs_frequency_plot(
        data=df,
        column_name='topics',
        threshold=args.topic_threshold,
        processing_type='split',
        adoption_metric=args.adoption_metric,
        intensity_metric=intensity_metric,
        languages_to_filter=all_languages,
        size_by_frequency=args.size_by_frequency
    )
    if fig_topics:
        figures.append(fig_topics)

    # Plot for labels
    fig_labels = create_adoption_vs_frequency_plot(
        data=df,
        column_name='labels',
        threshold=args.label_threshold,
        processing_type='split',
        adoption_metric=args.adoption_metric,
        intensity_metric=intensity_metric,
        languages_to_filter=all_languages,
        size_by_frequency=args.size_by_frequency
    )
    if fig_labels:
        figures.append(fig_labels)

    # Plot for languages
    fig_languages = create_adoption_vs_frequency_plot(
        data=df,
        column_name='languages',
        threshold=args.lang_threshold,
        processing_type='language',
        min_lang_percentage=args.lang_per_threshold,
        adoption_metric=args.adoption_metric,
        intensity_metric=intensity_metric,
        languages_to_filter=set(), # No filtering for languages plot
        size_by_frequency=args.size_by_frequency
    )
    if fig_languages:
        figures.append(fig_languages)

    if figures:
        generate_visualization_report(figures, output)
    else:
        print("No figures were generated.")

def main():
    parser = argparse.ArgumentParser(description="Generate a report on repository properties and AI tool adoption.")
    parser.add_argument("metrics_file", type=Path, help="Path to the CSV file with project metrics.")
    parser.add_argument("repo_info_file", type=Path, help="Path to the CSV file with repo topics, languages, and labels.")
    parser.add_argument("--output", type=Path, default="repo_properties_report.pdf", help="Output PDF file name.")
    parser.add_argument("--topic-threshold", type=int, default=250, help="Minimum frequency for a topic to be plotted.")
    parser.add_argument("--label-threshold", type=int, default=250, help="Minimum frequency for a label to be plotted.")
    parser.add_argument("--lang-threshold", type=int, default=100, help="Minimum frequency for a language to be plotted.")
    parser.add_argument("--lang-per-threshold", type=float, default=0.05, help="Minimum percentage for a language to be considered significant in a project.")
    parser.add_argument("--adoption-metric", type=str, default="tool_use", help="Metric to use for adoption rate.")
    parser.add_argument("--intensity-metric", type=str, default="none", help="Metric to use for intensity (bubble size). Set to 'none' to use a uniform intensity of 1.")
    parser.add_argument("--size-by-frequency", action="store_true", help="If set, the bubble size will be proportional to the item's frequency instead of the intensity metric.")
    parser.add_argument("--second-adoption-metric", type=str, default=None, help="Optional second metric to compare against the first adoption metric in a dual-plot visualization.")

    output_path = Path("../temp/reports")

    args = parser.parse_args()

    df = load_and_merge_data(args.metrics_file, args.repo_info_file)

    if df.empty:
        print("No data after merging. Exiting.")
        return

    generate_figs(df, args, output_path / args.output)

    df_copy = df.copy()
    df_copy['tool_use'] = df_copy['tool_use'] | df_copy['ignored_tools']

    generate_figs(df_copy, args, output_path / (f"ignored_{args.output}"))

    df_copy_2 = df.copy()
    df_copy_2['tool_use'] = df_copy_2['tool_use'] | df_copy_2['ignored_tools'] | df_copy_2['commit_use']

    generate_figs(df_copy_2, args, output_path / (f"all_{args.output}"))

    args.adoption_metric = 'commit_use'
    generate_figs(df, args, output_path / f"commit_{args.output}")



if __name__ == "__main__":
    main()
