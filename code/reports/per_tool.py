import pandas as pd
import glob
from pathlib import Path
from typing import Dict, List
import argparse



def find_adoption_files(directory: Path) -> list[Path]:
    """Recursively finds all 'adoption_dates.csv' files in a directory."""
    search_pattern = str(directory / "**" / "adoption_dates.csv")
    return [Path(p) for p in glob.glob(search_pattern, recursive=True)]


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
    adoption_files = find_adoption_files(Path(base_directory))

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


def calculate_metrics_for_group(df: pd.DataFrame, group_name: str) -> Dict:
    """
    Calculate all metrics from print_basic_report for a given group.

    Returns a dictionary with all metric values.
    """
    # Ensure boolean columns
    bool_columns = ['tool_use', 'commit_use', 'sampled', 'ignored_tools']
    for col in bool_columns:
        if col in df.columns:
            df[col] = df[col].astype(bool)

    metrics = {'group': group_name}

    total_projects = len(df)
    metrics['total_projects'] = total_projects

    if total_projects == 0:
        # Return zeros for empty groups
        return {**metrics, **{f'metric_{i}': 0.0 for i in range(1, 10)}}

    # Metric 1: Percent of projects where tool_use is True
    tool_use_true_count = df['tool_use'].sum()
    metrics['metric_1_pct_tool_use'] = (tool_use_true_count / total_projects) * 100
    metrics['tool_use_count'] = tool_use_true_count

    # Metric 2: Percent of tool_use=True projects where commit_use is also True
    tool_use_true_df = df[df['tool_use']]
    if not tool_use_true_df.empty:
        commit_use_and_tool_use_true = tool_use_true_df['commit_use'].sum()
        metrics['metric_2_pct_commit_given_tool'] = (commit_use_and_tool_use_true / len(tool_use_true_df)) * 100
    else:
        metrics['metric_2_pct_commit_given_tool'] = 0.0

    # Metric 3: Percent of sampled=True and tool_use=False projects where commit_use is True
    sampled_and_not_tool_use = df[(df['sampled']) & (~df['tool_use'])]
    if not sampled_and_not_tool_use.empty:
        commit_use_in_this_group = sampled_and_not_tool_use['commit_use'].sum()
        metrics['metric_3_pct_commit_given_sampled_not_tool'] = (commit_use_in_this_group / len(sampled_and_not_tool_use)) * 100
        metrics['sampled_non_tool_count'] = len(sampled_and_not_tool_use)
    else:
        metrics['metric_3_pct_commit_given_sampled_not_tool'] = 0.0
        metrics['sampled_non_tool_count'] = 0

    # Metric 4: Extrapolated overall % of users
    non_tool_users_total = (~df['tool_use']).sum()
    sampled_non_tool = df[(df['sampled']) & (~df['tool_use'])]
    commit_use_rate_in_sample = 0.0
    if not sampled_non_tool.empty:
        commit_use_rate_in_sample = sampled_non_tool['commit_use'].sum() / len(sampled_non_tool)

    extrapolated_commit_users_non_tool = non_tool_users_total * commit_use_rate_in_sample
    total_users = tool_use_true_count + extrapolated_commit_users_non_tool
    metrics['metric_4_pct_extrapolated_overall_users'] = (total_users / total_projects) * 100
    metrics['non_tool_users_count'] = non_tool_users_total
    metrics['extrapolated_commit_only'] = extrapolated_commit_users_non_tool
    metrics['total_users_extrapolated'] = total_users

    # Metrics 5-9: ignored_tools related
    if 'ignored_tools' in df.columns:
        ignored_tools_count = df['ignored_tools'].sum()
        metrics['metric_5_pct_ignored_tools'] = (ignored_tools_count / total_projects) * 100
        metrics['ignored_tools_count'] = ignored_tools_count

        # Metric 6: Percent of projects with tool_use=False but ignored_tools=True
        hidden_users_count = df[(~df['tool_use']) & (df['ignored_tools'])].shape[0]
        metrics['metric_6_pct_hidden_users'] = (hidden_users_count / total_projects) * 100
        metrics['hidden_users_count'] = hidden_users_count

        # Metric 7: Percent of tool_use=True projects that also have ignored_tools=True
        if tool_use_true_count > 0:
            overlap_count = df[df['tool_use'] & df['ignored_tools']].shape[0]
            metrics['metric_7_pct_overlap'] = (overlap_count / tool_use_true_count) * 100
            metrics['overlap_count'] = overlap_count
        else:
            metrics['metric_7_pct_overlap'] = 0.0
            metrics['overlap_count'] = 0

        # Metric 8: Refined extrapolated overall % of users
        known_users_count = df[df['tool_use'] | df['ignored_tools']].shape[0]
        extrapolation_group_total = df[(~df['tool_use']) & (~df['ignored_tools'])].shape[0]
        sampled_extrapolation_group = df[(df['sampled']) & (~df['tool_use']) & (~df['ignored_tools'])]

        commit_use_rate_in_sample = 0.0
        if not sampled_extrapolation_group.empty:
            commit_use_rate_in_sample = sampled_extrapolation_group['commit_use'].sum() / len(sampled_extrapolation_group)

        extrapolated_commit_users = extrapolation_group_total * commit_use_rate_in_sample
        total_users_refined = known_users_count + extrapolated_commit_users
        metrics['metric_8_pct_refined_users'] = (total_users_refined / total_projects) * 100
        metrics['known_users_count'] = known_users_count
        metrics['extrapolated_commit_refined'] = extrapolated_commit_users
        metrics['total_users_refined'] = total_users_refined

        # Metric 9: Projects with ignored_tools but no tool or commit use
        no_tool_or_commit_use_with_ignored = df[
            (df['ignored_tools']) & (~df['tool_use']) & (~df['commit_use'])
        ].shape[0]
        metrics['metric_9_pct_ignored_no_use'] = (no_tool_or_commit_use_with_ignored / total_projects) * 100
        metrics['ignored_no_use_count'] = no_tool_or_commit_use_with_ignored

    return metrics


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
