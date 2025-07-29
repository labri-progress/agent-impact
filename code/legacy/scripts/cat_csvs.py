import sys
import pandas as pd

import sys
import pandas as pd

def main():
    if len(sys.argv) < 3:
        print("Usage: python cat-csvs.py output.csv input1.csv input2.csv ...")
        sys.exit(1)

    output_file = sys.argv[1]
    input_files = sys.argv[2:]
    print("reading first")
    # Read the first file normally to get the header
    df_first = pd.read_csv(input_files[0])
    dataframes = [df_first]
    columns = df_first.columns
    print("loop")
    for file in input_files[1:]:
        print(file)
        # Skip first row (header), and manually set the columns
        df = pd.read_csv(file, skiprows=1, header=None)
        df.columns = columns
        dataframes.append(df)

    combined_df = pd.concat(dataframes, ignore_index=True)
    combined_df.to_csv(output_file, index=False)
    print(f"Combined CSV saved to {output_file}")

if __name__ == "__main__":
    main()
