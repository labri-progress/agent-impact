import sys
from collections import Counter
import pandas as pd
from reports.common import find_files
from pathlib import Path
import pymannkendall as mk

def load_adoption_data(files: list[Path]) -> pd.DataFrame:
    """Loads and combines adoption data from multiple CSV files."""
    all_dfs = []
    for file in files:
        try:
            df = pd.read_csv(file)
            df['project_id'] = file.parent.name
            df = df[df['name'] == 'monthly']
            all_dfs.append(df)
        except pd.errors.EmptyDataError:
            print(f"Warning: Skipping empty file {file}")
            continue
    return all_dfs

def main():
    if len(sys.argv) != 2:
        print("Usage: python trends.py <directory>")
        sys.exit(1)
    folder = Path(sys.argv[1])

    print("Searching for adoption data files...")
    files = find_files(folder, "ratios.csv")
    print(f"Found {len(files)} files to process.")

    dfs = load_adoption_data(files)
    trends = []
    for df in dfs:

        commit_ratio = df['commit_ratio']
        if (commit_ratio == 0).all() or commit_ratio.isna().any(): continue

        result = mk.trend_free_pre_whitening_modification_test(commit_ratio, alpha=0.05)
        
        project_id = df['project_id'].values[0]
        print(project_id, commit_ratio.tolist(), result.trend)
        trends.append(result.trend)

    print(f"Computed trends for {len(trends)} projects.")
    print("Trend summary:", Counter(trends).most_common())

if __name__ == "__main__":
    main()
