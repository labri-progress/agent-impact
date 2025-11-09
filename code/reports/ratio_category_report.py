
from reports.common import default_args, generate_visualization_report
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
from matplotlib.pyplot import Figure
from matplotlib.ticker import PercentFormatter
from pathlib import Path

style = "white"

def plot_ratio_categories(df: pd.DataFrame, metrics: list[str], ylims_pos = True):
    """
    Creates a violin plot for the given metrics and generates a PDF report.
    """
    # Melt the dataframe for plotting
    melted_df = df.melt(id_vars=[], value_vars=metrics, var_name='Metric', value_name='Value')
    melted_df['Metric'] = melted_df['Metric'].str.replace('_r', '').str.replace('_', ' ').str.title()

    # Create violin plot
    sns.set_style(style)
    fig, ax = plt.subplots(figsize=(14, 8))

    sns.violinplot(data=melted_df, x='Metric', y='Value', palette="viridis", inner="box", linewidth=1.5, cut=0, ax=ax)

    if ylims_pos:
        ax.set_ylim(-5, 105)
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))

    ax.set_title('Distribution of Ratio Metrics by Category', fontsize=18, fontweight='bold')
    ax.set_xlabel('Metric Category', fontsize=14)
    ax.set_ylabel('Ratio (%)', fontsize=14)
    plt.xticks(rotation=45, ha='right', fontsize=12)
    plt.yticks(fontsize=12)
    plt.tight_layout()
    return fig

def add_delta_metric(df, m):
    delta_m = f'delta_{m}'
    df[delta_m] = df[m] / df['overall_r']
    return delta_m


if __name__ == "__main__":
    """Main function to find data, generate plots, and create a report."""
    parser = default_args("Analyse commit ratios")
    args = parser.parse_args()

    df = pd.read_csv(args.input)
    df = df[df['commit_use']]
    df = df[df['overall_r'] > 0]
    print(df.head())

    # Metrics to plot
    metrics = ['overall_r', 'code_r', 'documentation_r', 'configuration_r', 'files_r', 'contributors_r']

    deltas = []
    for m in ['code_r', 'documentation_r', 'configuration_r']:
        deltas.append(add_delta_metric(df, m))

    # Generate PDF report
    dir_path = Path(args.input).parent
    output_path = dir_path / 'reports/ratio_category_report.pdf'
    figs = []
    for min in [0, 10, 20, 50]:
        df = df[df['since_adoption_commits'] > min]
        print("****************** shape is: ", df.shape)
        figs.append(plot_ratio_categories(df, metrics))
        figs.append(plot_ratio_categories(df, deltas, ylims_pos=False))



    # Generate PDF report
    generate_visualization_report(figs, output_path)
