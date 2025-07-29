import pandas as pd
import sys
import matplotlib.pyplot as plt
import seaborn as sns
from matplotlib.backends.backend_pdf import PdfPages
import numpy as np
import argparse


def should_use_log_scale(series):
    """Decide if log scale is appropriate."""
    if (series <= 0).any():
        return False  # Can't log-scale non-positive values
    return series.max() / series.min() > 1000


def remove_outliers(series):
    """Remove extreme outliers (1st to 99th percentile)."""
    lower = series.quantile(0.01)
    upper = series.quantile(0.99)
    return series[(series >= lower) & (series <= upper)]


def main():
    parser = argparse.ArgumentParser(
        description="Compare distributions with violin plots.")
    parser.add_argument("input_file", help="CSV file with data")
    parser.add_argument("split_column", help="Boolean column to split data by")
    parser.add_argument("--no-subsample", action="store_true",
                        help="Disable subsampling of majority group")
    args = parser.parse_args()

    input_file = args.input_file
    split_col = args.split_column
    subsample = not args.no_subsample
    output_pdf = "violin_plots.pdf"

    # === Load Data ===
    df = pd.read_csv(input_file)

    if split_col not in df.columns:
        print(f"Error: Column '{split_col}' not found.")
        sys.exit(1)

    df[split_col] = df[split_col].astype(bool)

    # === Subsampling ===
    if subsample:
        true_df = df[df[split_col] == True]
        false_df = df[df[split_col] == False]

        n_true = len(true_df)
        n_false = len(false_df)

        if n_false > n_true:
            false_df = false_df.sample(n=n_true, random_state=42)
            df = pd.concat([true_df, false_df])
            print(f"Subsampled False group from {n_false} to {n_true} rows.")
        else:
            print("No subsampling applied (False group is not larger).")

    # === Select Numeric Columns ===
    numeric_cols = df.select_dtypes(include=["number"]).columns

    if not numeric_cols.any():
        print("No numeric columns found.")
        sys.exit(1)

    sns.set(style="whitegrid")

    with PdfPages(output_pdf) as pdf:
        for col in numeric_cols:
            data = df[[split_col, col]].copy()

            # Drop NaNs
            data = data.dropna()

            # Remove outliers
            filtered = data[col].pipe(remove_outliers)
            data = data.loc[filtered.index]

            # Decide if log scale is needed
            log_scale = should_use_log_scale(data[col])

            if log_scale:
                # Shift small values to avoid log(0)
                data[col] = np.log10(data[col] + 1e-8)

            plt.figure(figsize=(8, 6))
            sns.violinplot(
                x=split_col,
                y=col,
                data=data,
                scale='width',
                inner='quartile',
                cut=0,
                bw=0.2
            )
            title = f"{col} (log scale)" if log_scale else col
            plt.title(title, fontsize=14)
            plt.xlabel(split_col)
            plt.ylabel(col if not log_scale else f"log10({col})")
            plt.tight_layout()
            pdf.savefig()
            plt.close()

    print(f"Violin plots saved to {output_pdf}")


if __name__ == "__main__":
    main()
