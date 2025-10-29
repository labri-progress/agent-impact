import pandas as pd
import sys
from reports.common import load_data
from reports.spiky import detect_spiky_activity

def main():
    if len(sys.argv) != 2:
        print("Usage: python spiky_analysis.py <directory>")
        sys.exit(1)
    folder = sys.argv[1]

    # Load all ratios.csv files
    df = load_data(folder, filename="ratios.csv")

    if df.empty:
        print("No data found.")
        return

    print(f"Initial data shape: {df.shape}")
    print(f"Unique values in 'name' column: {df['name'].unique() if 'name' in df.columns else 'No name column'}")

    # Filter to only monthly data
    if 'name' in df.columns:
        df = df[df['name'] == 'monthly']
        print(f"After filtering for 'monthly': {df.shape}")

    if df.empty:
        print("No data after filtering for 'monthly'.")
        return

    # Check for data by type
    if 'type' in df.columns:
        print(f"Unique values in 'type' column: {df['type'].unique()}")

    # Group by project and class
    group_cols = ['project', 'class']

    # Check for null values in grouping columns
    print(f"Null values in 'project': {df['project'].isna().sum()}")
    print(f"Null values in 'class': {df['class'].isna().sum()}")

    # Remove rows with null grouping values
    df = df.dropna(subset=group_cols)
    print(f"After dropping nulls in grouping columns: {df.shape}")

    if df.empty:
        print("No data after removing nulls in project/class columns.")
        return

    grouped = df.groupby(group_cols)
    print(f"Found {len(grouped)} groups to analyze")

    results = []
    for (project, class_name), group_df in grouped:
        # Detect spikiness
        result = detect_spiky_activity(group_df, threshold=0.5, min_spiky_metrics=2, min_months_threshold=2)

        # Create a standardized result dict
        full_result = {
            'project': project,
            'class': class_name,
            'is_spiky': result.get('is_spiky', False),
            'active_months': result.get('active_months', 0),
            'dominant_month_start': result.get('dominant_month_start'),
            'dominant_month_end': result.get('dominant_month_end'),
            'reason': result.get('spiky_metrics'),
            'threshold': result.get('threshold', 0.5),
            'min_spiky_metrics': result.get('min_spiky_metrics', 2),
            'min_months_threshold': result.get('min_months_threshold', 2),
            'num_spiky_metrics': len(result.get('spiky_metrics', {}))
        }
        results.append(full_result)

    # Create output DataFrame
    output_df = pd.DataFrame(results)

    # Select relevant columns
    columns = ['project', 'class', 'is_spiky', 'active_months', 'dominant_month_start', 'dominant_month_end', 'reason', 'threshold', 'min_spiky_metrics', 'min_months_threshold', 'num_spiky_metrics']

    if not results:
        print("No groups were analyzed. Check your data structure.")
        return

    # Create output DataFrame
    output_df = pd.DataFrame(results)

    # Save to CSV
    output_df.to_csv('spiky_projects.csv', index=False)
    print(f"Results saved to spiky_projects.csv ({len(output_df)} projects analyzed)")

if __name__ == "__main__":
    main()
