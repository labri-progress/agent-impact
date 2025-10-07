import argparse
import os
import sys

from data_processing import load_and_clean_data, apply_all_classifications, find_columns_by_prefix
from report_generator import generate_report
from evolution_plots import (
    create_ai_commit_ratio_evolution_overall_plot_rg,
    create_ai_commit_ratio_evolution_by_adoption_level_plot_rg,
    create_ai_commit_ratio_trend_plot_rg,
    create_individual_project_trend_plots_rg,
)
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

def main():
    parser = argparse.ArgumentParser(description="Generate evolution visualizations for AI commit ratio.")
    parser.add_argument("--input-csv", required=True, help="Path to the consolidated CSV file (e.g., adoption_period.csv).")
    parser.add_argument("--output-pdf", default="evolution_visualizations.pdf", help="Path to the output PDF file.")
    parser.add_argument("--include-plots", help="Optional: Comma-separated list of plot names (or partial names) to include.")
    args = parser.parse_args()

    # Load the consolidated data
    df = load_and_clean_data(args.input_csv)
    if df.empty:
        sys.exit(0)

    os.makedirs(os.path.dirname(args.output_pdf), exist_ok=True)
    output_pdf_path = args.output_pdf
    plots_generated = 0

    all_evolution_plots_config = [
        ("Overall AI Commit Ratio Evolution", create_ai_commit_ratio_evolution_overall_plot_rg, []), # No specific required columns, as they are dynamic
        ("AI Commit Ratio Evolution by Adoption Level", create_ai_commit_ratio_evolution_by_adoption_level_plot_rg, ['commit_adoption_level_name']), # commit_adoption_level_name is required
        ("AI Commit Ratio Trend Analysis", create_ai_commit_ratio_trend_plot_rg, ['total_commits', 'repo_name']), # total_commits and repo_name are required
    ]

    plots_to_generate = all_evolution_plots_config
    if args.include_plots:
        included_plot_names = [name.strip().lower() for name in args.include_plots.split(',')]
        plots_to_generate = [
            (name, plot_func, required_cols)
            for name, plot_func, required_cols in all_evolution_plots_config
            if any(inc_name in name.lower() for inc_name in included_plot_names)
        ]
        if not plots_to_generate:
            print(f"Warning: No plots matched the include criteria: {args.include_plots}. No plots will be generated.")
            sys.exit(0)

    with PdfPages(output_pdf_path) as pdf:
        for name, plot_func, required_cols in plots_to_generate:
            # Dynamically find AI_commit_ratio columns for required_cols check
            ai_commit_ratio_cols = find_columns_by_prefix(df, 'AI_commit_ratio_')
            current_required_cols = required_cols + ai_commit_ratio_cols

            missing_cols = [col for col in current_required_cols if col not in df.columns]
            if missing_cols:
                print(f"Skipping '{name}' plot due to missing columns: {missing_cols}")
                continue

            plot_df = df.copy()
            if required_cols: 
                plot_df = plot_df.dropna(subset=required_cols)
            
            if ai_commit_ratio_cols:
                plot_df = plot_df.dropna(subset=ai_commit_ratio_cols, how='all')

            if plot_df.empty:
                print(f"Skipping '{name}' plot because no data was left after cleaning.")
                continue

            print(f"Generating '{name}' plot...")
            plot_result = plot_func(plot_df)

            if plot_result is False:
                plt.close()
                continue

            if plot_result is not None:
                pdf.savefig(plot_result, bbox_inches='tight')
                plt.close(plot_result)
                plots_generated += 1
            else:
                print(f"Warning: Plot function for '{name}' did not return a figure.")

        adoption_levels_for_bar_charts = [
            "Pervasive Use",
            "Consistent Use",
            "Limited Use"
        ]

        min_total_commits = 100
        min_periods_for_trend = 4
        trend_threshold_percent = 0.10

        for level_name in adoption_levels_for_bar_charts:
            print(f"Generating AI Commit Ratio Trend Bar Chart for projects with adoption level: {level_name}...")
            
            level_df = df[df['commit_adoption_level_name'] == level_name].copy()
            
            trend_required_cols = ['total_commits', 'repo_name'] + find_columns_by_prefix(df, 'AI_commit_ratio_')
            missing_trend_cols = [col for col in trend_required_cols if col not in level_df.columns]
            if missing_trend_cols:
                print(f"Skipping trend bar chart for {level_name} due to missing columns: {missing_trend_cols}")
                continue

            level_df = level_df.dropna(subset=['total_commits', 'repo_name'])
            ai_commit_ratio_cols = find_columns_by_prefix(level_df, 'AI_commit_ratio_')
            if ai_commit_ratio_cols:
                level_df = level_df.dropna(subset=ai_commit_ratio_cols, how='all')

            if level_df.empty:
                print(f"Skipping trend bar chart for {level_name} because no data was left after cleaning.")
                continue

            plot_result = create_ai_commit_ratio_trend_plot_rg(level_df)

            if plot_result is False:
                continue

            plt.suptitle(f'Distribution of AI Commit Ratio Trends for {level_name} Projects', fontsize=16, y=1.02)
            pdf.savefig(plot_result, bbox_inches='tight')
            plt.close(plot_result)
            plots_generated += 1

        adoption_levels_for_individual_trends = [
            "Pervasive Use",
            "Consistent Use",
            "Limited Use"
        ]

        for level_name in adoption_levels_for_individual_trends:
            print(f"Generating Individual Project AI Commit Ratio Trends for projects with adoption level: {level_name}...")
            
            level_df = df[df['commit_adoption_level_name'] == level_name].copy()
            
            ai_commit_ratio_cols = find_columns_by_prefix(level_df, 'AI_commit_ratio_')
            
            required_cols_for_individual_plots = ['total_commits', 'repo_name', 'commit_adoption_level_name']
            missing_cols = [col for col in required_cols_for_individual_plots if col not in level_df.columns]
            if missing_cols:
                print(f"Skipping individual trend plots for {level_name} due to missing columns: {missing_cols}")
                continue

            if level_df.empty:
                print(f"Skipping individual trend plots for {level_name} because no data was left after filtering by adoption level.")
                continue

            plot_result = create_individual_project_trend_plots_rg(
                level_df,
                level_name,
                min_total_commits,
                min_periods_for_trend,
                trend_threshold_percent,
                ai_commit_ratio_cols
            )

            if plot_result is False:
                continue

            pdf.savefig(plot_result, bbox_inches='tight')
            plt.close(plot_result)
            plots_generated += 1

    if plots_generated > 0:
        print(f"{plots_generated} visualization(s) saved to {output_pdf_path}")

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
        if os.path.exists(output_pdf_path) and plots_generated == 0:
            os.remove(output_pdf_path)

if __name__ == "__main__":
    main()
