# Plan: Daily Activity Visualization (Revised)

This document outlines the plan to add a visualization step to the daily activity analysis pipeline. The new step will generate a multi-page PDF violin plot for each project, summarizing author productivity with detailed, multi-faceted visualizations.

## 1. Goal

The primary goal is to create a new, optional step in the `productivity/run_daily_activity_pipeline.sh` that generates a PDF visualization from the `_daily_activity.csv` files. This step should be runnable as part of the main pipeline or independently.

## 2. New Script: `productivity/generate_daily_activity_visualizations.py`

A new Python script will be created to handle the visualization generation.

### Command-Line Arguments:

*   `output_dir` (Positional): The base output directory of the pipeline, used to locate the input CSV files.
*   `--authors-per-page` (Optional): The maximum number of authors to display on a single page of the PDF. Defaults to `10`.

### Core Logic:

1.  **Discover CSVs**: The script will recursively search the `<output_dir>/daily_activity/` directory for all `*_daily_activity.csv` files.
2.  **Process Each Project**: For each CSV file found, it will perform the following:
    *   **Load Data**: Read the CSV into a pandas DataFrame.
    *   **Filter Bots**: Remove all entries where `author_type` is 'bot'.
    *   **Prepare Data for Plotting**:
        *   Calculate `total_lines = lines_added + lines_removed`.
        *   "Melt" the DataFrame to transform it into a long format suitable for `seaborn`, with columns for `author_email`, `author_type`, `metric_type` (e.g., 'Added', 'Removed', 'Total'), and `value`.
    *   **Categorize and Sort Authors**: Create a master list of authors for plotting, sorted according to the following priority:
        1.  AI-Only authors (sorted alphabetically).
        2.  Mixed (AI + Human) authors (sorted alphabetically).
        3.  Human-Only authors (sorted alphabetically).
3.  **Generate PDF**:
    *   For each project, a new PDF file will be generated at `<output_dir>/daily_activity/<category>/<repo_name>_daily_activity.pdf`.
    *   The script will use `matplotlib`, `seaborn`, and `matplotlib.backends.backend_pdf.PdfPages` to create a multi-page PDF.

## 3. Visualization Details

### Plot Type: Grouped Violin Plots

*   For each author, a group of violin plots will be displayed. Each plot in the group represents the distribution of daily productivity for a specific metric.

### Y-Axis and Scale

*   The y-axis will represent the number of lines and will use a **logarithmic scale** to accommodate a wide range of values.
*   The axis will be clearly labeled to indicate the log scale. Values of zero will be filtered from the data before plotting to prevent errors.

### Color Palette and Hue Distinction

*   A specific color will be assigned to each metric:
    *   **Lines Added**: Green
    *   **Lines Removed**: Red
    *   **Total Lines (Sum)**: Blue
*   The hue of the color will distinguish the author type:
    *   **Human** contributions will be represented by a **darker hue** (e.g., `darkgreen`, `darkred`, `darkblue`).
    *   **AI** contributions will use a **lighter hue** (e.g., `lightgreen`, `lightcoral`, `lightblue`).

### Author Representation on the Plot

*   **AI-Only / Human-Only**: These authors will have a group of three side-by-side violin plots (Added, Removed, Total), rendered in either the light (AI) or dark (Human) color palette.
*   **Mixed (AI + Human)**: These authors will be represented by a single, wider group containing up to six violin plots. This allows for a direct side-by-side comparison of their AI-driven productivity (light hues) and Human-driven productivity (dark hues) for each of the three metrics.

### Pagination

*   The PDF will be paginated based on the `--authors-per-page` argument. The sorting ensures that authors with AI contributions are prioritized on the earlier pages of the report.

## 4. Pipeline Integration: `productivity/run_daily_activity_pipeline.sh`

The existing shell script will be modified to orchestrate the new step.

### New Command-Line Flags:

*   `--only-visualizations`: A new flag to skip all prior steps and run only the visualization generation.
*   `--no-visualizations`: A new flag to run the entire pipeline *except* for the new visualization step.

### Script Modifications:

1.  The script will parse the new flags.
2.  A new function, `run_visualization()`, will be added to encapsulate the call to the new Python script.
3.  **If `--only-visualizations` is passed**, only the `run_visualization()` function will be executed.
4.  **Otherwise**, after the analysis step (Step 3) completes, it will call `run_visualization()` unless the `--no-visualizations` flag is present.

## 5. Summary of Deliverables

1.  **New File**: `plans-gemini/New_Feature_Analysis/daily-activity-visualization.md` (this file).
2.  **New Script**: `productivity/generate_daily_activity_visualizations.py`.
3.  **Modified Script**: `productivity/run_daily_activity_pipeline.sh`.