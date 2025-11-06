import pandas as pd
from pathlib import Path
from reports.common import default_args, filter_df, find_and_select_report, merge_dataframes_by_github_url
import subprocess

def compute_ratio_combinations(
    df: pd.DataFrame,
    masks: dict[str, pd.Series],
    metrics: list[str]
) -> pd.DataFrame:
    """
    Compute adoption ratios for all combinations of masks and metrics.

    Parameters
    ----------
    df : pd.DataFrame
        The input dataframe
    masks : Dict[str, pd.Series]
        Dictionary mapping mask names to boolean Series
    metrics : list[str]
        List of metric column names to calculate ratios for

    Returns
    -------
    pd.DataFrame
        DataFrame with masks as rows, metrics as columns, plus a 'count' column
        Values are percentages (0-100)
    """
    results = []

    for mask_name, mask in masks.items():
        row_data = {'mask_name': mask_name}

        # Apply mask to dataframe
        df_filtered = df[mask]
        row_data['count'] = len(df_filtered)

        # Calculate ratio for each metric
        for metric in metrics:
            if metric not in df.columns:
                raise ValueError(f"Metric column '{metric}' not found in DataFrame.")

            if len(df_filtered) == 0:
                ratio = 0.0
            else:
                # Convert to boolean and calculate percentage
                metric_col = df_filtered[metric].astype(bool)
                ratio = metric_col.mean() * 100

            row_data[metric] = ratio

        results.append(row_data)

    # Create DataFrame
    result_df = pd.DataFrame(results)

    # Reorder columns: mask_name, count, then metrics
    cols = ['mask_name', 'count'] + metrics
    result_df = result_df[cols]

    return result_df


def render_ratio_table_latex(
    ratio_df: pd.DataFrame,
    metric_display_names: dict[str, str] = None,
    caption: str = "Overall adoption ratios by category",
    label: str = "tab:overall_ratios"
) -> str:
    """
    Render a ratio combinations table as LaTeX.

    Parameters
    ----------
    ratio_df : pd.DataFrame
        DataFrame from compute_ratio_combinations
    metric_display_names : Dict[str, str], optional
        Mapping of metric column names to display names
    caption : str
        Table caption
    label : str
        LaTeX label for referencing

    Returns
    -------
    str
        LaTeX table code
    """
    if metric_display_names is None:
        metric_display_names = {}

    # Get metric columns (all except mask_name and count)
    metric_cols = [col for col in ratio_df.columns if col not in ['mask_name', 'count']]

    # Build table header
    latex = "\\begin{table}[ht]\n"
    latex += "\\centering\n"
    latex += f"\\caption{{{caption}}}\n"
    latex += f"\\label{{{label}}}\n"
    latex += "\\begin{tabular}{l|r|" + "r" * len(metric_cols) + "}\n"
    latex += "\\hline\n"
    latex += "\\toprule\n"

    # Header row
    latex += "\\textbf{Category} & \\textbf{N} "
    for metric in metric_cols:
        display_name = metric_display_names.get(metric, metric.replace('_', ' ').title())
        latex += f"& \\textbf{{{display_name}}} "
    latex += "\\\\\n"
    latex += "\\midrule\n"

    # Data rows
    for idx, row in ratio_df.iterrows():
        latex += f"{row['mask_name']} & {row['count']:,} "
        for metric in metric_cols:
            latex += f"& {row[metric]:.2f}\\% "
        latex += "\\\\\n"

    # Footer
    latex += "\\bottomrule\n"
    latex += "\\end{tabular}\n"
    latex += "\\end{table}\n"

    return latex

def classify_by_thresholds(df: pd.DataFrame, metric: str, thresholds: dict[str,float]) -> pd.DataFrame:
    """
    Classify values in a DataFrame column into boolean columns based on thresholds.

    Parameters
    ----------
    df : pd.DataFrame
        The input DataFrame.
    metric : str
        The name of the numeric column to classify.
    thresholds : dict
        A dictionary mapping category names to maximum threshold values.
        Example: {'low': 10, 'medium': 20, 'high': 30}

    Returns
    -------
    pd.DataFrame
        A copy of the DataFrame with new boolean columns for each category.
    """
    thresholds = dict(sorted(thresholds.items(), key=lambda x: x[1]))
    df = df.copy()
    df[metric] = df[metric].fillna(-1)
    prev_max = float('-inf')

    for i, (category, max_val) in enumerate(thresholds.items()):
        if i == 0:
            mask = df[metric] <= max_val
        else:
            mask = (df[metric] > prev_max) & (df[metric] <= max_val)
        df[category] = mask
        prev_max = max_val

    # Handle NaNs and values above the last threshold
    df["Missing"] = df[metric].isna()
    df[f"{metric}_above_max"] = df[metric] > prev_max

    return df



if __name__ == "__main__":

    parser = default_args("Generates decile-based adoption statistics ")
    parser.add_argument("--metric-file", default="../data/projects-29-08.csv", help="Path where project metrics are, if needed")

    args = parser.parse_args()

    path = find_and_select_report(Path(args.input))
    metrics_path = Path(args.metric_file)
    df = merge_dataframes_by_github_url(metrics_path, path)

    # filter by organizations if needed
    df = filter_df(df, args, "github_url")
    # don't include ignored tools by default
    # df['tool_use'] = df['tool_use'] | df['ignored_tools']

    # Define masks as dictionary
    masks = {
        "File level": df['tool_use'],
        "Files ignored only": df['ignored_tools']  & ~df['tool_use'],
        "Files (all))": df['tool_use'] | df['ignored_tools'],
        "Commits only": df['commit_use'] & ~df['tool_use'] & ~df['ignored_tools'],
        "All": df['commit_use'] | df['tool_use'] | df['ignored_tools']
    }

    thresholds = {'None': 0.0001, 'Experimental': 1, 'Limited': 5, 'Consistent': 20, 'Pervasive': 101}
    df = classify_by_thresholds(df, 'adoption_ratio', thresholds)

    metrics = list(thresholds.keys()) # + ["Missing", "adoption_ratio_above_max"]

    # Compute ratios
    result = compute_ratio_combinations(df, masks, metrics)
    print(result)
    print("\n")

    latex_output = render_ratio_table_latex(
        result,
        caption="Tool adoption rates across different project categories"
    )
    print(latex_output)
