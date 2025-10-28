import pandas as pd
from pathlib import Path
from reports.common import load_data


def aggregate_commit_stats(base_directory: str, output_csv: str) -> pd.DataFrame:
    """
    Walk directory tree, read commit_stats_main.csv files, and aggregate auth_type counts.

    Args:
        base_directory: Base directory to search (e.g., 'temp/october-26')
        output_csv: Path to output CSV file

    Returns:
        DataFrame with aggregated results
    """
    all_stats_df = load_data(base_directory, "commit_stats_main.csv")

    if all_stats_df.empty:
        print("No commit_stats_main.csv files found or they are all empty.")
        return pd.DataFrame(columns=['dir_name', 'human', 'AI', 'followup'])

    print(f"Found and loaded data from {len(all_stats_df['project'].unique())} directories.")

    # Count occurrences of each auth_type per project
    auth_counts = all_stats_df.groupby('project')['auth_type'].value_counts().unstack(fill_value=0)

    # Define expected columns and their new names
    rename_map = {
        'Human': 'human',
        'AI': 'AI',
        'AI-FOLLOWUP': 'followup'
    }

    # Ensure all expected columns exist in auth_counts before renaming
    for col in rename_map.keys():
        if col not in auth_counts.columns:
            auth_counts[col] = 0

    # Rename columns
    results_df = auth_counts.rename(columns=rename_map)

    # Add project column back from index
    results_df = results_df.reset_index().rename(columns={'project': 'dir_name'})

    # Select and order final columns
    final_columns = ['dir_name', 'human', 'AI', 'followup']
    results_df = results_df[final_columns]

    # Sort by directory name for consistency
    results_df = results_df.sort_values('dir_name').reset_index(drop=True)

    # Save to CSV
    results_df.to_csv(output_csv, index=False)
    print(f"\nResults saved to: {output_csv}")
    print(f"Total directories processed: {len(results_df)}")

    # Print summary statistics
    print(f"\nSummary statistics:")
    print(f"Total Human commits: {results_df['human'].sum()}")
    print(f"Total AI commits: {results_df['AI'].sum()}")
    print(f"Total AI-FOLLOWUP commits: {results_df['followup'].sum()}")
    print(f"Total commits: {results_df[['human', 'AI', 'followup']].sum().sum()}")

    return results_df


# Example usage
if __name__ == "__main__":
    base_directory = "../temp/october-26"
    output_csv = "../temp/reports/commit_stats_aggregated.csv"

    print(f"Aggregating commit stats from: {base_directory}")
    results_df = aggregate_commit_stats(base_directory, output_csv)

    # Display first few rows
    print("\nFirst 10 rows:")
    print(results_df.head(10).to_string(index=False))
