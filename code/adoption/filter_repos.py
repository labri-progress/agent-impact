import pandas as pd
import json
import argparse
from datetime import datetime

def filter_repositories(input_file, output_file, sample_size=None):
    """
    Filter repositories based on:
    1. Activity in 2025 (pushedAt field)
    2. More than 5000 lines of code (codeLines field)
    3. Optionally sample N projects
    """
    
    # Read the CSV file
    print(f"Reading {input_file}...")
    df = pd.read_csv(input_file)
    
    print(f"Original dataset contains {len(df)} repositories")
    
    # Filter for repositories active in 2025
    print("Filtering for repositories active in 2025...")
    df['pushedAt'] = pd.to_datetime(df['pushedAt'])
    #df_2025 = df[df['pushedAt'].dt.year == 2025]
    # filtering for more recently active projects
    df_2025 = df[df['pushedAt'] >= '2025-04-01']

    
    print(f"Repositories active in 2025: {len(df_2025)}")
    
    # Filter for repositories with more than 5000 lines of code
    print("Filtering for repositories with more than 5000 lines of code...")
    
    # Function to extract total code lines from the metrics field
    def get_total_code_lines(metrics_str):
        try:
            # Parse the JSON string in the metrics field
            metrics = json.loads(metrics_str.replace("'", '"'))  # Handle single quotes
            total_lines = sum(metric.get('codeLines', 0) for metric in metrics)
            return total_lines
        except (json.JSONDecodeError, TypeError, AttributeError):
            # If parsing fails, try to use the codeLines field directly
            return 0
    
    # Apply the function to get total code lines
    # df_2025['totalCodeLines'] = df_2025['metrics'].apply(get_total_code_lines)
    
    # Alternative: if the above doesn't work well, we can use the codeLines field directly
    # This field appears to contain the total already
    df_2025['totalCodeLines'] = df_2025['codeLines']
    
    # Filter for more than 5000 lines of code
    df_filtered = df_2025[df_2025['totalCodeLines'] > 5000]
    
    print(f"Repositories with more than 5000 lines of code: {len(df_filtered)}")
    
    # Sample N projects if sample_size is specified
    if sample_size is not None:
        if sample_size > len(df_filtered):
            print(f"Warning: Requested sample size ({sample_size}) is larger than available repositories ({len(df_filtered)})")
            print("Using all available repositories")
        else:
            print(f"Sampling {sample_size} repositories randomly...")
            df_filtered = df_filtered.sample(n=sample_size, random_state=42)  # random_state for reproducibility
    
    # Save the filtered results
    df_filtered.to_csv(output_file, index=False)
    
    print(f"Filtered dataset saved to {output_file}")
    print(f"Final dataset contains {len(df_filtered)} repositories")
    
    # Display some statistics
    print("\n--- Summary Statistics ---")
    print(f"Date range of activity: {df_filtered['pushedAt'].min()} to {df_filtered['pushedAt'].max()}")
    print(f"Code lines range: {df_filtered['totalCodeLines'].min():,} to {df_filtered['totalCodeLines'].max():,}")
    print(f"Average code lines: {df_filtered['totalCodeLines'].mean():,.0f}")
    
    # Show top repositories by code lines
    print(f"\nTop 10 repositories by lines of code:")
    top_repos = df_filtered.nlargest(10, 'totalCodeLines')[['name', 'totalCodeLines', 'pushedAt', 'mainLanguage']]
    for idx, row in top_repos.iterrows():
        print(f"  {row['name']}: {row['totalCodeLines']:,} lines ({row['mainLanguage']}) - Last activity: {row['pushedAt'].strftime('%Y-%m-%d')}")

if __name__ == "__main__":
    # Set up command line argument parsing
    parser = argparse.ArgumentParser(description='Filter repositories by activity in 2025 and code lines > 5000')
    parser.add_argument('input_file', help='Input CSV file path')
    parser.add_argument('-o', '--output', default='filtered_repositories.csv', 
                        help='Output CSV file path (default: filtered_repositories.csv)')
    parser.add_argument('-n', '--sample', type=int, 
                        help='Number of repositories to randomly sample from filtered results (optional)')
    
    args = parser.parse_args()
    
    try:
        filter_repositories(args.input_file, args.output, args.sample)
    except FileNotFoundError:
        print(f"Error: Could not find file '{args.input_file}'")
        print("Please make sure the file exists and provide the correct file path.")
    except Exception as e:
        print(f"An error occurred: {e}")
        import traceback
        traceback.print_exc()
