# reports/common.py
import pandas as pd
import glob
import argparse
from pathlib import Path
from typing import List, Dict, Optional
import platform
import os
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from utils.parallel import run_parallel

def find_and_select_report(experiment_dir: Path) -> Path | None:
    """Finds analysis reports and lets the user select one."""
    reports = list(experiment_dir.glob('analysis_report_*.csv')) + \
              list(experiment_dir.glob('tmp_analysis_*.csv'))

    if not reports:
        print("No analysis reports found to retry from.", file=sys.stderr)
        return None

    def sort_key(path: Path) -> int:
        try:
            # Extracts the number from filenames like 'analysis_report_12345.csv'
            return int(path.stem.split('_')[-1])
        except (ValueError, IndexError):
            return 0

    reports.sort(key=sort_key, reverse=True)

    if len(reports) == 1:
        print(f"Found one report: {reports[0].name}")
        return reports[0]

    print("Multiple reports found. Please choose one to use as a baseline:")
    for i, report in enumerate(reports):
        default_str = " (default)" if i == 0 else ""
        print(f"  [{i+1}] {report.name}{default_str}")

    while True:
        try:
            choice = input(f"Enter number (1-{len(reports)}) or press Enter for default: ").strip()
            if not choice:
                return reports[0]
            choice_idx = int(choice) - 1
            if 0 <= choice_idx < len(reports):
                return reports[choice_idx]
            else:
                print("Invalid number.", file=sys.stderr)
        except ValueError:
            print("Please enter a valid number.", file=sys.stderr)
        except (KeyboardInterrupt, EOFError):
            print("\nSelection cancelled.", file=sys.stderr)
            return None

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
    keep_only_monthly = task.get('keep_only_monthly', True)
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
        if not dataframe.empty:
            # Check if bool_metric is a string (column name) or a boolean array/Series
            if isinstance(bool_metric, str):
                n_matching = dataframe[bool_metric].sum()
            else:
                # bool_metric is already a boolean Series/array
                n_matching = bool_metric.sum()

            metrics[f"{name}_denominator"] = len(dataframe)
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

    # Metric 3: Percent of tool_use=False projects where ignored_tools is True
    hidden_users = (~df['tool_use']) & (df['ignored_tools'])
    percent_df(df, hidden_users, 'ignored_tools_only')

    # Metric 4: Percent of ignored_tools is True
    percent_df(df, 'ignored_tools', 'ignored_tools_all')

    # metric 4: total tool users (ignored and files)
    # total_tool_users = df[(df['tool_use']) | (df['ignored_tools'])]
    #percent_df(total_tool_users, 'ignored_tools', 'all_file_based_use')
    total_tool_users_mask = (df['tool_use']) | (df['ignored_tools'])
    percent_df(df,  total_tool_users_mask, 'all_file_based_use')

    total_tool_users_mask = (df['tool_use']) | (df['ignored_tools'])
    percent_df(df[total_tool_users_mask], 'commit_use' , 'commit_use_all_file_users')

    # Metric 5: Percent of sampled=True and tool_use=False projects where commit_use is True
    #sampled_and_not_tool_use = df[(df['sampled']) & (~df['tool_use'])]
    #percent_df(sampled_and_not_tool_use, 'commit_use', 'sampled_commit_use')

    # Metric 5: Percent of sampled=True, tool_use=False, and ignored_tools=False projects where commit_use is True
    sampled_and_not_tool_use_all = df[(df['sampled']) & (~df['tool_use'])  & (~df['ignored_tools'])]
    percent_df(sampled_and_not_tool_use_all, 'commit_use', 'sampled_commit_use')

    # Metric 8: Refined extrapolated overall % of users
    known_users_count = df[df['tool_use'] | df['ignored_tools']].shape[0]
    print("known users count", known_users_count)
    extrapolation_group_total = df[(~df['tool_use']) & (~df['ignored_tools'])].shape[0]
    metrics["extrapolation_group_count"] = extrapolation_group_total
    sampled_extrapolation_group = df[(df['sampled']) & (~df['tool_use']) & (~df['ignored_tools'])]
    print("sampled extrapolation group count", sampled_extrapolation_group.shape[0])


    commit_use_rate_in_sample = 0.0
    if not sampled_extrapolation_group.empty:
        commit_use_rate_in_sample = sampled_extrapolation_group['commit_use'].sum() / len(sampled_extrapolation_group)
        print("commit_use_rate_in_sample", commit_use_rate_in_sample)


    extrapolated_commit_users = extrapolation_group_total * commit_use_rate_in_sample
    print("Extrapolated commit users", extrapolated_commit_users)
    metrics['extrapolated_commit_users'] = extrapolated_commit_users

    total_users_refined = known_users_count + extrapolated_commit_users
    metrics['known_users_count'] = known_users_count
    metrics['all_total_users_estimate'] = total_users_refined
    metrics['overall_adoption_rate_percent'] = (total_users_refined / total_projects) * 100

    high_estimate_commit_users = extrapolated_commit_users / (metrics['commit_use_all_file_users_percent'] / 100)
    high_estimate_total_users_refined = known_users_count + high_estimate_commit_users
    metrics['high_estimate_commit_users'] = high_estimate_commit_users
    metrics['high_estimate_total_users_estimate']  = high_estimate_total_users_refined
    metrics['high_estimate_overall_adoption_rate_percent'] = (high_estimate_total_users_refined / total_projects) * 100

    return metrics

def calculate_metrics_for_group_old(df: pd.DataFrame, group_name: str) -> Dict:
    """
    Calculate all metrics from print_basic_report for a given group.

    Returns a dictionary with all metric values.
    """
    def percent_df(dataframe, bool_metric, name):
        if not dataframe.empty:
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


def metrics_to_latex(metrics):

    # -*- coding: utf-8 -*-

    print("\n%" + "="*80)
    print("% LATEX COMMAND DEFINITIONS")
    print("% GENERATED BY reports/common.py, can be updated")
    print("\n%" + "="*80)

    def to_camel_case(s: str) -> str:
        """Convert snake_case to CamelCase."""
        return ''.join(word.capitalize() for word in s.split('_'))

    # Generate LaTeX command definitions
    for key, value in metrics.items():
        if key == 'group':
            continue
        cmd_name = to_camel_case(key)
        if key.endswith('percent'):
            # float formatting with commas and 2 decimal places (e.g. 12,345.67)
            val_str = f"{value:,.2f}\\%"
        else:
            # integer-style formatting with commas (e.g. 12,345)
            val_str = f"{int(round(value)):,}"

        print(f"\\newcommand\\{cmd_name}{{{val_str}}}")

    print("\n%" + "="*80)
    print("% LATEX TABLE")
    print("% GENERATED BY reports/common.py, but manually modified, best not to update if possible")
    print("\n%" + "="*80)

    # Define boolean column mapping logic
    def bool_flags(name):
        """Return (tool, ignored, sampled, commit) with checkmarks or crosses."""
        tool = '\\checkmark' if 'tool' in name else '\\xmark'
        ignored = '\\checkmark' if 'ignored' in name else '\\xmark'
        sampled = '\\checkmark' if 'sampled' in name else '\\xmark'
        commit = '\\checkmark' if 'commit' in name else '\\xmark'
        return tool, ignored, sampled, commit

    # Group metrics into denominator/count/percent sets
    groups = {}
    for key in metrics.keys():
        if key == 'group':
            continue
        base = key
        for suffix in ['_denominator', '_count', '_percent']:
            if key.endswith(suffix):
                base = key[: -len(suffix)]
                groups.setdefault(base, {})[suffix[1:]] = key
                break
        else:
            groups.setdefault(key, {})['single'] = key

    # Split into grouped and single metrics
    grouped_metrics = {b: g for b, g in groups.items() if any(k in g for k in ['denominator', 'count', 'percent'])}
    single_metrics = {b: g for b, g in groups.items() if list(g.keys()) == ['single']}

    print(r"\begin{tabular}{lccccccc}")
    print(r"\toprule")
    print(r"Metric & Tool & Ignored & Sampled & Commit & Count & Denominator & Percent \\")
    print(r"\midrule")

    # Print grouped metrics
    for base, parts in sorted(grouped_metrics.items()):
        tool, ignored, sampled, commit = bool_flags(base)
        count_cmd = f"\\{to_camel_case(parts['count'])}" if 'count' in parts else "-"
        denom_cmd = f"\\{to_camel_case(parts['denominator'])}" if 'denominator' in parts else "-"
        percent_cmd = f"\\{to_camel_case(parts['percent'])}" if 'percent' in parts else "-"
        metric_name = base.replace('_', ' ').title()
        print(f"{metric_name} & {tool} & {ignored} & {sampled} & {commit} & {count_cmd} & {denom_cmd} & {percent_cmd} \\\\")

    print(r"\midrule")
    print(r"\multicolumn{8}{l}{\textbf{Other Metrics}} \\")
    for base, parts in sorted(single_metrics.items()):
        cmd_name = to_camel_case(base)
        metric_name = base.replace('_', ' ').title()
        print(f"{metric_name} & - & - & - & - & \\{cmd_name} & - & - \\\\")

    print(r"\bottomrule")
    print(r"\end{tabular}")
    print("="*80)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the data visualization report")
    parser.add_argument("input", help="CSV file or dir containing overall metrics of projects to analyse")
    parser.add_argument('--exclude', type=str, default='', help='Comma-separated list of patterns to exclude from github_url')
    parser.add_argument('--select', type=str, default='', help='Comma-separated list of patterns to select from github_url')
    args = parser.parse_args()

    path = find_and_select_report(Path(args.input))

    df = pd.read_csv(path)

    # Parse the lists
    exclude_list = [item.strip() for item in args.exclude.split(',') if item.strip()]
    select_list = [item.strip() for item in args.select.split(',') if item.strip()]

    # Apply select filter first (if specified)
    if select_list:
        mask = df['github_url'].str.contains('|'.join(select_list), case=False, na=False, regex=False)
        df = df[mask]
        print(f"After select filter: {df.shape}")

    if exclude_list:
        mask = ~df['github_url'].str.contains('|'.join(exclude_list), case=False, na=False, regex=False)
        df = df[mask]
        print(f"After exclude filter: {df.shape}")


    # Print basic report using the common function
    metrics = calculate_metrics_for_group(df, 'Overall')
    print("\n" + "="*80)
    print("BASIC REPORT")
    print("="*80)
    for key, value in metrics.items():
        if key != 'group':
            print(f"{key.replace('_', ' ').title()}: {value:.2f}")
    print("="*80)

    if False:
        metrics = calculate_metrics_for_group_old(df, 'Overall')
        print("\n" + "="*80)
        print("BASIC REPORT")
        print("="*80)
        for key, value in metrics.items():
            if key != 'group':
                print(f"{key.replace('_', ' ').title()}: {value:.2f}")
        print("="*80)

    metrics_to_latex(metrics)
