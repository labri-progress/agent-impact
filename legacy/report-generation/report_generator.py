import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import os
import sys
import subprocess

from plotting_utils import (
    create_bar_plot,
    create_boxplot,
    create_violin_plot,
    create_stacked_bar_plot,
    create_line_plot,
    create_stacked_area_plot,
    create_scatter_plot,
    create_heatmap,
    create_subplot_grid,
    apply_categorical_order,
    add_stats_annotation,
    get_color_for_significance,
    adjust_color_by_effect_size,
    cliffs_delta
)
from data_processing import (
    load_and_clean_data,
    coalesce_columns,
    apply_all_classifications,
    find_columns_by_prefix,
    get_significant_languages,
    get_all_languages_from_df
)
from maturity_plots import (
    create_adoption_by_maturity_plot_rg,
    create_contributors_by_maturity_plot_rg,
    create_adoption_breakdown_by_maturity_plot_rg,
    create_adopter_comparison_by_maturity_plots_rg,
)
from timeline_plots import (
    create_cumulative_adoption_timeline_plot_rg,
    create_overall_adoption_timeline_plot_rg,
    create_adoption_timeline_by_maturity_plot_rg,
    create_stacked_adoption_by_maturity_plot_rg,
    create_adoption_timeline_per_tool_plot_rg,
)
from commit_plots import (
    create_overall_vs_recent_adoption_plot_rg,
    create_commit_ratio_comparison_plot_rg,
    create_commit_ratio_difference_plot_rg,
    create_adoption_levels_comparison_matrix_rg,
)
from general_plots import (
    create_stargazers_vs_forks_plot_rg,
    create_age_distribution_plot_rg,
    create_adoption_by_topic_plot_rg,
    create_adoption_by_language_plot_rg,
    create_adoption_vs_frequency_topic_plot_rg,
    create_adoption_vs_frequency_language_plot_rg,
)
from per_tool_overall_plots import (
    create_per_tool_adoption_breakdown_grid_plot_rg,
    create_per_tool_adoption_breakdown_stacked_bar_plot_rg,
)
from overall_commit_plots import (
    create_ai_commit_ratio_distribution_plot_rg,
    create_average_commit_volume_plot_rg,
    create_ai_vs_human_contribution_ratio_plot_rg,
    create_contribution_by_file_type_plot_rg,
    create_metric_distribution_plot_rg,
    create_human_authors_using_ai_ratio_plot_rg,
    create_ai_vs_human_contribution_ratio_boxplot_rg,
    create_contribution_by_file_type_boxplot_rg,
    create_ai_ratio_distribution_by_metric_plot_rg,
)


def generate_report(df: pd.DataFrame, output_pdf_path: str, plots_to_include: str = None,
                    filter_repos: str = None, active_month: int = None):
    """
    Generates a multi-page PDF report with various visualizations.

    Args:
        df (pd.DataFrame): The input DataFrame containing the data.
        output_pdf_path (str): The path to save the output PDF.
        plots_to_include (str, optional): Comma-separated list of plot names (or partial names) to include. Defaults to None.
        filter_repos (str, optional): Comma-separated list of repository names to filter. Defaults to None.
        active_month (int, optional): Filter repositories by last commit date. Defaults to None.
    """

    plots_generated = 0
    all_plots_config = [
        ("1-Adoption by Maturity", create_adoption_by_maturity_plot_rg, ['repository_maturity_level', 'uses_any_tool']),
        ("2-Adoption Breakdown by Maturity (Commit-Based)", lambda data: create_adoption_breakdown_by_maturity_plot_rg(data, adoption_level_column='post_adoption_level_name'), ['repository_maturity_level', 'post_adoption_level_name']),
        ("2a-Adoption Breakdown by Maturity (File-Based)", lambda data: create_adoption_breakdown_by_maturity_plot_rg(data, adoption_level_column='file_adoption_level_name'), ['repository_maturity_level', 'file_adoption_level_name']),
        ("3-Cumulative Adoption Timeline", create_cumulative_adoption_timeline_plot_rg, []),
        ("4-Overall Adoption Timeline", create_overall_adoption_timeline_plot_rg, ['unified_adoption_date']),
        ("5-Adoption Timeline by Maturity", create_adoption_timeline_by_maturity_plot_rg, ['repository_maturity_level', 'unified_adoption_date']),
        ("6-Stacked Adoption by Maturity", create_stacked_adoption_by_maturity_plot_rg, ['unified_adoption_date', 'repository_maturity_level']),
        ("7-Adoption Timeline per Tool", create_adoption_timeline_per_tool_plot_rg, []), # required_cols will be dynamically found
        ("8-Per-Tool File Adoption Breakdown (Grid)", lambda data: create_per_tool_adoption_breakdown_grid_plot_rg(data, adoption_level_type='file_adoption_level_name', threshold=100), []),
        ("9-Per-Tool Commit Adoption Breakdown (Grid)", lambda data: create_per_tool_adoption_breakdown_grid_plot_rg(data, adoption_level_type='post_adoption_level_name', threshold=100), []),
        ("10-Per-Tool File Adoption Breakdown (Stacked Bar)", lambda data: create_per_tool_adoption_breakdown_stacked_bar_plot_rg(data, adoption_level_type='file_adoption_level_name', threshold=100), []),
        ("11-Per-Tool Commit Adoption Breakdown (Stacked Bar)", lambda data: create_per_tool_adoption_breakdown_stacked_bar_plot_rg(data, adoption_level_type='post_adoption_level_name', threshold=100), []),
        ("22-Adopter vs Non-Adopter Comparison: Veteran", lambda data: create_adopter_comparison_by_maturity_plots_rg(data, 'Veteran'), ['repository_maturity_level', 'uses_any_tool', 'contributors', 'total_pull_requests', 'total_issues', 'age_years', 'commits', 'code_lines', 'branches', 'releases', 'forks', 'watchers', 'stargazers']),
        ("23-Adopter vs Non-Adopter Comparison: Mature", lambda data: create_adopter_comparison_by_maturity_plots_rg(data, 'Mature'), ['repository_maturity_level', 'uses_any_tool', 'contributors', 'total_pull_requests', 'total_issues', 'age_years', 'commits', 'code_lines', 'branches', 'releases', 'forks', 'watchers', 'stargazers']),
        ("24-Adopter vs Non-Adopter Comparison: Established", lambda data: create_adopter_comparison_by_maturity_plots_rg(data, 'Established'), ['repository_maturity_level', 'uses_any_tool', 'contributors', 'total_pull_requests', 'total_issues', 'age_years', 'commits', 'code_lines', 'branches', 'releases', 'forks', 'watchers', 'stargazers']),
        ("25-Adopter vs Non-Adopter Comparison: Developing", lambda data: create_adopter_comparison_by_maturity_plots_rg(data, 'Developing'), ['repository_maturity_level', 'uses_any_tool', 'contributors', 'total_pull_requests', 'total_issues', 'age_years', 'commits', 'code_lines', 'branches', 'releases', 'forks', 'watchers', 'stargazers']),
        ("26-Adopter vs Non-Adopter Comparison: Rising Star", lambda data: create_adopter_comparison_by_maturity_plots_rg(data, 'Rising Star'), ['repository_maturity_level', 'uses_any_tool', 'contributors', 'total_pull_requests', 'total_issues', 'age_years', 'commits', 'code_lines', 'branches', 'releases', 'forks', 'watchers', 'stargazers']),
        ("27-Adopter vs Non-Adopter Comparison: Experimental", lambda data: create_adopter_comparison_by_maturity_plots_rg(data, 'Experimental'), ['repository_maturity_level', 'uses_any_tool', 'contributors', 'total_pull_requests', 'total_issues', 'age_years', 'commits', 'code_lines', 'branches', 'releases', 'forks', 'watchers', 'stargazers']),
        ("28-Contributors by Maturity", create_contributors_by_maturity_plot_rg, ['repository_maturity_level', 'contributors']),
        ("19-Overall vs Recent Adoption", create_overall_vs_recent_adoption_plot_rg, ['post_adoption_level_name', 'recent_adoption_level_name', 'unified_adoption_date', 'recent_period_start_date', 'ai_commit_ratio_since_adoption']),
        ("20-Commit Ratio Comparison", create_commit_ratio_comparison_plot_rg, ['ai_commit_ratio_since_adoption', 'ai_commit_ratio_recent', 'unified_adoption_date', 'recent_period_start_date']),
        ("21-Commit Ratio Difference", create_commit_ratio_difference_plot_rg, ['unified_adoption_date', 'recent_period_start_date', 'ai_commit_ratio_since_adoption', 'ai_commit_ratio_recent']),
        ("31-Adoption Levels Comparison Matrix", create_adoption_levels_comparison_matrix_rg, ['file_adoption_level', 'post_adoption_level']),
        ("12-Adoption by Topic", lambda data: create_adoption_by_topic_plot_rg(data, exclude_experimental=False), ['topics', 'uses_any_tool']),
        ("13-Adoption vs. Frequency (Topics)", create_adoption_vs_frequency_topic_plot_rg, ['topics', 'uses_any_tool', 'estimated_numerical_intensity']),
        ("14-Adoption by Topic (Non-Experimental)", lambda data: create_adoption_by_topic_plot_rg(data, exclude_experimental=True), ['topics', 'uses_any_tool', 'post_adoption_level_name']),
        ("15-Adoption by Language", lambda data: create_adoption_by_language_plot_rg(data), ['languages', 'uses_any_tool']),
        ("17-Adoption vs. Frequency (Languages)", create_adoption_vs_frequency_language_plot_rg, ['languages', 'uses_any_tool', 'estimated_numerical_intensity']),
        ("18-Adoption by Language (Non-Experimental)", lambda data: create_adoption_by_language_plot_rg(data, exclude_experimental=True), ['languages', 'uses_any_tool', 'post_adoption_level_name']),
        ("29-Stargazers vs Forks", create_stargazers_vs_forks_plot_rg, ['stargazers', 'forks', 'uses_any_tool']),
        ("30-Age Distribution", create_age_distribution_plot_rg, ['age_years']),
        ("Overall Commit Metrics - AI Commit Ratio Distribution", create_ai_commit_ratio_distribution_plot_rg, ['post_adoption_level_name', 'AI_commit_ratio']),
        ("Overall Commit Metrics - Average Commit Volume", create_average_commit_volume_plot_rg, ['post_adoption_level_name', 'human_commit_count', 'AI_commit_count']),
        ("Overall Commit Metrics - Human Authors Using AI Ratio", create_human_authors_using_ai_ratio_plot_rg, ['post_adoption_level_name', 'human_authors_using_ai_ratio']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio (Lines Added)", lambda data: create_ai_vs_human_contribution_ratio_plot_rg(data, 'added_lines', 'Lines Added'), ['human_added_lines', 'AI_added_lines', 'total_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio Distribution (Lines Added)", lambda data: create_ai_vs_human_contribution_ratio_boxplot_rg(data, 'added_lines', 'Lines Added'), ['human_added_lines', 'AI_added_lines', 'total_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type (Lines Added)", lambda data: create_contribution_by_file_type_plot_rg(data, 'added_lines', 'Lines Added'), ['AI_source_code_added_lines', 'human_source_code_added_lines', 'AI_documentation_added_lines', 'human_documentation_added_lines', 'AI_configuration_added_lines', 'human_configuration_added_lines', 'AI_build_added_lines', 'human_build_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type Boxplot (Lines Added)", lambda data: create_contribution_by_file_type_boxplot_rg(data, 'added_lines', 'Lines Added'), ['AI_source_code_added_lines', 'human_source_code_added_lines', 'AI_documentation_added_lines', 'human_documentation_added_lines', 'AI_configuration_added_lines', 'human_configuration_added_lines', 'AI_build_added_lines', 'human_build_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Source Code Lines Added Distribution", lambda data: create_metric_distribution_plot_rg(data, 'source_code', 'added_lines', 'Lines Added'), ['AI_source_code_added_lines', 'human_source_code_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Test Code Lines Added Distribution", lambda data: create_metric_distribution_plot_rg(data, 'test', 'added_lines', 'Lines Added'), ['AI_test_added_lines', 'human_test_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Documentation Lines Added Distribution", lambda data: create_metric_distribution_plot_rg(data, 'documentation', 'added_lines', 'Lines Added'), ['AI_documentation_added_lines', 'human_documentation_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio (Lines Deleted)", lambda data: create_ai_vs_human_contribution_ratio_plot_rg(data, 'deleted_lines', 'Lines Deleted'), ['human_deleted_lines', 'AI_deleted_lines', 'total_deleted_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio Distribution (Lines Deleted)", lambda data: create_ai_vs_human_contribution_ratio_boxplot_rg(data, 'deleted_lines', 'Lines Deleted'), ['human_deleted_lines', 'AI_deleted_lines', 'total_deleted_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type (Lines Deleted)", lambda data: create_contribution_by_file_type_plot_rg(data, 'deleted_lines', 'Lines Deleted'), ['AI_source_code_deleted_lines', 'human_source_code_deleted_lines', 'AI_documentation_deleted_lines', 'human_documentation_deleted_lines', 'AI_configuration_deleted_lines', 'human_configuration_deleted_lines', 'AI_build_deleted_lines', 'human_build_deleted_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type Boxplot (Lines Deleted)", lambda data: create_contribution_by_file_type_boxplot_rg(data, 'deleted_lines', 'Lines Deleted'), ['AI_source_code_deleted_lines', 'human_source_code_deleted_lines', 'AI_documentation_deleted_lines', 'human_documentation_deleted_lines', 'AI_configuration_deleted_lines', 'human_configuration_deleted_lines', 'AI_build_deleted_lines', 'human_build_deleted_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Source Code Lines Deleted Distribution", lambda data: create_metric_distribution_plot_rg(data, 'source_code', 'deleted_lines', 'Lines Deleted'), ['AI_source_code_deleted_lines', 'human_source_code_deleted_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio (Files Added)", lambda data: create_ai_vs_human_contribution_ratio_plot_rg(data, 'files_added', 'Files Added'), ['human_files_added', 'AI_files_added', 'total_files_added', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio Distribution (Files Added)", lambda data: create_ai_vs_human_contribution_ratio_boxplot_rg(data, 'files_added', 'Files Added'), ['human_files_added', 'AI_files_added', 'total_files_added', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type (Files Added)", lambda data: create_contribution_by_file_type_plot_rg(data, 'files_added', 'Files Added'), ['AI_source_code_files_added', 'human_source_code_files_added', 'AI_documentation_files_added', 'human_documentation_files_added', 'AI_configuration_files_added', 'human_configuration_files_added', 'AI_build_files_added', 'human_build_files_added', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type Boxplot (Files Added)", lambda data: create_contribution_by_file_type_boxplot_rg(data, 'files_added', 'Files Added'), ['AI_source_code_files_added', 'human_source_code_files_added', 'AI_documentation_files_added', 'human_documentation_files_added', 'AI_configuration_files_added', 'human_configuration_files_added', 'AI_build_files_added', 'human_build_files_added', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio (Files Deleted)", lambda data: create_ai_vs_human_contribution_ratio_plot_rg(data, 'files_deleted', 'Files Deleted'), ['human_files_deleted', 'AI_files_deleted', 'total_files_deleted', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio Distribution (Files Deleted)", lambda data: create_ai_vs_human_contribution_ratio_boxplot_rg(data, 'files_deleted', 'Files Deleted'), ['human_files_deleted', 'AI_files_deleted', 'total_files_deleted', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type (Files Deleted)", lambda data: create_contribution_by_file_type_plot_rg(data, 'files_deleted', 'Files Deleted'), ['AI_source_code_files_deleted', 'human_source_code_files_deleted', 'AI_documentation_files_deleted', 'human_documentation_files_deleted', 'AI_configuration_files_deleted', 'human_configuration_files_deleted', 'AI_build_files_deleted', 'human_build_files_deleted', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type Boxplot (Files Deleted)", lambda data: create_contribution_by_file_type_boxplot_rg(data, 'files_deleted', 'Files Deleted'), ['AI_source_code_files_deleted', 'human_source_code_files_deleted', 'AI_documentation_files_deleted', 'human_documentation_files_deleted', 'AI_configuration_files_deleted', 'human_configuration_files_deleted', 'AI_build_files_deleted', 'human_build_files_deleted', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio (Files Modified)", lambda data: create_ai_vs_human_contribution_ratio_plot_rg(data, 'files_modified', 'Files Modified'), ['human_files_modified', 'AI_files_modified', 'total_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio Distribution (Files Modified)", lambda data: create_ai_vs_human_contribution_ratio_boxplot_rg(data, 'files_modified', 'Files Modified'), ['human_files_modified', 'AI_files_modified', 'total_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type (Files Modified)", lambda data: create_contribution_by_file_type_plot_rg(data, 'files_modified', 'Files Modified'), ['AI_source_code_files_modified', 'human_source_code_files_modified', 'AI_documentation_files_modified', 'human_documentation_files_modified', 'AI_configuration_files_modified', 'human_configuration_files_modified', 'AI_build_files_modified', 'human_build_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type Boxplot (Files Modified)", lambda data: create_contribution_by_file_type_boxplot_rg(data, 'files_modified', 'Files Modified'), ['AI_source_code_files_modified', 'human_source_code_files_modified', 'AI_documentation_files_modified', 'human_documentation_files_modified', 'AI_configuration_files_modified', 'human_configuration_files_modified', 'AI_build_files_modified', 'human_build_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI Ratio Distribution by Metric (Overall)", lambda data: create_ai_ratio_distribution_by_metric_plot_rg(data, 'overall', 'Overall'), ['AI_ratio_added_lines', 'AI_ratio_deleted_lines', 'AI_ratio_files_added', 'AI_ratio_files_deleted', 'AI_ratio_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI Ratio Distribution by Metric (Source Code)", lambda data: create_ai_ratio_distribution_by_metric_plot_rg(data, 'source_code', 'Source Code'), ['AI_ratio_source_code_added_lines', 'AI_ratio_source_code_deleted_lines', 'AI_ratio_source_code_files_added', 'AI_ratio_source_code_files_deleted', 'AI_ratio_source_code_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI Ratio Distribution by Metric (Documentation)", lambda data: create_ai_ratio_distribution_by_metric_plot_rg(data, 'documentation', 'Documentation'), ['AI_ratio_documentation_added_lines', 'AI_ratio_documentation_deleted_lines', 'AI_ratio_documentation_files_added', 'AI_ratio_documentation_files_deleted', 'AI_ratio_documentation_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI Ratio Distribution by Metric (Build)", lambda data: create_ai_ratio_distribution_by_metric_plot_rg(data, 'build', 'Build'), ['AI_ratio_build_added_lines', 'AI_ratio_build_deleted_lines', 'AI_ratio_build_files_added', 'AI_ratio_build_files_deleted', 'AI_ratio_build_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI Ratio Distribution by Metric (Configuration)", lambda data: create_ai_ratio_distribution_by_metric_plot_rg(data, 'configuration', 'Configuration'), ['AI_ratio_configuration_added_lines', 'AI_ratio_configuration_deleted_lines', 'AI_ratio_configuration_files_added', 'AI_ratio_configuration_files_deleted', 'AI_ratio_configuration_files_modified', 'post_adoption_level_name']),
    ]

    plots_to_generate = all_plots_config
    if plots_to_include:
        included_plot_names = [name.strip().lower() for name in plots_to_include.split(',')]
        plots_to_generate = [
            (name, plot_func, required_cols)
            for name, plot_func, required_cols in all_plots_config
            if any(inc_name in name.lower() for inc_name in included_plot_names)
        ]
        if not plots_to_generate:
            print(f"Warning: No plots matched the include criteria: {plots_to_include}. No plots will be generated.")
            return # Exit if no plots to generate

    with PdfPages(output_pdf_path) as pdf:
        for name, plot_func, required_cols in plots_to_generate:
            # For per-tool plots, we need to dynamically find all adoption columns
            if name == "Adoption Timeline per Tool":
                required_cols = find_columns_by_prefix(df, 'adoption_')

            missing_cols = [col for col in required_cols if col not in df.columns]
            if missing_cols:
                print(f"Skipping '{name}' plot due to missing columns: {missing_cols}")
                continue

            # Create a temporary dataframe for the plot, dropping rows with missing data in required columns
            plot_df = df.dropna(subset=required_cols).copy() if required_cols else df.copy()

            if plot_df.empty:
                print(f"Skipping '{name}' plot because no data was left after cleaning.")
                continue

            print(f"Generating '{name}' plot...")
            
            # Call the plot function and capture the figure
            fig = plot_func(data=plot_df)

            # Some plot functions might return False if they skip themselves (e.g., due to filtering)
            if fig is False:
                plt.close() # Ensure any created figure is closed
                continue

            if fig is not None:
                if isinstance(fig, list):
                    for individual_fig in fig:
                        if individual_fig is not None:
                            pdf.savefig(individual_fig, bbox_inches='tight')
                            plt.close(individual_fig)
                            plots_generated += 1
                else:
                    pdf.savefig(fig, bbox_inches='tight') # Use bbox_inches to prevent legend cutoff
                    plt.close(fig) # Close the figure to free memory
                    plots_generated += 1
            else:
                print(f"Warning: Plot function for '{name}' did not return a figure.")

    if plots_generated > 0:
        print(f"{plots_generated} visualization(s) saved to {output_pdf_path}")

        # Automatically open the PDF
        try:
            if sys.platform == "win32":
                os.startfile(output_pdf_path)
            elif sys.platform == "darwin":
                subprocess.run(["open", output_pdf_path], check=True)
            else:
                subprocess.run(["xdg-open", output_pdf_path], check=True)
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            print(f"Could not automatically open the PDF. Please open it manually: {output_pdf_path}")
            print(f"Error: {e}")
    else:
        print("No visualizations were generated due to missing data.")
        # Clean up empty PDF file if it was created
        if os.path.exists(output_pdf_path) and plots_generated == 0:
            os.remove(output_pdf_path)