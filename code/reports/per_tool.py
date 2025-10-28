import pandas as pd
from pathlib import Path
from typing import Dict, List
import argparse
from reports.common import find_files, calculate_metrics_for_group


def load_tool_adoptions(adoption_file: Path) -> List[str]:
    """Load tools from an adoption_dates.csv file."""
    try:
        df = pd.read_csv(adoption_file)
        if df.empty or 'tool' not in df.columns:
            return []
        return df['tool'].tolist()
    except (pd.errors.EmptyDataError, FileNotFoundError):
        return []


def extract_repo_name(path: str) -> str:
    """Extract repo name from path like '../temp/october-26/non_adopters/cosmosfarm-kboard-wordpress-plugin'."""
    return Path(path).name


def augment_with_tool_columns(input_csv: str, base_directory: str) -> pd.DataFrame:
    """
    Augment the input CSV with per-tool usage columns.

    Args:
        input_csv: Path to the input CSV file
        base_directory: Base directory to search for adoption_dates.csv files (e.g., 'temp/october-26')

    Returns:
        DataFrame with additional use_{tool} columns
    """
    # Load the input CSV
    df = pd.read_csv(input_csv)

    # Find all adoption files
    adoption_files = find_files(Path(base_directory), "adoption_dates.csv")

    # Create a mapping from repo_name to tools
    repo_to_tools: Dict[str, List[str]] = {}
    all_tools = set()

    for adoption_file in adoption_files:
        repo_name = adoption_file.parent.name
        tools = load_tool_adoptions(adoption_file)
        repo_to_tools[repo_name] = tools
        all_tools.update(tools)

    # Sort tools for consistent column order
    all_tools = sorted(all_tools)

    # Add columns for each tool
    for tool in all_tools:
        col_name = f'use_{tool}'
        df[col_name] = False

    # Populate tool usage columns
    for idx, row in df.iterrows():
        repo_name = extract_repo_name(row['path'])
        if repo_name in repo_to_tools:
            for tool in repo_to_tools[repo_name]:
                col_name = f'use_{tool}'
                if col_name in df.columns:
                    df.at[idx, col_name] = True

    return df


def generate_metrics_csv(augmented_df: pd.DataFrame, output_csv: str):
    """
    Generate a CSV with metrics for ALL, ANY_TOOL, and per-tool groups.

    Args:
        augmented_df: DataFrame with tool usage columns
        output_csv: Path to output CSV file
    """
    all_metrics = []

    # Metric row 1: ALL repos
    all_metrics.append(calculate_metrics_for_group(augmented_df, 'ALL'))

    # Metric row 2: ANY_TOOL (repos with at least one tool)
    tool_columns = [col for col in augmented_df.columns if col.startswith('use_')]
    if tool_columns:
        any_tool_mask = augmented_df[tool_columns].any(axis=1)
        any_tool_df = augmented_df[any_tool_mask]
        all_metrics.append(calculate_metrics_for_group(any_tool_df, 'ANY_TOOL'))

        # Metric rows 3+: Per tool
        tools = sorted([col.replace('use_', '') for col in tool_columns])
        for tool in tools:
            tool_col = f'use_{tool}'
            tool_df = augmented_df[augmented_df[tool_col] == True]
            all_metrics.append(calculate_metrics_for_group(tool_df, tool))

    # Convert to DataFrame and save
    metrics_df = pd.DataFrame(all_metrics)
    metrics_df.to_csv(output_csv, index=False)
    print(f"Metrics CSV saved to: {output_csv}")
    return metrics_df


# Example usage
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the data visualization report")
    parser.add_argument("input", default="../temp/october-26/analysis_report_129428.csv", help="CSV file containing overall metrics of projects to analyse")
    parser.add_argument("dir", default="../temp/october-26", help="Directories where the files are")
    args = parser.parse_args()

    # Step 1: Augment input CSV with tool columns
    input_csv = args.input
    base_directory = args.dir

    print("Step 1: Augmenting CSV with per-tool columns...")
    augmented_df = augment_with_tool_columns(input_csv, base_directory)

    # Save augmented CSV
    augmented_output = input_csv.replace('.csv', '_with_tools.csv')
    augmented_df.to_csv(augmented_output, index=False)
    print(f"Augmented CSV saved to: {augmented_output}")

    # Step 2: Generate metrics CSV
    print("\nStep 2: Generating metrics CSV...")
    metrics_output = input_csv.replace('.csv', '_metrics.csv')
    metrics_df = generate_metrics_csv(augmented_df, metrics_output)

    print("\nMetrics summary:")
    print(metrics_df[['group', 'total_projects', 'metric_1_pct_tool_use',
                      'metric_4_pct_extrapolated_overall_users']].to_string(index=False))
