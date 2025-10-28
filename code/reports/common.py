# reports/common.py
import pandas as pd
import glob
from pathlib import Path
from typing import List, Dict, Optional
import platform
import os
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from utils.parallel import run_parallel


def find_files(directory: Path, filename: str) -> list[Path]:
    """Recursively finds all files with a given name in a directory."""
    search_pattern = str(directory / "**" / filename)
    return [Path(p) for p in glob.glob(search_pattern, recursive=True)]


def load_data_old(folder: str, filename: str = "ratios.csv") -> pd.DataFrame:
    """
    Loads and merges data from CSV files in a directory structure.
    """
    df_list = []

    for dirpath, _, filenames in os.walk(folder):
        if filename in filenames:
            file_path = os.path.join(dirpath, filename)
            subfolder_name = os.path.basename(dirpath)
            parent_folder_name = os.path.basename(os.path.dirname(dirpath))

            if parent_folder_name == "working":
                continue

            df = pd.read_csv(file_path)
            if "name" in df.columns and "monthly" in df["name"].values:
                df = df[df["name"] == "monthly"].copy()
                df.drop(columns=["name", "type", "period_end"], inplace=True, errors='ignore')

            df["project"] = subfolder_name
            df["class"] = parent_folder_name
            df_list.append(df)

    if not df_list:
        return pd.DataFrame()

    combined_df = pd.concat(df_list, ignore_index=True)
    if "commit_ratio" in combined_df.columns:
        combined_df["commit_ratio"].fillna(0, inplace=True)
    if "period_start" in combined_df.columns:
        combined_df["period_start"] = pd.to_datetime(combined_df["period_start"])
    if "add_minus_del" in combined_df.columns:
        combined_df["velocity"] = combined_df["add_minus_del"]
        combined_df.drop(columns=["add_minus_del"], inplace=True)
    if "add_minus_del_ratio" in combined_df.columns:
        combined_df["velocity_ratio"] = combined_df["add_minus_del_ratio"]
        combined_df.drop(columns=["add_minus_del_ratio"], inplace=True)

    return combined_df

def process_subdirectory(task: dict) -> list:
    """
    Worker function to process all CSV files in a single subdirectory.

    Args:
        task: Dict with keys 'subdirectory', 'filename', 'exclude_dirs'

    Returns:
        List of processed DataFrames from this subdirectory
    """
    subdirectory = task['subdirectory']
    filename = task['filename']
    exclude_dirs = task.get('exclude_dirs', [])
    in_subfolder = task.get('in_subfolder', False)
    keep_only_monthly = task.get('keep_only_monthly', False)
    df_list = []

    for dirpath, dirnames, filenames in os.walk(subdirectory):
        # Filter out excluded directories in-place to prevent walking into them
        dirnames[:] = [d for d in dirnames if d not in exclude_dirs]

        if filename in filenames:
            file_path = os.path.join(dirpath, filename)
            subfolder_name = os.path.basename(dirpath)
            parent_folder_name = os.path.basename(os.path.dirname(dirpath))

            if parent_folder_name == "working":
                continue

            df = pd.read_csv(file_path)

            #if "name" in df.columns and "monthly" in df["name"].values:
            if keep_only_monthly:
                df = df[df["name"] == "monthly"].copy()
                df.drop(columns=["name", "type", "period_end"], inplace=True, errors='ignore')

            if in_subfolder:
                # Shift: project = parent, class = grandparent
                df["project"] = parent_folder_name
                df["class"] = os.path.basename(os.path.dirname(os.path.dirname(dirpath)))
            else:
                df["project"] = subfolder_name
                df["class"] = parent_folder_name
            df_list.append(df)

    return df_list


def load_data(
    folder: str,
    filename: str = "ratios.csv",
    max_workers: int = 8,
    exclude_dirs: list = None,
    in_subfolder: bool = False
) -> pd.DataFrame:
    """
    Loads and merges data from CSV files in a directory structure using parallel I/O.
    Parallelizes at the subdirectory level for faster task collection.

    Args:
        folder: Root directory to search
        filename: Target CSV filename to look for
        max_workers: Number of parallel workers for directory processing
        exclude_dirs: List of directory names to skip (default: ["non_adopters", "analysis_error"])
        in_subfolder: If True, set project to the parent folder of the file's directory

    Returns:
        Merged and processed DataFrame with all data
    """
    if exclude_dirs is None:
        exclude_dirs = ["non_adopters", "analysis_error"]

    # Phase 1: Get top-level subdirectories (fast)
    subdirectories = []
    try:
        for entry in os.scandir(folder):
            if entry.is_dir() and entry.name not in exclude_dirs:
                subdirectories.append(entry.path)
    except PermissionError:
        pass

    if not subdirectories:
        # Fallback: treat folder as single directory
        subdirectories = [folder]

    # Phase 2: Process each subdirectory in parallel
    tasks = [
        {
            'subdirectory': subdir,
            'filename': filename,
            'exclude_dirs': exclude_dirs,
            'in_subfolder': in_subfolder
        }
        for subdir in subdirectories
    ]

    results = run_parallel(
        worker_func=process_subdirectory,
        tasks=tasks,
        max_workers=max_workers,
        executor_type='thread',
        description=f"Processing subdirectories for {filename}",
        timeout=300  # 5 minutes per subdirectory
    )

    # Phase 3: Flatten results (each result is a list of DataFrames)
    df_list = []
    for result in results:
        if result:  # result is a list of DataFrames
            df_list.extend(result)

    if not df_list:
        return pd.DataFrame()

    # Phase 4: Merge all DataFrames
    combined_df = pd.concat(df_list, ignore_index=True)

    # Phase 5: Post-processing
    if "commit_ratio" in combined_df.columns:
        combined_df["commit_ratio"].fillna(0, inplace=True)

    if "period_start" in combined_df.columns:
        combined_df["period_start"] = pd.to_datetime(combined_df["period_start"], format='mixed')

    if "add_minus_del" in combined_df.columns:
        combined_df["velocity"] = combined_df["add_minus_del"]
        combined_df.drop(columns=["add_minus_del"], inplace=True)

    if "add_minus_del_ratio" in combined_df.columns:
        combined_df["velocity_ratio"] = combined_df["add_minus_del_ratio"]
        combined_df.drop(columns=["add_minus_del_ratio"], inplace=True)

    return combined_df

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


def calculate_metrics_for_group(df: pd.DataFrame, group_name: str) -> Dict:
    """
    Calculate all metrics from print_basic_report for a given group.

    Returns a dictionary with all metric values.
    """
    def percent_df(dataframe, bool_metric, name):
        if not dataframe.empty():
            n_matching = df[bool_metric].sum()
            metrics[f"{name}_count"] = n_matching
            metrics[f"{name}_percent"] = (n_matching / len(dataframe)) * 100
        else:
            metrics[f"{name}_count"] = 0
            metrics[f"{name}_percent"] = 0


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
    percent_df(df, 'tool_use', 'tool_use')

    # Metric 2: Percent of tool_use=True projects where commit_use is also True
    tool_use_true_df = df[df['tool_use']]
    percent_df(tool_use_true_df, 'commit_use', 'commit_use_in_tool')

    # Metric 3: Percent of sampled=True and tool_use=False projects where commit_use is True
    sampled_and_not_tool_use = df[(df['sampled']) & (~df['tool_use'])]
    percent_df(sampled_and_not_tool_use, 'commit_use', 'sampled_commit_use')

    # Metrics 5-9: ignored_tools related
    if 'ignored_tools' in df.columns:
        percent_df(df, 'ignored_tools', 'ignored_tools')

        # Metric 6: Percent of projects with tool_use=False but ignored_tools=True
        hidden_users_count = df[(~df['tool_use']) & (df['ignored_tools'])].shape[0]
        percent_df(hidden_users_count, 'ignored_tools', 'ignored_only')

        # Metric 8: Refined extrapolated overall % of users
        known_users_count = df[df['tool_use'] | df['ignored_tools']].shape[0]
        extrapolation_group_total = df[(~df['tool_use']) & (~df['ignored_tools'])].shape[0]
        sampled_extrapolation_group = df[(df['sampled']) & (~df['tool_use']) & (~df['ignored_tools'])]

        commit_use_rate_in_sample = 0.0
        if not sampled_extrapolation_group.empty:
            commit_use_rate_in_sample = sampled_extrapolation_group['commit_use'].sum() / len(sampled_extrapolation_group)


        extrapolated_commit_users = extrapolation_group_total * commit_use_rate_in_sample
        metrics['extrapolated_commit_users'] = extrapolated_commit_users

        total_users_refined = known_users_count + extrapolated_commit_users
        metrics['known_users_count'] = known_users_count
        metrics['total_users_refined'] = total_users_refined
        metrics['overall_adoption_rate'] = (total_users_refined / total_projects) * 100

    return metrics

def calculate_metrics_for_group_old(df: pd.DataFrame, group_name: str) -> Dict:
    """
    Calculate all metrics from print_basic_report for a given group.

    Returns a dictionary with all metric values.
    """
    def percent_df(dataframe, bool_metric, name):
        if not dataframe.empty():
            n_matching = df[bool_metric].sum()
            metrics[f"{name}_count"] = n_matching
            metrics[f"{name}_percent"] = (n_matching / len(dataframe)) * 100
        else:
            metrics[f"{name}_count"] = 0
            metrics[f"{name}_percent"] = 0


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
    metrics['tool_use_percent'] = (tool_use_true_count / total_projects) * 100
    metrics['tool_use_count'] = tool_use_true_count

    # Metric 2: Percent of tool_use=True projects where commit_use is also True
    tool_use_true_df = df[df['tool_use']]
    if not tool_use_true_df.empty:
        commit_use_and_tool_use_true = tool_use_true_df['commit_use'].sum()
        metrics['commit_use_in_tool_percent'] = (commit_use_and_tool_use_true / len(tool_use_true_df)) * 100
        metrics['commit_use_in_tool_count'] = commit_use_and_tool_use_true
    else:
        metrics['commit_use_in_tool_percent'] = 0.0
        metrics['commit_use_in_tool_count'] = 0

    # Metric 3: Percent of sampled=True and tool_use=False projects where commit_use is True
    sampled_and_not_tool_use = df[(df['sampled']) & (~df['tool_use'])]
    if not sampled_and_not_tool_use.empty:
        commit_use_in_this_group = sampled_and_not_tool_use['commit_use'].sum()
        metrics['sampled_commit_use_percent'] = (commit_use_in_this_group / len(sampled_and_not_tool_use)) * 100
        metrics['sampled_commit_use_percent'] = len(sampled_and_not_tool_use)
    else:
        metrics['sampled_commit_use_percent'] = 0.0
        metrics['sampled_commit_use_percent'] = 0

    # Metrics 5-9: ignored_tools related
    if 'ignored_tools' in df.columns:
        ignored_tools_count = df['ignored_tools'].sum()
        metrics['ignored_tools_percent'] = (ignored_tools_count / total_projects) * 100
        metrics['ignored_tools_count'] = ignored_tools_count

        # Metric 6: Percent of projects with tool_use=False but ignored_tools=True
        hidden_users_count = df[(~df['tool_use']) & (df['ignored_tools'])].shape[0]
        metrics['ignored_only_percent'] = (hidden_users_count / total_projects) * 100
        metrics['ignored_only_count'] = hidden_users_count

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
