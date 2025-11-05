import pandas as pd
from pathlib import Path
from reports.common import default_args, filter_df
import subprocess


def _prepare_and_filter_data(
    df: pd.DataFrame,
    metrics: list[str],
    target: str|None,
    filter_dict: dict|None = None,
) -> pd.DataFrame:
    """
    Consolidates data cleaning, filtering, and type conversion.
    """
    df = df.copy()
    # Apply filters if provided
    if filter_dict:
        for col, val in filter_dict.items():
            if col not in df.columns:
                raise ValueError(f"Filter column '{col}' not found in DataFrame.")
            if isinstance(val, dict):
                df[col] = pd.to_numeric(df[col], errors='coerce')
                if 'min' in val:
                    df = df[df[col] >= val['min']]
                if 'max' in val:
                    df = df[df[col] <= val['max']]
            else:
                if isinstance(val, bool):
                    df[col] = df[col].astype(bool)
                df = df[df[col] == val]

    # Convert metric and target columns to appropriate types
    columns_to_process = metrics + ([target] if target else [])
    for col in columns_to_process:
        if df[col].dtype == 'bool' or col == target:
            df[col] = df[col].astype(bool)
        else:
            df[col] = pd.to_numeric(df[col], errors='coerce')

    # Drop rows with NaN values in the specified columns
    df = df.dropna(subset=columns_to_process)

    if len(df) == 0:
        raise ValueError(f"No valid data after cleaning for metrics: {', '.join(columns_to_process)}.")

    return df

def _calculate_deciles(df: pd.DataFrame, decile_metric: str) -> tuple[pd.DataFrame, list[str], list[float]]:
    """
    Bins a metric into deciles and generates corresponding labels.
    Returns the dataframe, range labels, and bin edges.
    """
    bins = pd.qcut(df[decile_metric], q=10, duplicates='drop', retbins=True)
    decile_labels, bin_edges = bins[0], bins[1]
    range_labels = [f"{bin_edges[i]:,.0f}–{bin_edges[i+1]:,.0f}" for i in range(len(bin_edges) - 1)]
    decile_to_range = dict(zip(decile_labels.cat.categories, range_labels))
    df['range_label'] = df[decile_labels.name].map(decile_to_range)
    df['range_label'] = pd.Categorical(df['range_label'], categories=range_labels, ordered=True)

    return df, range_labels, bin_edges

def compute_adoption_by_metric(df, metric, target: str='tool_use'):
    """
    Computes tool adoption rate across deciles of a given metric.
    Returns adoption data and bin edges.
    """
    df = _prepare_and_filter_data(df, metrics=[metric], target=target)
    df, range_labels, bin_edges = _calculate_deciles(df, metric)

    adoption_by_decile = df.groupby('range_label')[target].mean().reset_index()
    adoption_by_decile['tool_adoption_rate'] = adoption_by_decile[target] * 100

    return adoption_by_decile, bin_edges

def sanitize_metric_name(name: str) -> str:
    """Convert metric name to valid LaTeX command name."""
    return name.replace('_', '').replace('-', '')

def number_to_word(n: int) -> str:
    """Convert number to word for LaTeX command names."""
    words = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten']
    return words[n] if n < len(words) else str(n)

def format_number_compact(num: float) -> str:
    """
    Format numbers with K/M suffixes for large values.
    Examples:
        123 -> "123"
        1234 -> "1.2K"
        12345 -> "12K"
        123456 -> "123K"
        1234567 -> "1.2M"
        12345678 -> "12M"
    """
    if abs(num) < 1000:
        return f"{num:.0f}"
    elif abs(num) < 1_000_000:
        # Thousands
        k_value = num / 1000
        if k_value < 10:
            return f"{k_value:.1f}K"
        else:
            return f"{k_value:.0f}K"
    else:
        # Millions
        m_value = num / 1_000_000
        if m_value < 10:
            return f"{m_value:.1f}M"
        else:
            return f"{m_value:.0f}M"

def generate_latex_table(df: pd.DataFrame, metrics_to_plot: list[str], focus_metrics: list[str], screen_names: dict[str,str], scale_factor: float = 2):
    """
    Generates a single LaTeX table with all metrics, including sparklines.
    """
    latex_commands = []
    table_rows = []
    merge_size = len(focus_metrics) + 1

    # Collect all data first
    all_data = {}
    plot_metric: list[str] = [sanitize_metric_name(m) for m in metrics_to_plot]
    foc_metric: list[str] = [sanitize_metric_name(f) for f in focus_metrics]

    for metric, sanitized_metric in zip(metrics_to_plot, plot_metric):
        all_data[sanitized_metric] = {}
        screen_names[sanitized_metric] = screen_names[metric]
        for focus_metric, sanitized_focus_metric in zip(focus_metrics, foc_metric):
            adoption_data, bin_edges = compute_adoption_by_metric(df, metric, target=focus_metric)
            all_data[sanitized_metric][sanitized_focus_metric] = {
                'adoption': adoption_data,
                'bin_edges': bin_edges
            }
            screen_names[sanitized_focus_metric] = screen_names[focus_metric]



    # Generate LaTeX commands for values
    for metric in plot_metric:

        for focus_metric in foc_metric:
            data = all_data[metric][focus_metric]
            bin_edges = data['bin_edges']
            adoption = data['adoption']

            # Commands for bin edges (decile boundaries)
            for i in range(len(bin_edges) - 1):
                decile_word = number_to_word(i)
                cmd_name = f"\\{metric}{focus_metric}Decile{decile_word}Boundary"
                value = format_number_compact(bin_edges[i]) # i + 1 ? +1]:.0f}"
                latex_commands.append(f"\\newcommand{{{cmd_name}}}{{{value}}}")

            # Commands for adoption rates
            for i, row in adoption.iterrows():
                decile_word = number_to_word(i)
                cmd_name = f"\\{metric}{focus_metric}Decile{decile_word}"
                value = f"{row['tool_adoption_rate']:.2f}\\%"
                latex_commands.append(f"\\newcommand{{{cmd_name}}}{{{value}}}")

    # Generate sparkline commands
    for metric in plot_metric:

        for focus_metric in foc_metric:
            # File adoption sparkline
            data = all_data[metric][focus_metric]['adoption']
            values = [f"{row['tool_adoption_rate'] * scale_factor:.2f}" for _, row in data.iterrows()]
            # coords = " ".join([f"({i},{val})" for i, val in enumerate(values)])
            coords = ", ".join(values)
            sparkline_cmd = f"\\newcommand{{\\{metric}{focus_metric}Sparkline}}{{\\sparklineTikzBars{{{coords}}}}}"
            latex_commands.append(sparkline_cmd)

    # Generate table header
    table_header = """
\\begin{table}[ht]
\\centering
\\caption{File adoption statistics versus project-level metrics, by deciles}
\\label{tab:file_adoption}
\\scriptsize
"""
    table_header += "\\begin{tabular}{l|l|l|" + "c" * 10 + "}\n\\hline\n"
    table_header += "\\toprule"
    table_header += "\\textbf{Metric} & \\textbf{Aspect} & "
    table_header += " \\textbf{Sparkline} & "
    table_header += " & ".join([f"\\textbf{{D{i+1}}}" for i in range(10)])
    table_header += " \\\\\n\\midrule\n"

    # Generate table rows
    for metric in plot_metric:
        metric_display = screen_names[metric] if metric in screen_names else metric.replace('_', ' ').title()

        # Get number of actual deciles (might be less than 10 due to duplicates)
        first_focus = foc_metric[0]
        n_deciles = len(all_data[metric][first_focus]['adoption'])

        # Row 1: Decile boundaries
        row1 = "\\midrule\n"
        row1 += f"\\multirow{{{merge_size}}}{{*}}{{{metric_display}}} & Deciles & "
        row1 += f" \\multirow{{{merge_size}}}{{*}}{{}} & "
        decile_cells = []
        for i in range(n_deciles):
            decile_word = number_to_word(i)
            decile_cells.append(f"\\{metric}{first_focus}Decile{decile_word}Boundary")
        # Pad with empty cells if fewer than 10 deciles
        decile_cells.extend([''] * (10 - n_deciles))
        row1 += " & ".join(decile_cells)
        # row1 += " \\\\\n\\cline{3-13}\n"
        row1 += " \\\\\n " # \\cline{3-13}\n"

        for focus_metric in foc_metric:
            focus_metric_display = screen_names[focus_metric] if focus_metric in screen_names else focus_metric.replace('_', ' ').title()

            # Row 2: File adoption ratio (total_files)
            row2 = f" & {focus_metric_display} & "
            row2 += f" \\{metric}{focus_metric}Sparkline & "
            cells = []
            for i in range(n_deciles):
                decile_word = number_to_word(i)
                cells.append(f"\\{metric}{focus_metric}Decile{decile_word}")
            cells.extend([''] * (10 - n_deciles))
            row2 += " & ".join(cells)
            # row2 += f" \\\\\n\\cline{{3-13}}\n"
            row2 += " \\\\\n " # \\cline{3-13}\n"
            row1 += row2

        table_rows.append(row1)

    # Combine everything
    table_end = "\\bottomrule\n\\end{tabular}\n\\end{table}"

    full_latex = "% LaTeX Commands\n"
    full_latex += "\n".join(latex_commands)
    full_latex += "\n\n% Table\n"
    full_latex += table_header
    full_latex += "".join(table_rows)
    full_latex += table_end

    return full_latex




def all_metric_report(df):
    metrics_to_plot = ['code_lines', 'age_years', 'contributors', 'commits', 'total_issues', 'total_pull_requests']
    focus_metrics = ['total_files'] #, 'overall_r']
    screen_names = {f'code_lines' : "LOC", 'age_years': "Age (years)", 'contributors': "Contributors", 'commits': "Commits", 'total_issues': "Issues", 'total_pull_requests': "Pull Request", 'total_files': "File", 'overall_r': "Commit"}

    latex_output = generate_latex_table(df, metrics_to_plot, focus_metrics, screen_names, scale_factor=3.5)
    print(latex_output)


    # Optionally save to file
    output_path = Path('decile_report.tex')
    with open(output_path, 'w') as f:
        f.write(latex_output)
    print(f"\n\nLaTeX table saved to {output_path}")

if __name__ == "__main__":
    # need to account for .gitignored files here!!!...
    # maybe just take the original file for this, not the combined bla bla...
    # consolidated data does not have gitignore only files
    # or commit only files.
    # should have them with bools from the directories
    # change consolidate_metrics for this ...
    parser = default_args("Generates decile-based adoption statistics ")
    args = parser.parse_args()

    df1: pd.DataFrame = pd.read_csv(args.input)
    full_project_list = pd.read_csv("../data/projects-29-08.csv")
    #full_project_list = full_project_list[['github_url','project_name']]
    df = pd.merge(df1, full_project_list, on='github_url', how="outer", suffixes=('_1', ''))
    print(df.shape)
    print(df.head())
    print(df.columns)

    df['total_files'] = df['total_files'].notna()
    df['overall_r'] = df['overall_r'].notna()


    df = filter_df(df, args, "github_url")

    all_metric_report(df)
    subprocess.run("cat decile_report.tex | pbcopy", shell=True, check=True)
    print("\n\n ready to paste!")
