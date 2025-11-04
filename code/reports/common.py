# reports/common.py
import pandas as pd
import glob
import argparse
import re
from pathlib import Path
import platform
import os
import sys
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from utils.parallel import run_parallel



def find_and_select_report(experiment_dir: Path, use_default=True) -> Path | None:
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

    if use_default:
        print(f"Using default report: {reports[0].name}")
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

def process_subdirectory(task: dict[str]) -> list[pd.DataFrame]:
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


def load_data_basic(
    folder: str,
    filename: str = "ratios.csv",
    max_workers: int = 8,
    exclude_dirs: list[str]|None = None,
    in_subfolder: bool = False
) -> list[pd.DataFrame]:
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
    df_list:list[pd.DataFrame] = []
    for result in results:
        if result:  # result is a list of DataFrames
            df_list.extend(result)

    if not df_list:
        return [pd.DataFrame()]

    return df_list

def load_data(
    folder: str,
    filename: str = "ratios.csv",
    max_workers: int = 8,
    exclude_dirs: list[str]|None = None,
    in_subfolder: bool = False
) -> pd.DataFrame:
    dataframes = load_data_basic(folder, filename, max_workers, exclude_dirs, in_subfolder)

    # Phase 4: Merge all DataFrames
    combined_df = pd.concat(dataframes, ignore_index=True)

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

def get_deciles(series: pd.Series) -> tuple[pd.Series, pd.Series|pd.Categorical]:
    """Return both:
      * bounds : pd.Series
          Decile boundaries (as a float Series indexed by percentile).
      * bucket : pd.Categorical or pd.Series
        A Series of decile labels for each observation
    """
    bounds = series.quantile([i/10 for i in range(1, 10)])
    bucket = pd.qcut(series, q=10,duplicates="drop")
    return bounds, bucket

def combine_seaborn_figures(fig_list: list[Figure], nrows: int | None = None,
                           ncols: int | None = None,
                           figsize: tuple[float, float] | None = None) -> Figure:
    """
    Combine multiple seaborn figures into a single figure by pickling/unpickling.
    """
    n_plots = len(fig_list)

    if nrows is None and ncols is None:
        ncols = min(3, n_plots)
        nrows = (n_plots + ncols - 1) // ncols
    elif nrows is None:
        nrows = (n_plots + ncols - 1) // ncols
    elif ncols is None:
        ncols = (n_plots + nrows - 1) // nrows

    if figsize is None:
        figsize = (6 * ncols, 4 * nrows)

    # Create new figure
    combined_fig, axes = plt.subplots(nrows, ncols, figsize=figsize, squeeze=False)

    for idx, fig in enumerate(fig_list):
        if idx >= nrows * ncols:
            break

        row = idx // ncols
        col = idx % ncols
        target_ax = axes[row, col]

        # Get original axis
        if fig.axes:
            orig_ax = fig.axes[0]

            # Serialize and deserialize to clone the axis content
            #buf = io.BytesIO()
            #pickle.dump(orig_ax, buf)
            #buf.seek(0)

            try:
                # This creates a copy of the axis
                # cloned_ax = pickle.load(buf)

                # Copy the content manually
                target_ax.clear()
                for line in orig_ax.get_lines():
                    target_ax.plot(line.get_xdata(), line.get_ydata(),
                                  color=line.get_color(), linewidth=line.get_linewidth(),
                                  linestyle=line.get_linestyle(), marker=line.get_marker(),
                                  label=line.get_label())

                for patch in orig_ax.patches:
                    from matplotlib.patches import Rectangle
                    new_patch = Rectangle(patch.get_xy(), patch.get_width(), patch.get_height(),
                                        facecolor=patch.get_facecolor(), edgecolor=patch.get_edgecolor(),
                                        linewidth=patch.get_linewidth(), alpha=patch.get_alpha())
                    target_ax.add_patch(new_patch)

                # Copy text elements
                target_ax.set_xlabel(orig_ax.get_xlabel())
                target_ax.set_ylabel(orig_ax.get_ylabel())
                target_ax.set_title(orig_ax.get_title())
                target_ax.set_xlim(orig_ax.get_xlim())
                target_ax.set_ylim(orig_ax.get_ylim())

                # Copy legend
                if orig_ax.get_legend():
                    handles, labels = orig_ax.get_legend_handles_labels()
                    if handles:
                        target_ax.legend(handles, labels)

            except Exception as e:
                print(f"Warning: Could not fully copy plot {idx}: {e}")

        plt.close(fig)

    # Hide unused subplots
    for i in range(n_plots, nrows * ncols):
        row = i // ncols
        col = i % ncols
        axes[row, col].set_visible(False)

    plt.tight_layout()
    return combined_fig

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



def default_args(script_help: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=script_help)
    _ = parser.add_argument("input", help="CSV file or dir containing overall metrics of projects to analyse")
    _ = parser.add_argument('--exclude', type=str, default='', help='Comma-separated list of patterns to exclude from github_url')
    _ = parser.add_argument('--select', type=str, default='', help='Comma-separated list of patterns to select from github_url')
    return parser

def filter_df(df: pd.DataFrame, args: argparse.Namespace, col: str = "github_url") -> pd.DataFrame:
    # Parse the lists
    exclude_list: list[str] = [item.strip() for item in args.exclude.split(',') if item.strip()]
    select_list: list[str] = [item.strip() for item in args.select.split(',') if item.strip()]

    print(f"Original dataframe shape: {df.shape}")
    print(f"Select list: {select_list}")
    print(f"Exclude list: {exclude_list}")

    # Apply select filter first (if specified)
    if select_list:
        # Escape special regex characters and join with |
        import re
        pattern = '|'.join(re.escape(item) for item in select_list)
        mask = df[col].str.contains(pattern, case=False, na=False, regex=True)
        df = df[mask]
        print(f"After select filter: {df.shape}")

    # Apply exclude filter (if specified)
    if exclude_list:
        import re
        pattern = '|'.join(re.escape(item) for item in exclude_list)
        mask = ~df[col].str.contains(pattern, case=False, na=False, regex=True)
        df = df[mask]
        print(f"After exclude filter: {df.shape}")

    return df


if __name__ == "__main__":
    parser = default_args("Computes basic adoption statistics ")
    args = parser.parse_args()
    # you could add report-specific args here
    path = find_and_select_report(Path(args.input))

    df: pd.DataFrame = pd.read_csv(path)
    df = filter_df(df, args, "github_url")

    # Print basic report using the common function
    metrics = calculate_metrics_for_group(df, 'Overall')
    print("\n" + "="*80)
    print("BASIC REPORT")
    print("="*80)
    for key, value in metrics.items():
        if key != 'group':
            print(f"{key.replace('_', ' ').title()}: {value:.2f}")
    print("="*80)
