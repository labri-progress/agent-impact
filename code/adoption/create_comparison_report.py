import pandas as pd
import sys
import matplotlib.pyplot as plt
import seaborn as sns
from matplotlib.backends.backend_pdf import PdfPages
import numpy as np
import argparse
import os
from urllib.parse import urlparse
from scipy.stats import mannwhitneyu, chi2_contingency


def get_repo_path_from_url(url: str) -> str:
    """Extracts 'owner/repo' from a GitHub URL, case-insensitively."""
    if not isinstance(url, str):
        return None
    try:
        path = urlparse(url).path
        # Remove leading slash, .git suffix, and make lowercase
        return path.strip('/').replace('.git', '').lower()
    except Exception:
        return None


def cohen_d(x, y):
    """Calculates Cohen's d for independent samples."""
    nx = len(x)
    ny = len(y)
    dof = nx + ny - 2
    pool_std = np.sqrt(((nx - 1) * np.std(x, ddof=1) ** 2 + (ny - 1) * np.std(y, ddof=1) ** 2) / dof)
    if pool_std == 0:
        return 0
    return (np.mean(x) - np.mean(y)) / pool_std


def cramers_v(contingency_table):
    """Calculates Cramér's V for a contingency table."""
    chi2 = chi2_contingency(contingency_table)[0]
    n = contingency_table.sum().sum()
    phi2 = chi2 / n
    r, k = contingency_table.shape
    return np.sqrt(phi2 / min(k-1, r-1))



def main():
    parser = argparse.ArgumentParser(
        description="Generate a comprehensive comparison report for tool adopters vs. non-adopters.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("input_file", help="CSV from the pipeline (e.g., 4_metadata_extracted.csv), containing the split_column.")
    parser.add_argument("split_column", help="Boolean column to split the data by (e.g., 'uses_any_tool').")
    parser.add_argument("--repo-metrics", required=True, help="CSV file with rich repository metrics (stars, forks, etc.).")
    parser.add_argument("-o", "--output-pdf", default="comparison_report.pdf", help="Output PDF file for visualizations.")
    parser.add_argument("--output-csv", default="comparison_summary.csv", help="Output CSV file for statistical results.")
    parser.add_argument("--no-subsample", action="store_true", help="Disable subsampling of the majority group.")
    args = parser.parse_args()

    # === 1. Load and Merge Data ===
    print(f"Loading main data from '{args.repo_metrics}'")
    df = pd.read_csv(args.repo_metrics)

    # Find and normalize the repo identifier
    id_cols = ['name', 'full_name', 'id', 'url']
    found_col = next((col for col in id_cols if col in df.columns), None)
    if not found_col:
        print(f"Error: Repo metrics file must contain one of {id_cols}", file=sys.stderr)
        sys.exit(1)
    
    print(f"Found '{found_col}' column, treating as repo identifier.")
    if found_col == 'url':
        df['repo_path'] = df['url'].apply(get_repo_path_from_url)
    else:
        df['repo_path'] = df[found_col].astype(str).str.lower()

    print(f"Loading split column data from '{args.input_file}'")
    split_df = pd.read_csv(args.input_file)
    if 'url' not in split_df.columns:
        print(f"Error: Input file '{args.input_file}' must contain a 'url' column.", file=sys.stderr)
        sys.exit(1)
    split_df['repo_path'] = split_df['url'].apply(get_repo_path_from_url)

    # Merge data
    merged_df = pd.merge(df, split_df[['repo_path', args.split_column]], on='repo_path', how='inner')
    print(f"Successfully merged {len(merged_df)} common repositories.")
    if len(merged_df) == 0:
        print("No common repositories found. Exiting.", file=sys.stderr)
        sys.exit(1)

    # Prepare split column
    merged_df[args.split_column] = merged_df[args.split_column].astype(bool)

    # Subsample if necessary
    if not args.no_subsample:
        true_df = merged_df[merged_df[args.split_column] == True]
        false_df = merged_df[merged_df[args.split_column] == False]
        if len(false_df) > len(true_df):
            print(f"Subsampling non-adopters from {len(false_df)} to {len(true_df)}.")
            false_df = false_df.sample(n=len(true_df), random_state=42)
            merged_df = pd.concat([true_df, false_df])

    # === 2. Define Metric Groups ===
    metric_groups = {
        "Popularity & Community": ['stargazers', 'forks', 'watchers', 'contributors'],
        "Development Activity": ['commits', 'pullRequests', 'branches'],
        "Project Maturity": ['releases', 'deployments'],
        "Project Size": ['codeLines', 'totalSize']
    }
    # Filter for metrics that actually exist in the dataframe
    for theme, metrics in metric_groups.items():
        metric_groups[theme] = [m for m in metrics if m in merged_df.columns]

    stats_summary = []

    # === 3. Generate Report ===
    with PdfPages(args.output_pdf) as pdf:
        print("Generating themed distribution plots...")
        # --- Themed Violin Plots ---
        for theme, metrics in metric_groups.items():
            if not metrics:
                continue
            
            # Prepare data for plotting
            melted_df = merged_df.melt(
                id_vars=[args.split_column], 
                value_vars=metrics, 
                var_name='Metric', 
                value_name='Value'
            )
            melted_df['Value'] = pd.to_numeric(melted_df['Value'], errors='coerce').dropna()
            
            # Log-transform the entire value column for plotting consistency
            melted_df['LogValue'] = np.log10(melted_df['Value'] + 1)

            fig, ax = plt.subplots(figsize=(12, 7))
            sns.violinplot(data=melted_df, x='Metric', y='LogValue', hue=args.split_column, 
                           split=True, inner='quartile', density_norm='width', ax=ax)
            
            # Calculate and annotate stats
            for i, metric in enumerate(metrics):
                adopters = merged_df[merged_df[args.split_column]][metric].dropna()
                non_adopters = merged_df[~merged_df[args.split_column]][metric].dropna()
                
                if len(adopters) > 0 and len(non_adopters) > 0:
                    u_stat, p_value = mannwhitneyu(adopters, non_adopters)
                    d_val = cohen_d(adopters, non_adopters)
                    stats_summary.append({
                        'Theme': theme, 'Metric': metric, 'p_value': p_value, 'cohen_d': d_val,
                        'median_adopters': adopters.median(), 'median_non_adopters': non_adopters.median()
                    })
                    ax.text(i, 1.01, f"d={d_val:.2f}", ha='center', transform=ax.get_xaxis_transform(), fontsize=9)

            ax.set_title(f'Comparison of {theme} Metrics (Log Scale)', fontsize=16)
            ax.set_ylabel('Value (log10 scale)')
            ax.set_xlabel('')
            plt.xticks(rotation=10)
            plt.tight_layout()
            pdf.savefig(fig)
            plt.close()

        print("Generating language ecosystem plot...")
        # --- Language Ecosystem Plot ---
        if 'mainLanguage' in merged_df.columns:
            lang_contingency = pd.crosstab(merged_df['mainLanguage'], merged_df[args.split_column])
            top_langs = lang_contingency.sum(axis=1).nlargest(10).index
            lang_contingency = lang_contingency.loc[top_langs]

            if not lang_contingency.empty:
                chi2, p, _, _ = chi2_contingency(lang_contingency)
                cv = cramers_v(lang_contingency)
                stats_summary.append({'Theme': 'Language', 'Metric': 'mainLanguage', 'p_value': p, 'cramers_v': cv})

                norm_lang = lang_contingency.div(lang_contingency.sum(axis=1), axis=0)
                fig, ax = plt.subplots(figsize=(12, 8))
                norm_lang.plot(kind='barh', stacked=True, ax=ax, colormap='viridis')
                ax.set_title(f"Language vs. Tool Adoption (Top 10)\nChi2 p={p:.2e}, Cramér's V={cv:.2f}", fontsize=16)
                ax.set_xlabel('Proportion of Projects')
                ax.set_ylabel('Main Language')
                plt.tight_layout()
                pdf.savefig(fig)
                plt.close()

        print("Generating correlation plots...")
        # --- Correlation Plots ---
        corr_pairs = [('stargazers', 'commits'), ('forks', 'pullRequests'), ('codeLines', 'contributors')]
        for x_metric, y_metric in corr_pairs:
            if x_metric in merged_df.columns and y_metric in merged_df.columns:
                g = sns.lmplot(data=merged_df, x=x_metric, y=y_metric, hue=args.split_column, 
                               height=6, aspect=1.2, robust=True, scatter_kws={'alpha':0.3})
                g.set(xscale="log", yscale="log")
                g.fig.suptitle(f'Correlation: {x_metric} vs. {y_metric}', y=1.02)
                pdf.savefig(g.fig)
                plt.close()

    # === 4. Save Summary Statistics ===
    print(f"Saving statistical summary to {args.output_csv}...")
    stats_df = pd.DataFrame(stats_summary)
    stats_df.to_csv(args.output_csv, index=False)

    print("✅ Comparison report generated successfully!")

if __name__ == "__main__":
    main()
