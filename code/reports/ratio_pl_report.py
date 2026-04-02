from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.pyplot import Figure
from matplotlib.ticker import PercentFormatter
from reports.common import default_args, generate_visualization_report, set_input_path, read_dataframe

style = "white"


def plot_ratio_categories(df: pd.DataFrame, metrics: list[str], ylims_pos=True):
    """
    Creates a violin plot for the given metrics and generates a PDF report.
    """
    # Melt the dataframe for plotting
    melted_df = df.melt(
        id_vars=[], value_vars=metrics, var_name="Metric", value_name="Value"
    )
    melted_df["Metric"] = (
        melted_df["Metric"].str.replace("_r", "").str.replace("_", " ").str.title()
    )

    # Create violin plot
    sns.set_style(style)
    fig, ax = plt.subplots(figsize=(14, 8))

    sns.violinplot(
        data=melted_df,
        x="Metric",
        y="Value",
        palette="viridis",
        inner="box",
        linewidth=1.5,
        cut=0,
        ax=ax,
    )

    if ylims_pos:
        ax.set_ylim(-5, 105)
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))

    ax.set_title(
        "Distribution of Ratio Metrics by Category", fontsize=18, fontweight="bold"
    )
    ax.set_xlabel("Metric Category", fontsize=14)
    ax.set_ylabel("Ratio (%)", fontsize=14)
    plt.xticks(rotation=45, ha="right", fontsize=12)
    plt.yticks(fontsize=12)
    plt.tight_layout()
    return fig


def plot_binned_histogram(
    df: pd.DataFrame,
    metrics: list[str],
    bins: list[float | int],
    labels: list[str],
    filter: bool = True,
    ratios=[],
    palette="viridis",
):
    """
    Creates a binned histogram showing the distribution of ratio values
    across adoption categories: Experimental (0-1%), Limited (1-5%),
    Consistent (5-20%), and Pervasive (20%+).
    """

    # Prepare data for plotting
    bin_counts = []
    metric_names = []

    for i, language in enumerate(metrics):
        # Clean metric name for display
        if ratios:
            metric = f"delta_{language}_r"
            commits = f"{language}_c"
        else:
            metric = f"{language}_r"
            commits = f"{language}_c"

        clean_name = metric.replace("_r", "").replace("_", " ").title()

        # check if this threshold has an impact on the metrics!!!
        # if it is high, low, how much of a change is that ....
        if filter:
            filtered_df = df[df[metric].notna()]
            filtered_df = filtered_df[filtered_df[commits] > 10]

            filtered_df = filtered_df[filtered_df[metric] > 0]
        else:
            filtered_df = df[df[metric].notna()]
            filtered_df = filtered_df[filtered_df[commits] > 20]

            if ratios:
                filtered_df = filtered_df[
                    filtered_df[ratios[i]] > 1
                ]  # very small ratios would swing wildly?
        if language == "Groovy":
            print(filtered_df[metric])
        print("%%%%%%%%%%%%%%%%%%%%%%", metric)
        print(filtered_df.shape)
        print()
        print()
        clean_name = f"{clean_name} ({len(filtered_df)})"
        # Bin the data
        binned = pd.cut(filtered_df[metric], bins=bins, labels=labels, right=False)
        counts = binned.value_counts(normalize=True).sort_index() * 100

        for label in labels:
            if label in counts.index:
                bin_counts.append(counts[label])
            else:
                bin_counts.append(0)
            metric_names.append(clean_name)

    # Create dataframe for plotting
    plot_df = pd.DataFrame(
        {
            "Metric": metric_names,
            "Adoption Category": labels * len(metrics),
            "Percentage": bin_counts,
        }
    )

    # Create bar plot
    sns.set_style(style)
    fig, ax = plt.subplots(figsize=(14, 8))

    sns.barplot(
        data=plot_df,
        x="Metric",
        y="Percentage",
        hue="Adoption Category",
        palette=palette,
        ax=ax,
    )

    ax.set_ylim(0, 100)
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))
    ax.set_title(
        "Distribution of Ratio Metrics by Adoption Category",
        fontsize=18,
        fontweight="bold",
    )
    ax.set_xlabel("Metric Category", fontsize=14)
    ax.set_ylabel("Percentage of Projects (%)", fontsize=14)
    plt.xticks(rotation=45, ha="right", fontsize=12)
    plt.yticks(fontsize=12)
    ax.legend(title="Adoption Category", fontsize=11, title_fontsize=12)
    plt.tight_layout()
    return fig


def plot_binned_histogram_ref(
    df: pd.DataFrame,
    metrics: list[str],
    bins: list[float | int],
    labels: list[str],
    reference_metric: str = None,
    min_observations: int = 0,
    filter: bool = True,
    ratios=[],
):
    """
    Creates a binned histogram showing the distribution of ratio values
    across adoption categories. If a reference_metric is provided, displays
    the difference between each metric's distribution and the reference distribution.

    Parameters:
    -----------
    df : pd.DataFrame
        Input dataframe
    metrics : list[str]
        List of metric column names to analyze
    bins : list[float|int]
        Bin edges for categorization
    labels : list[str]
        Labels for each bin
    reference_metric : str, optional
        Metric to use as reference. Differences will be shown relative to this metric.
    min_observations : int, optional
        Minimum number of observations required for a metric to be included
    filter : bool
        Whether to filter out zero values
    ratios : list
        Alternative columns to check for > 0 if filter is False
    """
    # Calculate reference distribution if provided
    reference_dist = None

    if reference_metric not in metrics:
        raise ValueError(
            f"Reference metric '{reference_metric}' not found in metrics list"
        )

    if filter:
        ref_filtered = df[df[reference_metric].notna()]  # & (df[reference_metric] > 0)]
    else:
        ref_filtered = df[df[reference_metric].notna()]
        if ratios:
            ref_idx = metrics.index(reference_metric)
            ref_filtered = ref_filtered[ref_filtered[ratios[ref_idx]] > 0]

    ref_binned = pd.cut(
        ref_filtered[reference_metric], bins=bins, labels=labels, right=False
    )
    reference_dist = ref_binned.value_counts(normalize=True).sort_index() * 100
    print(f"Reference metric: {reference_metric} ({len(ref_filtered)} observations)")
    print(f"Reference distribution:\n{reference_dist}\n")

    # Prepare data for plotting
    bin_counts = []
    metric_names = []
    valid_metrics = []

    for i, language in enumerate(metrics):
        # Skip the reference metric itself when showing differences
        if reference_dist is not None and language == reference_metric:
            print(f"{'=' * 50}")
            print(f"Metric: {language} (REFERENCE - skipped in plot)")
            continue

        metric = f"{language}_r"
        commits = f"{language}_c"

        # Filter data
        if filter:
            filtered_df = ref_filtered[
                ref_filtered[metric].notna()
            ]  # & (ref_filtered[metric] > 0)]
            filtered_df = filtered_df[filtered_df[commits] > 10]
        else:
            filtered_df = ref_filtered[ref_filtered[metric].notna()]
            if ratios:
                filtered_df = filtered_df[filtered_df[ratios[i]] > 0]

        print(f"{'=' * 50}")
        print(f"Metric: {metric}")
        print(f"Observations: {filtered_df.shape[0]}")

        # Check if metric meets minimum observation threshold
        if len(filtered_df) < min_observations:
            print(
                f"SKIPPED: Below minimum threshold of {min_observations} observations\n"
            )
            continue

        # Clean metric name for display
        clean_name = metric.replace("_r", "").replace("_", " ").title()
        clean_name = f"{clean_name} ({len(filtered_df)})"

        valid_metrics.append(metric)

        # Bin the data
        binned = pd.cut(filtered_df[metric], bins=bins, labels=labels, right=False)
        counts = binned.value_counts(normalize=True).sort_index() * 100

        # Calculate counts for each label
        for label in labels:
            if reference_dist is not None:
                # Show difference from reference
                current_val = counts[label] if label in counts.index else 0
                ref_val = reference_dist[label] if label in reference_dist.index else 0
                bin_counts.append(current_val - ref_val)
            else:
                # Show absolute percentage
                bin_counts.append(counts[label] if label in counts.index else 0)

            metric_names.append(clean_name)

        print(f"Distribution:\n{counts}")
        if reference_dist is not None:
            print(f"Differences from reference:")
            for label in labels:
                current_val = counts[label] if label in counts.index else 0
                ref_val = reference_dist[label] if label in reference_dist.index else 0
                print(f"  {label}: {current_val - ref_val:+.2f}%")
        print()

    if not valid_metrics:
        print(f"No metrics met the minimum observation threshold of {min_observations}")
        return None

    # Create dataframe for plotting
    plot_df = pd.DataFrame(
        {
            "Metric": metric_names,
            "Adoption Category": labels * len(valid_metrics),
            "Percentage": bin_counts,
        }
    )

    # Create bar plot
    sns.set_style(style)
    fig, ax = plt.subplots(figsize=(14, 8))
    sns.barplot(
        data=plot_df,
        x="Metric",
        y="Percentage",
        hue="Adoption Category",
        palette="viridis",
        ax=ax,
    )

    # Adjust y-axis based on whether we're showing differences or absolute values
    if reference_dist is not None:
        # For differences, center around 0
        max_abs = max(
            abs(plot_df["Percentage"].min()), abs(plot_df["Percentage"].max())
        )
        ax.set_ylim(-max_abs * 1.1, max_abs * 1.1)
        ax.axhline(y=0, color="black", linestyle="-", linewidth=0.8, alpha=0.5)
        ax.set_ylabel("Difference from Reference (%)", fontsize=14)
        title = f"Distribution Differences from Reference Metric: {reference_metric.replace('_', ' ').title()}"
    else:
        ax.set_ylim(0, 100)
        ax.set_ylabel("Percentage of Projects (%)", fontsize=14)
        title = "Distribution of Ratio Metrics by Adoption Category"

    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))
    ax.set_title(title, fontsize=18, fontweight="bold")
    ax.set_xlabel("Metric Category", fontsize=14)
    plt.xticks(rotation=45, ha="right", fontsize=12)
    plt.yticks(fontsize=12)
    ax.legend(title="Adoption Category", fontsize=11, title_fontsize=12)
    plt.tight_layout()

    return fig


def plot_binned_histogram_by_category(df: pd.DataFrame, metrics: list[str]):
    """
    Creates a binned histogram showing the distribution of ratio values
    across adoption categories, with adoption categories on x-axis and
    metrics as different colored bars.
    """
    # Define bins and labels
    bins = [-20, -10, -5, -1, 1, 5, 10, 20, 100]
    labels = [
        "-20+",
        "-10 to -20",
        "-5 to -10",
        "-5 to -1",
        "-1 to 1",
        "1 to 5",
        "5 to 10",
        "10 to 20",
        "20+",
    ]

    # Prepare data for plotting
    bin_counts = []
    metric_names = []
    category_names = []

    for metric in metrics:
        # Clean metric name for display
        clean_name = metric.replace("_r", "").replace("_", " ").title()

        # Bin the data
        binned = pd.cut(df[metric], bins=bins, labels=labels, right=False)
        counts = binned.value_counts(normalize=True).sort_index() * 100

        for label in labels:
            if label in counts.index:
                bin_counts.append(counts[label])
            else:
                bin_counts.append(0)
            metric_names.append(clean_name)
            category_names.append(label)

    # Create dataframe for plotting
    plot_df = pd.DataFrame(
        {
            "Adoption Category": category_names,
            "Metric": metric_names,
            "Percentage": bin_counts,
        }
    )

    # Create bar plot with adoption categories on x-axis
    sns.set_style(style)
    fig, ax = plt.subplots(figsize=(14, 8))

    sns.barplot(
        data=plot_df,
        x="Adoption Category",
        y="Percentage",
        hue="Metric",
        palette="viridis",
        ax=ax,
    )

    ax.set_ylim(0, 100)
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))
    ax.set_title(
        "Distribution of Ratio Metrics by Adoption Category",
        fontsize=18,
        fontweight="bold",
    )
    ax.set_xlabel("Adoption Category", fontsize=14)
    ax.set_ylabel("Percentage of Projects (%)", fontsize=14)
    plt.xticks(fontsize=12)
    plt.yticks(fontsize=12)
    ax.legend(
        title="Metric",
        fontsize=10,
        title_fontsize=11,
        bbox_to_anchor=(1.05, 1),
        loc="upper left",
    )
    plt.tight_layout()
    return fig


def add_delta_metric(df, m):
    delta_m = f"delta_{m}"
    df[delta_m] = ((df[m] - df["code_r"]) / df["code_r"]) * 100
    return delta_m


import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns


def beeswarm_metrics(df, metrics, figsize=(6, 5), max_points=None, random_state=42):
    """
    Create a single Seaborn beeswarm plot for a list of percentage metrics.
    Each metric is shown as a separate category on the x-axis.
    Adds median lines (computed before sampling) and optional sampling for large datasets.
    """

    long_df = []
    medians = {}

    for language in metrics:
        metric = f"{language}_r"
        commits = f"{language}_c"

        # Filter dataset for non-zero values and min commits
        filtered = df.loc[(df[commits] > 10) & (df[metric] > 0), [metric]].copy()
        filtered.rename(columns={metric: "value"}, inplace=True)
        filtered["metric"] = language

        # Compute median on the full filtered dataset
        medians[language] = filtered["value"].median()

        # Apply sampling for plotting
        if max_points is not None and len(filtered) > max_points:
            filtered = filtered.sample(n=max_points, random_state=random_state)

        long_df.append(filtered)

    # Combine all metrics into one DataFrame
    plot_df = pd.concat(long_df, ignore_index=True)

    # --- Beeswarm plot ---
    plt.figure(figsize=figsize)
    ax = sns.swarmplot(data=plot_df, x="metric", y="value", color="steelblue", size=4)

    # Add thicker median bars
    for i, metric in enumerate(metrics):
        median_val = medians[metric]
        # Draw a horizontal bar at median
        ax.hlines(y=median_val, xmin=i - 0.25, xmax=i + 0.25, color="red", linewidth=3)
        ax.text(
            i,
            median_val + 1,
            f"{median_val:.1f}%",
            color="red",
            fontsize=9,
            ha="center",
        )

    # Styling
    ax.set_ylabel("Percentage")
    ax.set_xlabel("")
    ax.set_title("Beeswarm Plot of Metrics", fontsize=13, weight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.set_ylim(0, 100)

    plt.tight_layout()
    return ax.figure


from math import ceil

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns


def horizontal_beeswarm_metrics(
    df, metrics, min_obs=10, max_points=None, figsize=(12, 8), random_state=42
):
    """
    Horizontal beeswarm plots for a list of percentage metrics.
    - Metrics with fewer than min_obs after filtering are skipped.
    - Plots are split into two subplots (left and right) for long lists.
    - Shows median (thick solid line) and upper/lower quartiles (dashed lines).
    - Sampling applied to large metrics if max_points specified.
    """

    # Filter metrics and prepare data
    filtered_metrics = []
    plot_data = []
    stats = {}

    for language in metrics:
        metric = f"{language}_r"
        commits = f"{language}_c"

        # Filter rows
        data = df.loc[(df[commits] > 10) & (df[metric] > 0), [metric]].copy()
        data.rename(columns={metric: "value"}, inplace=True)
        data["metric"] = language

        if len(data) < min_obs:
            continue  # skip metrics with too few observations

        # Compute statistics before sampling
        median_val = data["value"].median()
        q1 = data["value"].quantile(0.25)
        q3 = data["value"].quantile(0.75)
        stats[language] = {"median": median_val, "q1": q1, "q3": q3}

        # Sample for plotting
        if max_points is not None and len(data) > max_points:
            data = data.sample(n=max_points, random_state=random_state)

        plot_data.append(data)
        filtered_metrics.append(language)

    if len(plot_data) == 0:
        # raise ValueError("No metrics with enough observations to plot.")
        return None

    plot_df = pd.concat(plot_data, ignore_index=True)

    # Split metrics into two halves
    half = ceil(len(filtered_metrics) / 2)
    left_metrics = filtered_metrics[:half]
    right_metrics = filtered_metrics[half:]

    fig, axes = plt.subplots(1, 2, figsize=figsize, sharey=False)

    if len(axes) == 1:
        axes = [axes]

    for ax, metrics_subset in zip(axes, [left_metrics, right_metrics]):
        subset_df = plot_df[plot_df["metric"].isin(metrics_subset)]
        sns.swarmplot(
            data=subset_df,
            y="metric",
            x="value",
            ax=ax,
            color="steelblue",
            size=4,
            orient="h",
        )

        for collection in ax.collections:
            collection.set_alpha(0.7)

        # Draw median and quartiles
        y_positions = {metric: i for i, metric in enumerate(metrics_subset)}
        for metric in metrics_subset:
            y = y_positions[metric]
            median_val = stats[metric]["median"]
            q1 = stats[metric]["q1"]
            q3 = stats[metric]["q3"]

            # Median thick line
            ax.plot(
                [median_val, median_val], [y - 0.3, y + 0.3], color="red", linewidth=2
            )
            # Quartiles dashed lines
            ax.plot(
                [q1, q1], [y - 0.3, y + 0.3], color="red", linestyle="--", linewidth=2
            )
            ax.plot(
                [q3, q3], [y - 0.3, y + 0.3], color="red", linestyle="--", linewidth=2
            )

        ax.set_xlabel("Percentage")
        ax.set_ylabel("")
        ax.grid(axis="x", linestyle="--", alpha=0.4)
        ax.set_xlim(0, 100)

    plt.tight_layout()
    return fig


def horizontal_beeswarm_metrics_ref(
    df,
    metrics,
    min_obs=10,
    max_points=None,
    figsize=(12, 8),
    random_state=42,
    reference_metric=None,
    min_commits=10,
):
    """
    Horizontal beeswarm plots for a list of percentage metrics.
    - Metrics with fewer than min_obs after filtering are skipped.
    - Plots are split into two subplots (left and right) for long lists.
    - Shows median (thick solid line) and upper/lower quartiles (dashed lines).
    - Sampling applied to large metrics if max_points specified.
    - Optional reference metric displayed as gray lines spanning the full plot.
    - Metrics are sorted by median (highest to lowest).
    - Labels show metric name and observation count on separate lines.

    Parameters
    ----------
    reference_metric : str, optional
        Name of a metric to use as reference (e.g., 'Python').
        Will draw gray lines for its median and quartiles across the entire plot.
    """
    # Process reference metric if provided
    ref_stats = None
    if reference_metric is not None:
        ref_metric = f"{reference_metric}_r"
        if reference_metric == "Overall":
            ref_commits = "since_adoption_commits"
        else:
            ref_commits = f"{reference_metric}_c"
        ref_data = df.loc[
            (df[ref_commits] > min_commits) & (df[ref_metric] > 0), ref_metric
        ]
        # ref_data = df.loc[(df[ref_metric] > 0), ref_metric]

        if len(ref_data) >= min_obs:
            ref_stats = {
                "median": ref_data.median(),
                "q1": ref_data.quantile(0.25),
                "q3": ref_data.quantile(0.75),
            }

    # Filter metrics and prepare data
    filtered_metrics = []
    plot_data = []
    stats = {}
    n_obs = {}  # Store observation counts
    for language in metrics:
        metric = f"{language}_r"
        commits = f"{language}_c"
        # Filter rows
        data = df.loc[(df[commits] > min_commits) & (df[metric] > 0), [metric]].copy()
        data.rename(columns={metric: "value"}, inplace=True)
        data["metric"] = language
        if len(data) < min_obs:
            continue  # skip metrics with too few observations
        # Store observation count before sampling
        n_obs[language] = len(data)
        # Compute statistics before sampling
        median_val = data["value"].median()
        q1 = data["value"].quantile(0.25)
        q3 = data["value"].quantile(0.75)
        stats[language] = {"median": median_val, "q1": q1, "q3": q3}
        # Sample for plotting
        if max_points is not None and len(data) > max_points:
            data = data.sample(n=max_points, random_state=random_state)
        plot_data.append(data)
        filtered_metrics.append(language)
    if len(plot_data) == 0:
        # raise ValueError("No metrics with enough observations to plot.")
        return None

    # Sort metrics by median (highest to lowest)
    filtered_metrics.sort(key=lambda x: stats[x]["median"], reverse=True)

    plot_df = pd.concat(plot_data, ignore_index=True)
    # Split metrics into two halves
    half = ceil(len(filtered_metrics) / 2)
    left_metrics = filtered_metrics[:half]
    right_metrics = filtered_metrics[half:]
    fig, axes = plt.subplots(1, 2, figsize=figsize, sharey=False)
    if len(axes) == 1:
        axes = [axes]
    for ax, metrics_subset in zip(axes, [left_metrics, right_metrics]):
        subset_df = plot_df[plot_df["metric"].isin(metrics_subset)]

        # Set the order for swarmplot to match the sorted order
        sns.swarmplot(
            data=subset_df,
            y="metric",
            x="value",
            ax=ax,
            color="steelblue",
            size=4,
            orient="h",
            order=metrics_subset,
        )
        for collection in ax.collections:
            collection.set_alpha(0.7)

        # Set labels with observation counts on second line
        labels = [f"{metric}\n({n_obs[metric]})" for metric in metrics_subset]
        ax.set_yticklabels(labels)

        # Draw median and quartiles for each metric
        y_positions = {metric: i for i, metric in enumerate(metrics_subset)}
        for metric in metrics_subset:
            y = y_positions[metric]
            median_val = stats[metric]["median"]
            q1 = stats[metric]["q1"]
            q3 = stats[metric]["q3"]
            if ref_stats is not None:
                ref_median_val = ref_stats["median"]
                ref_q1 = ref_stats["q1"]
                ref_q3 = ref_stats["q3"]
                ax.plot(
                    [ref_median_val, ref_median_val],
                    [y - 0.3, y + 0.3],
                    color="black",
                    linewidth=2,
                )
                # Quartiles dashed lines
                ax.plot(
                    [ref_q1, ref_q1],
                    [y - 0.3, y + 0.3],
                    color="black",
                    alpha=0.8,
                    linestyle="--",
                    linewidth=1.5,
                )
                ax.plot(
                    [ref_q3, ref_q3],
                    [y - 0.3, y + 0.3],
                    color="black",
                    alpha=0.8,
                    linestyle="--",
                    linewidth=1.5,
                )
            # Median thick line
            ax.plot(
                [median_val, median_val], [y - 0.3, y + 0.3], color="red", linewidth=2
            )
            # Quartiles dashed lines
            ax.plot(
                [q1, q1], [y - 0.3, y + 0.3], color="red", linestyle="--", linewidth=2
            )
            ax.plot(
                [q3, q3],
                [y - 0.3, y + 0.3],
                color="red",
                alpha=0.8,
                linestyle="--",
                linewidth=1.5,
            )
        ax.set_xlabel("Percentage")
        ax.set_ylabel("")
        ax.grid(axis="x", linestyle="--", alpha=0.4)
        ax.set_xlim(0, 100)
    plt.tight_layout()
    return fig


def horizontal_box_jitter_metrics_ref(
    df,
    metrics,
    min_obs=10,
    max_points=None,
    figsize=(12, 8),
    random_state=42,
    reference_metric=None,
    min_commits=10,
):
    from math import ceil

    import matplotlib.pyplot as plt
    import pandas as pd
    import seaborn as sns

    ref_stats = None
    if reference_metric is not None:
        ref_metric = f"{reference_metric}_r"
        ref_commits = (
            "since_adoption_commits"
            if reference_metric == "Overall"
            else f"{reference_metric}_c"
        )

        ref_data = df.loc[
            (df[ref_commits] > min_commits) & (df[ref_metric] > 0), ref_metric
        ]

        if len(ref_data) >= min_obs:
            ref_stats = {
                "median": ref_data.median(),
                "q1": ref_data.quantile(0.25),
                "q3": ref_data.quantile(0.75),
            }
            print("====================REF STATS===================")
            print(ref_stats)

    filtered_metrics = []
    plot_data = []
    stats = {}
    n_obs = {}

    for language in metrics:
        metric = f"{language}_r"
        commits = f"{language}_c"

        data = df.loc[(df[commits] > min_commits) & (df[metric] > 0), [metric]].copy()
        data.rename(columns={metric: "value"}, inplace=True)
        data["metric"] = language

        if len(data) < min_obs:
            continue

        n_obs[language] = len(data)

        stats[language] = {
            "median": data["value"].median(),
            "q1": data["value"].quantile(0.25),
            "q3": data["value"].quantile(0.75),
        }

        if max_points is not None and len(data) > max_points:
            data = data.sample(n=max_points, random_state=random_state)

        plot_data.append(data)
        filtered_metrics.append(language)

    if len(plot_data) == 0:
        return None

    filtered_metrics.sort(key=lambda x: stats[x]["median"], reverse=True)

    plot_df = pd.concat(plot_data, ignore_index=True)

    half = ceil(len(filtered_metrics) / 2)
    left_metrics = filtered_metrics[:half]
    right_metrics = filtered_metrics[half:]

    fig, axes = plt.subplots(1, 2, figsize=figsize, sharey=False)

    for ax, metrics_subset in zip(axes, [left_metrics, right_metrics]):
        subset_df = plot_df[plot_df["metric"].isin(metrics_subset)]

        if ref_stats is not None:
            ax.axvline(ref_stats["median"], color="red", linewidth=1)
            ax.axvline(ref_stats["q1"], linestyle=":", color="red", alpha=0.6)
            ax.axvline(ref_stats["q3"], linestyle=":", color="red", alpha=0.6)

        sns.boxplot(
            data=subset_df,
            y="metric",
            x="value",
            order=metrics_subset,
            orient="h",
            ax=ax,
            width=0.5,
            fliersize=0,
            color="white",
            boxprops=dict(edgecolor="black"),
            medianprops=dict(color="black", linewidth=2),
        )

        sns.stripplot(
            data=subset_df,
            y="metric",
            x="value",
            order=metrics_subset,
            orient="h",
            ax=ax,
            color="steelblue",
            size=2,
            alpha=0.45,
            jitter=0.25,
        )

        labels = [f"{m} ({n_obs[m]})" for m in metrics_subset]
        ax.set_yticklabels(labels)

        ax.set_xlabel("Percentage")
        ax.set_ylabel("")
        ax.grid(axis="x", linestyle="--", alpha=0.4)
        ax.set_xlim(0, 100)

    plt.tight_layout()
    return fig


def horizontal_ridgeline_metrics_ref(
    df,
    metrics,
    min_obs=10,
    max_points=None,
    figsize=(12, 8),
    random_state=42,
    reference_metric=None,
    min_commits=10,
):
    from math import ceil

    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    import seaborn as sns
    from scipy.stats import gaussian_kde

    ref_stats = None
    if reference_metric is not None:
        ref_metric = f"{reference_metric}_r"
        ref_commits = (
            "since_adoption_commits"
            if reference_metric == "Overall"
            else f"{reference_metric}_c"
        )

        ref_data = df.loc[
            (df[ref_commits] > min_commits) & (df[ref_metric] > 0), ref_metric
        ]

        if len(ref_data) >= min_obs:
            ref_stats = {
                "median": ref_data.median(),
                "q1": ref_data.quantile(0.25),
                "q3": ref_data.quantile(0.75),
            }

    filtered_metrics = []
    plot_data = []
    stats = {}
    n_obs = {}

    for language in metrics:
        metric = f"{language}_r"
        commits = f"{language}_c"

        data = df.loc[(df[commits] > min_commits) & (df[metric] > 0), [metric]].copy()
        data.rename(columns={metric: "value"}, inplace=True)
        data["metric"] = language

        if len(data) < min_obs:
            continue

        n_obs[language] = len(data)

        stats[language] = {
            "median": data["value"].median(),
            "q1": data["value"].quantile(0.25),
            "q3": data["value"].quantile(0.75),
        }

        if max_points is not None and len(data) > max_points:
            data = data.sample(n=max_points, random_state=random_state)

        plot_data.append(data)
        filtered_metrics.append(language)

    if len(plot_data) == 0:
        return None

    filtered_metrics.sort(key=lambda x: stats[x]["median"], reverse=True)

    plot_df = pd.concat(plot_data, ignore_index=True)

    half = ceil(len(filtered_metrics) / 2)
    left_metrics = filtered_metrics[:half]
    right_metrics = filtered_metrics[half:]

    fig, axes = plt.subplots(1, 2, figsize=figsize, sharey=False)

    x_grid = np.linspace(0, 100, 400)

    for ax, metrics_subset in zip(axes, [left_metrics, right_metrics]):
        subset_df = plot_df[plot_df["metric"].isin(metrics_subset)]

        for i, metric in enumerate(metrics_subset):
            values = subset_df.loc[subset_df["metric"] == metric, "value"].values

            if len(values) < 2:
                continue

            kde = gaussian_kde(values)
            density = kde(x_grid)

            density = density / density.max() * 0.8  # normalize ridge height

            ax.fill_between(x_grid, i, i + density, alpha=0.7)

            ax.plot(x_grid, i + density, linewidth=1)

            median_val = stats[metric]["median"]
            ax.plot(
                median_val,
                i + 0.4,
                "|",
                color="black",
                markersize=12,
                markeredgewidth=2,
            )

        labels = [f"{m} ({n_obs[m]})" for m in metrics_subset]

        ax.set_yticks(range(len(metrics_subset)))
        ax.set_yticklabels(labels)

        if ref_stats is not None:
            ax.axvline(ref_stats["median"], color="black", linewidth=2)
            ax.axvline(ref_stats["q1"], linestyle="--", color="black", alpha=0.6)
            ax.axvline(ref_stats["q3"], linestyle="--", color="black", alpha=0.6)

        ax.set_xlim(0, 100)
        ax.set_xlabel("Percentage")
        ax.set_ylabel("")
        ax.grid(axis="x", linestyle="--", alpha=0.4)

    plt.tight_layout()
    return fig


def expand_topics_to_columns(
    df,
    topics_column="topics",
    value_column="adoption_ratio",
    commits_column="since_adoption_commits",
    min_frequency=10,
    exclude_topics=None,
):
    """
    Expand semicolon-separated topics into individual columns.

    Parameters
    ----------
    df : pd.DataFrame
        The dataframe containing the topics column
    topics_column : str
        Name of the column containing semicolon-separated topics
    value_column : str
        Name of the column whose value should be copied to <topic>_r columns
    commits_column : str
        Name of the column whose value should be copied to <topic>_c columns
    min_frequency : int
        Minimum number of occurrences for a topic to get its own column
    exclude_topics : list, optional
        List of topic names to exclude from column creation

    Returns
    -------
    list
        List of topic names (without _r or _c suffix) that were added
    """
    if exclude_topics is None:
        exclude_topics = []

    # Count topic frequencies
    topic_counts = {}
    for topics_str in df[topics_column].dropna():
        topics = [t.strip() for t in str(topics_str).split(";")]
        for topic in topics:
            if topic:  # Skip empty strings
                topic_counts[topic] = topic_counts.get(topic, 0) + 1

    # Filter topics by frequency and exclusion list
    valid_topics = [
        topic
        for topic, count in topic_counts.items()
        if count >= min_frequency and topic not in exclude_topics
    ]

    # Create columns for valid topics
    added_topics = []
    for topic in valid_topics:
        # Create _r column with adoption_ratio values
        r_col = f"{topic}_r"
        df[r_col] = df.apply(
            lambda row: (
                row[value_column]
                if pd.notna(row[topics_column])
                and topic in str(row[topics_column]).split(";")
                else None
            ),
            axis=1,
        )

        # Create _c column with since_adoption_commits values
        c_col = f"{topic}_c"
        df[c_col] = df.apply(
            lambda row: (
                row[commits_column]
                if pd.notna(row[topics_column])
                and topic in str(row[topics_column]).split(";")
                else None
            ),
            axis=1,
        )

        added_topics.append(topic)

    return added_topics


def trials(figs, df, selection):
    """df1 = df.copy()
    figs.append(
        horizontal_beeswarm_metrics_ref(
            df1,
            selection,
            figsize=(12, 12),
            max_points=250,
            min_obs=25,
            reference_metric="code",
            min_commits=10,
        )
    )
    df2 = df.copy()
    figs.append(
        horizontal_ridgeline_metrics_ref(
            df2,
            selection,
            figsize=(12, 12),
            max_points=250,
            min_obs=25,
            reference_metric="code",
            min_commits=10,
        )
    )"""
    df3 = df.copy()
    figs.append(
        horizontal_box_jitter_metrics_ref(
            df3,
            selection,
            figsize=(12, 6),
            max_points=500,
            min_obs=15,
            reference_metric="code",
            min_commits=10,
        )
    )


if __name__ == "__main__":
    """Main function to find data, generate plots, and create a report."""
    parser = default_args("Analyse commit ratios")
    parser.add_argument("--input-file", default="consolidated_metrics_pl.csv", help="Input CSV file name in rq3/ directory")
    args = parser.parse_args()

    set_input_path(args.input)
    df = read_dataframe(f"rq3/{args.input_file}")
    df = df[df["commit_use"]]
    df = df[df["adoption_ratio"] > 0]
    df["Overall_r"] = df["adoption_ratio"]
    print(df.head())

    languages = [
        "JavaScript",
        "TypeScript",
        "Shell",
        "Python",
        "HTML",
        "TSX",
        "Go",
        "PLSQL",
        "Rust",
        "C",
        "SCSS",
        "Batchfile",
        "C++",
        "Java",
        "C#",
        "Ruby",
        "PowerShell",
        "Kotlin",
        "Vue",
        "Jupyter Notebook",
        "Swift",
        "Hack",
        "GraphQL",
        "Lua",
        "Assembly",
        "Starlark",
        "Svelte",
        "Dart",
        "Objective-C++",
        "Groovy",
        "Solidity",
        "fish",
        "R",
        "GLSL",
        "Perl",
        "EJS",
        "Scala",
        "Elixir",
        "Cuda",
        "Scheme",
        "Julia",
        "Vim Script",
        "Common Lisp",
        "XSLT",
        "Clojure",
        "F#",
        "Zig",
        "Haskell",
        "Fortran Free Form",
    ]
    ratios = [f"{lg}_r" for lg in languages]

    deltas = []
    for m in ratios:
        deltas.append(add_delta_metric(df, m))

    # Generate PDF report
    output_path = "rq3/ratio_category_report.pdf"
    figs = []

    n = 50
    for i in range(0, len(languages), n):
        just_ratios = ratios[i : i + n]
        chunk_ratios = ["Overall_r", "code_r"] + ratios[i : i + n]
        chunk_ratios = ["Overall_r"] + ratios[i : i + n]
        chunk_ratios_c = ["code_r"] + ratios[i : i + n]
        chunk_languages = ["Overall_r"] + languages[i : i + n]
        chunk_languages_c = ["code_r"] + languages[i : i + n]

        chunk_deltas = deltas[i : i + n]

        for min in [10]:  # [0, 10, 20, 50]:
            df = df[df["since_adoption_commits"] > min]
            print("****************** shape is: ", df.shape)
            # figs.append(plot_ratio_categories(df, ratios))
            # figs.append(plot_ratio_categories(df, deltas, ylims_pos=False))
            bins = [0, 1, 5, 20, 100]
            labels = [
                "Experimental\n(0-1%)",
                "Limited\n(1-5%)",
                "Consistent\n(5-20%)",
                "Pervasive\n(20%+)",
            ]

            # figs.append(plot_binned_histogram_ref(df, chunk_languages, bins, labels, reference_metric='Overall_r', min_observations=25))
            # figs.append(plot_binned_histogram_ref(df, chunk_languages_c, bins, labels, reference_metric='code_r', min_observations=25))

            trials(figs, df, languages[i : i + n])
            # figs.append(horizontal_beeswarm_metrics_ref(
            #    df,
            #    languages[i:i+n],
            #    figsize=(12, 12),
            #    max_points=250,
            #    min_obs=25,
            #    reference_metric = 'code',
            #    min_commits = 10))
            # figs.append(plot_binned_histogram(df, chunk_ratios, bins, labels, filter=False))

            # figs.append(plot_binned_histogram_by_category(df, chunk_ratios))
            bins = [-100, -20, -5, -1, 1, 5, 20, 100]
            bins = [-100, -33, -10, 10, 33, 100]
            labels = [
                "-20+",
                "-20 to -5",
                "-5 to -1",
                "+/- 1",
                "1 to 5",
                "5 to 20",
                "20+",
            ]
            labels = ["-33+", "-33 to -10", "-10 to 10", "10 to 33", "33+"]
            # figs.append(plot_binned_histogram(df, chunk_deltas, bins, labels, filter=False))

            bins = [-100, -99, -50, -20, -5, 5, 20, 50, 100]
            bins = [-100, -33, -10, -5, 5, 10, 33, 100]
            labels = [
                "0",
                "-50+",
                "-50 to -20",
                "-20 to -5",
                "+/- 5",
                "5 to 20",
                "20 to 50",
                "50+",
            ]
            labels = [
                "-33+",
                "-33 to -10",
                "-10 to -5",
                "-5 to 5",
                "5 to 10",
                "10 to 33",
                "33+",
            ]
            custom_palette = {
                "-33+": "red",
                "-33 to -10": "orange",
                "-10 to -5": "yellow",
                "-5 to 5": "gray",
                "5 to 10": "lightblue",
                "10 to 33": "blue",
                "33+": "darkblue",
            }
            # figs.append(plot_binned_histogram(df, chunk_languages[1:], bins, labels, filter=False, ratios=chunk_ratios, palette=custom_palette))

        # figs.append(plot_contributors_ratio_by_count(df))

    topics = expand_topics_to_columns(
        df,
        min_frequency=40,
        exclude_topics=[l.lower() for l in languages]
        + ["hacktoberfest", "csharp", "sql", "golang", "php", "cpp"],
    )
    df.loc[df["topics"].notna(), "topic_r"] = df["adoption_ratio"]
    df.loc[df["topics"].notna(), "topic_c"] = df["since_adoption_commits"]
    """figs.append(
        horizontal_beeswarm_metrics_ref(
            df,
            topics,
            figsize=(12, 12),
            max_points=250,
            min_obs=30,
            reference_metric="topic",
            min_commits=10,
        )
    )"""
    figs.append(
        horizontal_box_jitter_metrics_ref(
            df,
            topics,
            figsize=(12, 10),
            max_points=500,
            min_obs=15,
            reference_metric="topic",
            min_commits=10,
        )
    )

    figs = [f for f in figs if f is not None]
    for f in figs:
        print(f)
    # Generate PDF report
    generate_visualization_report(figs, output_path, separate_files=True)
