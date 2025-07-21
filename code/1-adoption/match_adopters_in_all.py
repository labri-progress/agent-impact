import pandas as pd
import sys

def main():
    if len(sys.argv) < 3:
        print("Usage: python compare_repos.py file1.csv file2.csv output.csv [columns_to_drop...]")
        sys.exit(1)

    file1 = sys.argv[1]
    file2 = sys.argv[2]
    output_file = sys.argv[3]
    columns_to_drop = ["isFork","license","homepage","metrics","hasWiki","isArchived","isDisabled","isLocked","labels"]

    # Load file1
    df1 = pd.read_csv(file1)

    # Load file2 and extract "user/repo" from GitHub URLs
    df2 = pd.read_csv(file2, header=None)
    df2['repo'] = df2[0].str.extract(r'github\.com/([\w\.-]+/[\w\.-]+)', expand=False)

    # Create a set of repos from file2
    repos_in_file2 = set(df2['repo'].dropna())

    # Add a boolean column to df1
    df1['agent_adopting'] = df1['name'].isin(repos_in_file2)

    # Drop unwanted columns
    df1 = df1.drop(columns=columns_to_drop, errors='ignore')

    # Save to output
    df1.to_csv(output_file, index=False)

    print(f"Done! Output written to {output_file}")

if __name__ == "__main__":
    main()

