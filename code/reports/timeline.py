import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
from matplotlib.figure import Figure
import glob
import os
import platform
import argparse
from pathlib import Path
from matplotlib.backends.backend_pdf import PdfPages
try:
    import upsetplot
except ImportError:
    print("Warning: 'upsetplot' library not found. To generate the co-adoption plot, please install it with 'pip install upsetplot'")
    upsetplot = None


def find_adoption_files(directory: Path) -> list[Path]:
    """Recursively finds all 'adoption_dates.csv' files in a directory."""
    search_pattern = str(directory / "**" / "adoption_dates.csv")
    return [Path(p) for p in glob.glob(search_pattern, recursive=True)]

def load_adoption_data(files: list[Path]) -> pd.DataFrame:
    """Loads and combines adoption data from multiple CSV files."""
    all_dfs = []
    top_orgs = load_top_organizations()
    for file in files:
        try:
            df = pd.read_csv(file)
            df['project_id'] = file.parent.name
            df['org'] = file.parent.name.split('-')[0]
            is_top_org = any(file.parent.name.startswith(f'{top_org}-') for top_org in top_orgs)
            df['top_org'] = is_top_org
            all_dfs.append(df)
        except pd.errors.EmptyDataError:
            print(f"Warning: Skipping empty file {file}")
            continue

    if not all_dfs:
        return pd.DataFrame()

    combined_df = pd.concat(all_dfs, ignore_index=True)
    combined_df['adoption'] = pd.to_datetime(combined_df['adoption'], utc=True)
    return combined_df

def load_top_organizations() -> set:
    """Loads the top organizations from 'config/patterns/top-orgs.csv'."""

    top_orgs_path = 'config/patterns/top-orgs.csv'
    file_path = Path(top_orgs_path).resolve()

    try:
        with open(file_path, 'r') as f:
            return set(line.strip() for line in f if line.strip())
    except FileNotFoundError:
        print(f"Warning: Top organizations file '{file_path}' not found. Proceeding without it.")
        return set()

def plot_overall_adoption(df: pd.DataFrame, min_date: pd.Timestamp) -> Figure:
    """Plots the cumulative adoption of any tool across all projects."""
    earliest_adoptions = df.loc[df.groupby('project_id')['adoption'].idxmin()]
    earliest_adoptions = earliest_adoptions.sort_values('adoption').reset_index()
    earliest_adoptions['cumulative_projects'] = range(1, len(earliest_adoptions) + 1)

    if not earliest_adoptions.empty:
        last_adoption_date = df['adoption'].max()
        zero_point = pd.DataFrame([{'adoption': min_date, 'cumulative_projects': 0}])
        end_point = pd.DataFrame([{'adoption': last_adoption_date, 'cumulative_projects': earliest_adoptions['cumulative_projects'].iloc[-1]}])
        plot_data = pd.concat([zero_point, earliest_adoptions, end_point], ignore_index=True)
    else:
        plot_data = pd.DataFrame([{'adoption': min_date, 'cumulative_projects': 0}])

    fig, ax = plt.subplots(figsize=(12, 7))
    ax.plot(plot_data['adoption'], plot_data['cumulative_projects'], drawstyle='steps-post')
    ax.fill_between(plot_data['adoption'], plot_data['cumulative_projects'], step='post', alpha=0.3)
    ax.set_title('Overall Tool Adoption Curve', fontsize=16, fontweight='bold')
    ax.set_xlabel('Date', fontsize=12)
    ax.set_ylabel('Cumulative Number of Adopting Projects', fontsize=12)
    if not df.empty:
        ax.set_xlim(min_date, df['adoption'].max())
    plt.tight_layout()
    return fig

def plot_stacked_adoption_by_tool(df: pd.DataFrame, min_date: pd.Timestamp, top_n: int = 10) -> Figure:
    """Plots a stacked area chart of adoption for the top N tools."""
    tool_counts = df['tool'].value_counts()
    top_tools = tool_counts.nlargest(top_n).index
    df['tool_category'] = df['tool'].apply(lambda x: x if x in top_tools else 'Other')

    df_sorted = df.sort_values('adoption')
    pivot_df = df_sorted.pivot_table(index='adoption', columns='tool_category', values='project_id', aggfunc='count', fill_value=0)
    cumulative_df = pivot_df.cumsum()

    if not cumulative_df.empty:
        last_date = df['adoption'].max()
        zero_row = pd.DataFrame(0, index=[min_date], columns=cumulative_df.columns)
        cumulative_df = pd.concat([zero_row, cumulative_df])
        all_dates = cumulative_df.index.union([last_date])
        cumulative_df = cumulative_df.reindex(all_dates).ffill()
    else:
        cumulative_df = pd.DataFrame(index=[min_date, df['adoption'].max() if not df.empty else min_date])

    if not cumulative_df.empty and not cumulative_df.iloc[-1].empty:
        final_counts = cumulative_df.iloc[-1].sort_values(ascending=False)
        cumulative_df = cumulative_df[final_counts.index]

    fig, ax = plt.subplots(figsize=(14, 8))
    cumulative_df.plot.area(stacked=True, ax=ax, linewidth=0)
    ax.set_title(f'Stacked Adoption Curve for Top {top_n} Tools', fontsize=16, fontweight='bold')
    ax.set_xlabel('Date', fontsize=12)
    ax.set_ylabel('Cumulative Adoptions', fontsize=12)
    ax.legend(title='Tool')
    if not df.empty:
        ax.set_xlim(min_date, df['adoption'].max())
    plt.tight_layout()
    return fig

def plot_stacked_adoption_by_organization(df: pd.DataFrame, min_date: pd.Timestamp, top_n: int = 10) -> Figure:
    """Plots a stacked area chart of adoption for the top N organizations."""
    org_counts = df['org'].value_counts()
    top_orgs = org_counts.nlargest(top_n).index
    df_filtered = df[df['org'].isin(top_orgs)].copy()

    df_sorted = df_filtered.sort_values('adoption')
    pivot_df = df_sorted.pivot_table(index='adoption', columns='org', values='project_id', aggfunc='count', fill_value=0)
    cumulative_df = pivot_df.cumsum()

    if not cumulative_df.empty:
        last_date = df['adoption'].max()
        zero_row = pd.DataFrame(0, index=[min_date], columns=cumulative_df.columns)
        cumulative_df = pd.concat([zero_row, cumulative_df])
        all_dates = cumulative_df.index.union([last_date])
        cumulative_df = cumulative_df.reindex(all_dates).ffill()
    else:
        cumulative_df = pd.DataFrame(index=[min_date, df['adoption'].max() if not df.empty else min_date])

    if not cumulative_df.empty and not cumulative_df.iloc[-1].empty:
        final_counts = cumulative_df.iloc[-1].sort_values(ascending=False)
        cumulative_df = cumulative_df[final_counts.index]

    fig, ax = plt.subplots(figsize=(14, 8))
    cumulative_df.plot.area(stacked=True, ax=ax, linewidth=0)
    ax.set_title(f'Stacked Adoption Curve for Top {top_n} Organizations', fontsize=16, fontweight='bold')
    ax.set_xlabel('Date', fontsize=12)
    ax.set_ylabel('Cumulative Adoptions', fontsize=12)
    ax.legend(title='Organization')
    if not df.empty:
        ax.set_xlim(min_date, df['adoption'].max())
    plt.tight_layout()
    return fig

def plot_stacked_adoption_by_most_starred_organization(df: pd.DataFrame, min_date: pd.Timestamp) -> Figure:
    """Plots a stacked area chart of adoption for the top 100 starred organizations."""
    # See https://gitstar-ranking.com/organizations
    df['top_org_category'] = df['top_org'].apply(lambda x: 'Top 100 Starred' if x else 'Others')

    df_sorted = df.sort_values('adoption')
    pivot_df = df_sorted.pivot_table(index='adoption', columns='top_org_category', values='project_id', aggfunc='count', fill_value=0)
    cumulative_df = pivot_df.cumsum()

    if not cumulative_df.empty:
        last_date = df['adoption'].max()
        zero_row = pd.DataFrame(0, index=[min_date], columns=cumulative_df.columns)
        cumulative_df = pd.concat([zero_row, cumulative_df])
        all_dates = cumulative_df.index.union([last_date])
        cumulative_df = cumulative_df.reindex(all_dates).ffill()
    else:
        cumulative_df = pd.DataFrame(index=[min_date, df['adoption'].max() if not df.empty else min_date])

    if not cumulative_df.empty and not cumulative_df.iloc[-1].empty:
        final_counts = cumulative_df.iloc[-1].sort_values(ascending=False)
        cumulative_df = cumulative_df[final_counts.index]

    fig, ax = plt.subplots(figsize=(14, 8))
    cumulative_df.plot.area(stacked=True, ax=ax, linewidth=0)
    ax.set_title(f'Stacked Adoption Curve for Top 100 Starred Organizations', fontsize=16, fontweight='bold')
    ax.set_xlabel('Date', fontsize=12)
    ax.set_ylabel('Cumulative Adoptions', fontsize=12)
    ax.legend(title='Organization')
    if not df.empty:
        ax.set_xlim(min_date, df['adoption'].max())
    plt.tight_layout()
    return fig

def plot_individual_tool_adoption(df: pd.DataFrame, min_date: pd.Timestamp, top_n: int = 16) -> Figure:
    """Plots individual adoption curves for the top N most popular tools."""
    tool_counts = df['tool'].value_counts()
    top_tools = tool_counts.nlargest(top_n).index

    fig, axes = plt.subplots(4, 4, figsize=(20, 20), sharex=True, sharey=True)
    axes = axes.flatten()

    max_y = tool_counts.max() if not tool_counts.empty else 0

    for i, tool in enumerate(top_tools):
        tool_df = df[df['tool'] == tool].sort_values('adoption').reset_index()
        tool_df['cumulative_adoptions'] = range(1, len(tool_df) + 1)

        if not tool_df.empty:
            last_adoption_date = df['adoption'].max()
            zero_point = pd.DataFrame([{'adoption': min_date, 'cumulative_adoptions': 0}])
            end_point = pd.DataFrame([{'adoption': last_adoption_date, 'cumulative_adoptions': tool_df['cumulative_adoptions'].iloc[-1]}])
            plot_data = pd.concat([zero_point, tool_df, end_point], ignore_index=True)
        else:
            plot_data = pd.DataFrame([{'adoption': min_date, 'cumulative_adoptions': 0}])

        axes[i].plot(plot_data['adoption'], plot_data['cumulative_adoptions'], drawstyle='steps-post')
        axes[i].fill_between(plot_data['adoption'], plot_data['cumulative_adoptions'], step='post', alpha=0.3)
        axes[i].set_title(tool, fontsize=12)
        axes[i].set_ylabel('Count', fontsize=10)

    if not df.empty:
        if max_y > 0:
            plt.setp(axes, ylim=(0, max_y * 1.05))
        plt.setp(axes, xlim=(min_date, df['adoption'].max()))

    for i in range(len(top_tools), len(axes)):
        axes[i].set_visible(False)

    fig.suptitle('Individual Adoption Curves for Top 16 Tools', fontsize=20, fontweight='bold')
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    return fig

def plot_individual_tool_adoption_log(df: pd.DataFrame, min_date: pd.Timestamp, top_n: int = 16) -> Figure:
    """Plots individual adoption curves with a logarithmic y-axis."""
    tool_counts = df['tool'].value_counts()
    top_tools = tool_counts.nlargest(top_n).index

    fig, axes = plt.subplots(4, 4, figsize=(20, 20), sharex=True)
    axes = axes.flatten()

    for i, tool in enumerate(top_tools):
        axes[i].set_yscale('log')
        tool_df = df[df['tool'] == tool].sort_values('adoption').reset_index()
        tool_df['cumulative_adoptions'] = range(1, len(tool_df) + 1)

        if not tool_df.empty:
            last_adoption_date = df['adoption'].max()
            # Start from 1 for log scale
            zero_point = pd.DataFrame([{'adoption': min_date, 'cumulative_adoptions': 1}])
            end_point = pd.DataFrame([{'adoption': last_adoption_date, 'cumulative_adoptions': tool_df['cumulative_adoptions'].iloc[-1]}])
            plot_data = pd.concat([zero_point, tool_df, end_point], ignore_index=True)
        else:
            plot_data = pd.DataFrame([{'adoption': min_date, 'cumulative_adoptions': 1}])

        axes[i].plot(plot_data['adoption'], plot_data['cumulative_adoptions'], drawstyle='steps-post')
        axes[i].fill_between(plot_data['adoption'], plot_data['cumulative_adoptions'], step='post', alpha=0.3)
        axes[i].set_title(tool, fontsize=12)
        axes[i].set_ylabel('Count (Log Scale)', fontsize=10)

        # Set y-axis limits, starting just below 1 for visibility
        if not tool_df.empty:
            max_y = tool_df['cumulative_adoptions'].max()
            axes[i].set_ylim(0.8, max_y * 1.2 if max_y > 1 else 2)
        else:
            axes[i].set_ylim(0.8, 2)


    if not df.empty:
        plt.setp(axes, xlim=(min_date, df['adoption'].max()))

    for i in range(len(top_tools), len(axes)):
        axes[i].set_visible(False)

    fig.suptitle('Individual Adoption Curves for Top 16 Tools (Log Scale)', fontsize=20, fontweight='bold')
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    return fig


def plot_ridgeline_adoption(df: pd.DataFrame, min_date: pd.Timestamp, top_n: int = 16) -> Figure:
    """Plots a ridgeline chart of adoption curves for the top N tools."""
    tool_counts = df['tool'].value_counts()
    top_tools = tool_counts.nlargest(top_n).index
    sorted_tools = tool_counts.loc[top_tools].sort_values(ascending=False).index

    colors = sns.color_palette("viridis", n_colors=len(sorted_tools))
    fig, ax = plt.subplots(figsize=(12, 10))

    overlap = 0.7
    y_ticks, y_labels = [], []

    for i, tool in enumerate(reversed(list(sorted_tools))):
        tool_df = df[df['tool'] == tool].sort_values('adoption').reset_index()
        tool_df['cumulative_adoptions'] = range(1, len(tool_df) + 1)

        last_date = df['adoption'].max() if not df.empty else min_date
        zero_point = pd.DataFrame([{'adoption': min_date, 'cumulative_adoptions': 0}])

        if not tool_df.empty:
            end_point = pd.DataFrame([{'adoption': last_date, 'cumulative_adoptions': tool_df['cumulative_adoptions'].iloc[-1]}])
            plot_data = pd.concat([zero_point, tool_df, end_point], ignore_index=True)
        else:
            plot_data = zero_point

        max_adoptions = tool_counts.max() if not tool_counts.empty else 1
        y = plot_data['cumulative_adoptions'] / max_adoptions

        vertical_offset = i * overlap
        ax.plot(plot_data['adoption'], y + vertical_offset, color=colors[i], lw=1.5)
        ax.fill_between(plot_data['adoption'], vertical_offset, y + vertical_offset, alpha=0.5, color=colors[i])

        y_ticks.append(vertical_offset + 0.05)
        y_labels.append(tool)

    ax.set_yticks(y_ticks)
    ax.set_yticklabels(y_labels)
    ax.tick_params(axis='y', length=0)

    for spine in ['left', 'right', 'top']:
        ax.spines[spine].set_visible(False)

    ax.set_title('Ridgeline Plot of Tool Adoption', fontsize=18, fontweight='bold')
    ax.set_xlabel('Date', fontsize=12)

    if not df.empty:
        ax.set_xlim(min_date, df['adoption'].max())
    plt.tight_layout()
    return fig

def plot_adoption_velocity(df: pd.DataFrame, min_date: pd.Timestamp, top_n: int = 16) -> Figure:
    """Plots the number of new adoptions per month for the top N tools."""
    tool_counts = df['tool'].value_counts()
    top_tools = tool_counts.nlargest(top_n).index

    fig, axes = plt.subplots(4, 4, figsize=(20, 20), sharex=True)
    axes = axes.flatten()

    if not df.empty:
        # Ensure adoption is datetime and handle the resampling properly
        df_copy = df.copy()
        df_copy['adoption'] = pd.to_datetime(df_copy['adoption'])

        # Group by tool and resample - ensuring the index is DatetimeIndex
        all_monthly_counts = (
            df_copy.groupby('tool')
            .apply(lambda g: g.set_index('adoption').resample('ME').size(), include_groups=False)
            .unstack(level=0, fill_value=0)
        )

        # Ensure all months from min_date to max_date are present
        max_date = df['adoption'].max()
        full_date_range = pd.date_range(start=min_date, end=max_date, freq='ME')
        all_monthly_counts = all_monthly_counts.reindex(full_date_range, fill_value=0)
    else:
        all_monthly_counts = pd.DataFrame()

    for i, tool in enumerate(top_tools):
        if tool in all_monthly_counts.columns:
            monthly_counts = all_monthly_counts[tool]
            monthly_counts.plot(kind='bar', ax=axes[i], width=0.8)

        axes[i].set_title(tool, fontsize=12)
        axes[i].set_ylabel('New Adoptions', fontsize=10)
        # Format x-axis labels to be more readable (e.g., 'Jan 2025')
        axes[i].set_xticklabels([d.strftime('%b %Y') for d in all_monthly_counts.index], rotation=90)


    for i in range(len(top_tools), len(axes)):
        axes[i].set_visible(False)

    fig.suptitle('Monthly Adoption Velocity for Top 16 Tools', fontsize=20, fontweight='bold')
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    return fig

def plot_coadoption_upset(df: pd.DataFrame, min_subset_size: int = 10) -> Figure:
    """Plots an upset plot of tool co-adoption.

    Args:
        df: DataFrame with adoption data
        min_subset_size: Minimum intersection size to display (default: 10)
    """
    if upsetplot is None:
        fig, ax = plt.subplots()
        ax.text(0.5, 0.5, "upsetplot library not installed.\nPlease run 'pip install upsetplot'",
                ha='center', va='center', fontsize=12, color='red')
        return fig

    # Create a dictionary mapping each tool to the set of projects that adopted it
    tool_to_projects = {}
    for tool in df['tool'].unique():
        tool_to_projects[tool] = df[df['tool'] == tool]['project_id'].unique().tolist()

    # Create upset data from the contents
    upset_data = upsetplot.from_contents(tool_to_projects)

    fig = plt.figure(figsize=(15, 8))
    upsetplot.plot(upset_data, fig=fig, show_counts=True, min_subset_size=min_subset_size)
    plt.suptitle(f'Tool Co-Adoption Matrix (min. {min_subset_size} projects)', fontsize=16)
    return fig

def generate_visualization_report(figures: list[Figure], output_path: Path):
    """Generates a multi-page PDF report."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"📊 Generating PDF report with {len(figures)} visualizations...")

    with PdfPages(output_path) as pdf:
        for i, fig in enumerate(figures):
            pdf.savefig(fig, bbox_inches='tight')
            plt.close(fig)

    print(f"✅ Multi-page report saved as: {output_path}")
    try:
        if platform.system() == "Darwin": os.system(f"open '{output_path}'")
        elif platform.system() == "Windows": os.startfile(str(output_path))
        elif platform.system() == "Linux": os.system(f"xdg-open '{output_path}'")
    except Exception as e:
        print(f"Could not automatically open PDF. Error: {e}")

def main():
    """Main function to find data, generate plots, and create a report."""
    parser = argparse.ArgumentParser(description="Generate a tool adoption report.")
    parser.add_argument("input_dir", type=str, help="Directory to search for adoption data.")
    parser.add_argument("--output", type=str, default="adoption_report.pdf", help="Output PDF file name.")
    parser.add_argument("--min-date", type=str, default="2025-01-01", help="Start date for analysis (YYYY-MM-DD).")
    parser.add_argument("--min-upset-size", type=int, default=10, help="Minimum intersection size for upset plot.")
    args = parser.parse_args()

    input_path = Path(args.input_dir)
    output_path = input_path / args.output
    min_date = pd.to_datetime(args.min_date).tz_localize('UTC')

    print("Searching for adoption data files...")
    files = find_adoption_files(input_path)
    if not files:
        print(f"Error: No 'adoption_dates.csv' files found in '{input_path}'.")
        return

    print(f"Found {len(files)} data files. Loading and processing...")
    df = load_adoption_data(files)
    df = df[df['adoption'] >= min_date].copy()

    if df.empty:
        print(f"Warning: No adoption data found after {min_date.date()}. Report will have empty plots.")

    print("Generating visualizations...")
    figures = [
        plot_overall_adoption(df, min_date),
        plot_stacked_adoption_by_tool(df, min_date),
        plot_stacked_adoption_by_organization(df, min_date),
        plot_stacked_adoption_by_most_starred_organization(df, min_date),
        plot_individual_tool_adoption(df, min_date),
        plot_individual_tool_adoption_log(df, min_date),
        plot_ridgeline_adoption(df, min_date),
        plot_adoption_velocity(df, min_date),
        plot_coadoption_upset(df, min_subset_size=args.min_upset_size)
    ]

    generate_visualization_report(figures, output_path)

if __name__ == "__main__":
    main()
