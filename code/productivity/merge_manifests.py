#!/usr/bin/env python3
"""
Merges two CSV manifests based on a common URL column.

This utility is used to combine data from different pipeline steps, for example,
merging a manifest containing file-based adoption metrics with a manifest
containing the clone paths of successfully cloned repositories.
"""
import argparse
import pandas as pd
import sys

def main():
    parser = argparse.ArgumentParser(
        description="Merge two CSV manifests on a common URL column."
    )
    parser.add_argument("base_manifest_csv", help="The primary CSV file, containing the main set of data.")
    parser.add_argument("enrichment_manifest_csv", help="The CSV file containing data to be added (e.g., clone paths).")
    parser.add_argument("output_csv", help="Path for the final merged CSV file.")
    parser.add_argument("--key-column", default="github_url", help="The common column name to join on (default: github_url).")
    args = parser.parse_args()

    try:
        print(f"Reading base manifest from: {args.base_manifest_csv}")
        base_df = pd.read_csv(args.base_manifest_csv)
        # Standardize the key column name for merging
        if 'url' in base_df.columns and args.key_column not in base_df.columns:
            base_df.rename(columns={'url': args.key_column}, inplace=True)

        print(f"Reading enrichment manifest from: {args.enrichment_manifest_csv}")
        enrichment_df = pd.read_csv(args.enrichment_manifest_csv)
        if 'url' in enrichment_df.columns and args.key_column not in enrichment_df.columns:
            enrichment_df.rename(columns={'url': args.key_column}, inplace=True)

    except FileNotFoundError as e:
        print(f"Error: File not found - {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error reading CSV files: {e}", file=sys.stderr)
        sys.exit(1)

    if args.key_column not in base_df.columns:
        print(f"Error: Key column '{args.key_column}' not found in base manifest.", file=sys.stderr)
        sys.exit(1)
    if args.key_column not in enrichment_df.columns:
        print(f"Error: Key column '{args.key_column}' not found in enrichment manifest.", file=sys.stderr)
        sys.exit(1)

    # Select only the necessary columns from the enrichment df (the key and the new info)
    # This avoids duplicate columns if they exist in both files.
    enrichment_cols_to_keep = [args.key_column]
    for col in enrichment_df.columns:
        if col not in base_df.columns or col == args.key_column:
            enrichment_cols_to_keep.append(col)
    # Ensure no duplicates in the list of columns to keep
    enrichment_cols_to_keep = list(dict.fromkeys(enrichment_cols_to_keep))
    
    enrichment_subset_df = enrichment_df[enrichment_cols_to_keep]

    print(f"Performing inner merge on '{args.key_column}' column...")
    merged_df = pd.merge(base_df, enrichment_subset_df, on=args.key_column, how='inner')

    print(f"Merge complete. Found {len(merged_df)} common repositories.")

    if merged_df.empty:
        print("Warning: The merged manifest is empty. No common repositories were found.", file=sys.stderr)

    try:
        merged_df.to_csv(args.output_csv, index=False)
        print(f"Successfully wrote merged manifest to: {args.output_csv}")
    except Exception as e:
        print(f"Error writing final CSV: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
