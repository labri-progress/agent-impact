import argparse
import os
import sys

from data_processing import load_and_clean_data, apply_all_classifications
from report_generator import generate_report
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

def main():
    parser = argparse.ArgumentParser(description="Generate visualizations for overall commit metrics based on AI adoption levels.")
    parser.add_argument("--input-csv", required=True, help="Path to the re-classified consolidated CSV file (e.g., overall_post-adoption_reclassified.csv).")
    parser.add_argument("--output-pdf", default="overall_commit_metrics_report.pdf", help="Path to the output PDF file.")
    parser.add_argument("--include-plots", help="Optional: Comma-separated list of plot names (or partial names) to include.")
    args = parser.parse_args()

    # Load and clean data
    df = load_and_clean_data(args.input_csv)
    if df.empty:
        sys.exit(0)

    os.makedirs(os.path.dirname(args.output_pdf), exist_ok=True)
    output_pdf_path = args.output_pdf

    all_overall_commit_plots_config = [
        ("Overall Commit Metrics - AI Commit Ratio Distribution", create_ai_commit_ratio_distribution_plot_rg, ['post_adoption_level_name', 'AI_commit_ratio']),
        ("Overall Commit Metrics - Average Commit Volume", create_average_commit_volume_plot_rg, ['post_adoption_level_name', 'human_commit_count', 'AI_commit_count']),
        ("Overall Commit Metrics - Human Authors Using AI Ratio", create_human_authors_using_ai_ratio_plot_rg, ['post_adoption_level_name', 'human_authors_using_ai_ratio']),
        
        # Lines Added
        ("Overall Commit Metrics - AI vs Human Contribution Ratio (Lines Added)", lambda df: create_ai_vs_human_contribution_ratio_plot_rg(df, 'added_lines', 'Lines Added'), ['human_added_lines', 'AI_added_lines', 'total_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio Distribution (Lines Added)", lambda df: create_ai_vs_human_contribution_ratio_boxplot_rg(df, 'added_lines', 'Lines Added'), ['human_added_lines', 'AI_added_lines', 'total_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type (Lines Added)", lambda df: create_contribution_by_file_type_plot_rg(df, 'added_lines', 'Lines Added'), ['AI_source_code_added_lines', 'human_source_code_added_lines', 'AI_documentation_added_lines', 'human_documentation_added_lines', 'AI_configuration_added_lines', 'human_configuration_added_lines', 'AI_build_added_lines', 'human_build_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type Boxplot (Lines Added)", lambda df: create_contribution_by_file_type_boxplot_rg(df, 'added_lines', 'Lines Added'), ['AI_source_code_added_lines', 'human_source_code_added_lines', 'AI_documentation_added_lines', 'human_documentation_added_lines', 'AI_configuration_added_lines', 'human_configuration_added_lines', 'AI_build_added_lines', 'human_build_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Source Code Lines Added Distribution", lambda df: create_metric_distribution_plot_rg(df, 'source_code', 'added_lines', 'Lines Added'), ['AI_source_code_added_lines', 'human_source_code_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Test Code Lines Added Distribution", lambda df: create_metric_distribution_plot_rg(df, 'test', 'added_lines', 'Lines Added'), ['AI_test_added_lines', 'human_test_added_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Documentation Lines Added Distribution", lambda df: create_metric_distribution_plot_rg(df, 'documentation', 'added_lines', 'Lines Added'), ['AI_documentation_added_lines', 'human_documentation_added_lines', 'post_adoption_level_name']),

        # Lines Deleted
        ("Overall Commit Metrics - AI vs Human Contribution Ratio (Lines Deleted)", lambda df: create_ai_vs_human_contribution_ratio_plot_rg(df, 'deleted_lines', 'Lines Deleted'), ['human_deleted_lines', 'AI_deleted_lines', 'total_deleted_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio Distribution (Lines Deleted)", lambda df: create_ai_vs_human_contribution_ratio_boxplot_rg(df, 'deleted_lines', 'Lines Deleted'), ['human_deleted_lines', 'AI_deleted_lines', 'total_deleted_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type (Lines Deleted)", lambda df: create_contribution_by_file_type_plot_rg(df, 'deleted_lines', 'Lines Deleted'), ['AI_source_code_deleted_lines', 'human_source_code_deleted_lines', 'AI_documentation_deleted_lines', 'human_documentation_deleted_lines', 'AI_configuration_deleted_lines', 'human_configuration_deleted_lines', 'AI_build_deleted_lines', 'human_build_deleted_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type Boxplot (Lines Deleted)", lambda df: create_contribution_by_file_type_boxplot_rg(df, 'deleted_lines', 'Lines Deleted'), ['AI_source_code_deleted_lines', 'human_source_code_deleted_lines', 'AI_documentation_deleted_lines', 'human_documentation_deleted_lines', 'AI_configuration_deleted_lines', 'human_configuration_deleted_lines', 'AI_build_deleted_lines', 'human_build_deleted_lines', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Source Code Lines Deleted Distribution", lambda df: create_metric_distribution_plot_rg(df, 'source_code', 'deleted_lines', 'Lines Deleted'), ['AI_source_code_deleted_lines', 'human_source_code_deleted_lines', 'post_adoption_level_name']),

        # Files Added
        ("Overall Commit Metrics - AI vs Human Contribution Ratio (Files Added)", lambda df: create_ai_vs_human_contribution_ratio_plot_rg(df, 'files_added', 'Files Added'), ['human_files_added', 'AI_files_added', 'total_files_added', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio Distribution (Files Added)", lambda df: create_ai_vs_human_contribution_ratio_boxplot_rg(df, 'files_added', 'Files Added'), ['human_files_added', 'AI_files_added', 'total_files_added', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type (Files Added)", lambda df: create_contribution_by_file_type_plot_rg(df, 'files_added', 'Files Added'), ['AI_source_code_files_added', 'human_source_code_files_added', 'AI_documentation_files_added', 'human_documentation_files_added', 'AI_configuration_files_added', 'human_configuration_files_added', 'AI_build_files_added', 'human_build_files_added', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type Boxplot (Files Added)", lambda df: create_contribution_by_file_type_boxplot_rg(df, 'files_added', 'Files Added'), ['AI_source_code_files_added', 'human_source_code_files_added', 'AI_documentation_files_added', 'human_documentation_files_added', 'AI_configuration_files_added', 'human_configuration_files_added', 'AI_build_files_added', 'human_build_files_added', 'post_adoption_level_name']),

        # Files Deleted
        ("Overall Commit Metrics - AI vs Human Contribution Ratio (Files Deleted)", lambda df: create_ai_vs_human_contribution_ratio_plot_rg(df, 'files_deleted', 'Files Deleted'), ['human_files_deleted', 'AI_files_deleted', 'total_files_deleted', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio Distribution (Files Deleted)", lambda df: create_ai_vs_human_contribution_ratio_boxplot_rg(df, 'files_deleted', 'Files Deleted'), ['human_files_deleted', 'AI_files_deleted', 'total_files_deleted', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type (Files Deleted)", lambda df: create_contribution_by_file_type_plot_rg(df, 'files_deleted', 'Files Deleted'), ['AI_source_code_files_deleted', 'human_source_code_files_deleted', 'AI_documentation_files_deleted', 'human_documentation_files_deleted', 'AI_configuration_files_deleted', 'human_configuration_files_deleted', 'AI_build_files_deleted', 'human_build_files_deleted', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type Boxplot (Files Deleted)", lambda df: create_contribution_by_file_type_boxplot_rg(df, 'files_deleted', 'Files Deleted'), ['AI_source_code_files_deleted', 'human_source_code_files_deleted', 'AI_documentation_files_deleted', 'human_documentation_files_deleted', 'AI_configuration_files_deleted', 'human_configuration_files_deleted', 'AI_build_files_deleted', 'human_build_files_deleted', 'post_adoption_level_name']),

        # Files Modified
        ("Overall Commit Metrics - AI vs Human Contribution Ratio (Files Modified)", lambda df: create_ai_vs_human_contribution_ratio_plot_rg(df, 'files_modified', 'Files Modified'), ['human_files_modified', 'AI_files_modified', 'total_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI vs Human Contribution Ratio Distribution (Files Modified)", lambda df: create_ai_vs_human_contribution_ratio_boxplot_rg(df, 'files_modified', 'Files Modified'), ['human_files_modified', 'AI_files_modified', 'total_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type (Files Modified)", lambda df: create_contribution_by_file_type_plot_rg(df, 'files_modified', 'Files Modified'), ['AI_source_code_files_modified', 'human_source_code_files_modified', 'AI_documentation_files_modified', 'human_documentation_files_modified', 'AI_configuration_files_modified', 'human_configuration_files_modified', 'AI_build_files_modified', 'human_build_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - Contribution Distribution by File Type Boxplot (Files Modified)", lambda df: create_contribution_by_file_type_boxplot_rg(df, 'files_modified', 'Files Modified'), ['AI_source_code_files_modified', 'human_source_code_files_modified', 'AI_documentation_files_modified', 'human_documentation_files_modified', 'AI_configuration_files_modified', 'human_configuration_files_modified', 'AI_build_files_modified', 'human_build_files_modified', 'post_adoption_level_name']),

        # AI Ratio Distributions by Metric for each File Type
        ("Overall Commit Metrics - AI Ratio Distribution by Metric (Overall)", lambda df: create_ai_ratio_distribution_by_metric_plot_rg(df, 'overall', 'Overall'), ['AI_ratio_added_lines', 'AI_ratio_deleted_lines', 'AI_ratio_files_added', 'AI_ratio_files_deleted', 'AI_ratio_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI Ratio Distribution by Metric (Source Code)", lambda df: create_ai_ratio_distribution_by_metric_plot_rg(df, 'source_code', 'Source Code'), ['AI_ratio_source_code_added_lines', 'AI_ratio_source_code_deleted_lines', 'AI_ratio_source_code_files_added', 'AI_ratio_source_code_files_deleted', 'AI_ratio_source_code_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI Ratio Distribution by Metric (Documentation)", lambda df: create_ai_ratio_distribution_by_metric_plot_rg(df, 'documentation', 'Documentation'), ['AI_ratio_documentation_added_lines', 'AI_ratio_documentation_deleted_lines', 'AI_ratio_documentation_files_added', 'AI_ratio_documentation_files_deleted', 'AI_ratio_documentation_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI Ratio Distribution by Metric (Build)", lambda df: create_ai_ratio_distribution_by_metric_plot_rg(df, 'build', 'Build'), ['AI_ratio_build_added_lines', 'AI_ratio_build_deleted_lines', 'AI_ratio_build_files_added', 'AI_ratio_build_files_deleted', 'AI_ratio_build_files_modified', 'post_adoption_level_name']),
        ("Overall Commit Metrics - AI Ratio Distribution by Metric (Configuration)", lambda df: create_ai_ratio_distribution_by_metric_plot_rg(df, 'configuration', 'Configuration'), ['AI_ratio_configuration_added_lines', 'AI_ratio_configuration_deleted_lines', 'AI_ratio_configuration_files_added', 'AI_ratio_configuration_files_deleted', 'AI_ratio_configuration_files_modified', 'post_adoption_level_name']),
    ]

    plots_to_generate = all_overall_commit_plots_config
    if args.include_plots:
        included_plot_names = [name.strip().lower() for name in args.include_plots.split(',')]
        plots_to_generate = [
            (name, plot_func, required_cols)
            for name, plot_func, required_cols in all_overall_commit_plots_config
            if any(inc_name in name.lower() for inc_name in included_plot_names)
        ]
        if not plots_to_generate:
            print(f"Warning: No plots matched the include criteria: {args.include_plots}. No plots will be generated.")
            sys.exit(0)

    generate_report(df, output_pdf_path, plots_to_generate)

if __name__ == "__main__":
    main()
