import pandas as pd
from pathlib import Path
from reports.common import find_files


def count_auth_types(file_path: Path) -> dict:
    """
    Count occurrences of each auth_type in a commit_stats_main.csv file.
    
    Returns:
        Dictionary with counts for 'Human', 'AI', and 'AI-FOLLOWUP'
    """
    try:
        df = pd.read_csv(file_path)
        
        if 'auth_type' not in df.columns:
            print(f"Warning: 'auth_type' column not found in {file_path}")
            return {'Human': 0, 'AI': 0, 'AI-FOLLOWUP': 0}
        
        # Count each auth_type
        auth_counts = df['auth_type'].value_counts()
        
        return {
            'Human': auth_counts.get('Human', 0),
            'AI': auth_counts.get('AI', 0),
            'AI-FOLLOWUP': auth_counts.get('AI-FOLLOWUP', 0)
        }
        
    except pd.errors.EmptyDataError:
        print(f"Warning: Empty file {file_path}")
        return {'Human': 0, 'AI': 0, 'AI-FOLLOWUP': 0}
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
        return {'Human': 0, 'AI': 0, 'AI-FOLLOWUP': 0}


def aggregate_commit_stats(base_directory: str, output_csv: str) -> pd.DataFrame:
    """
    Walk directory tree, read commit_stats_main.csv files, and aggregate auth_type counts.
    
    Args:
        base_directory: Base directory to search (e.g., 'temp/october-26')
        output_csv: Path to output CSV file
    
    Returns:
        DataFrame with aggregated results
    """
    # Find all commit_stats_main.csv files
    commit_stats_files = find_files(Path(base_directory), "commit_stats_main.csv")
    
    print(f"Found {len(commit_stats_files)} commit_stats_main.csv files")
    
    results = []
    
    for file_path in commit_stats_files:
        # Get the directory name (parent of the file)
        dir_name = file_path.parent.name
        
        # Count auth types
        counts = count_auth_types(file_path)
        
        # Add to results
        results.append({
            'dir_name': dir_name,
            'human': counts['Human'],
            'AI': counts['AI'],
            'followup': counts['AI-FOLLOWUP']
        })
    
    # Convert to DataFrame
    results_df = pd.DataFrame(results)
    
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
