#!/usr/bin/env python3
"""
Selects projects from a larger manifest file and prepares a simple CSV for the productivity pipeline.
This script can perform sampling to select a balanced number of projects that adopt a specific tool
versus those that adopt no tools.
"""
import os
import argparse
import random
from typing import List, Dict

from aie.io import csv as csv_utils

def main():
    parser = argparse.ArgumentParser(
        description="Selects and samples project URLs from a manifest CSV.")
    parser.add_argument("input_manifest_csv",
                        help="Path to the main manifest CSV file with a 'url' column.")
    parser.add_argument("output_repos_csv",
                        help="Path to the output CSV file to be created with project category and adoption date.")
    parser.add_argument("-n", "--sample-size", type=int,
                        help="Number of projects to sample from adopters and non-adopters.")
    
    args = parser.parse_args()

    # Ensure the output directory exists
    output_dir = os.path.dirname(args.output_repos_csv)
    os.makedirs(output_dir, exist_ok=True)

    print(f"Reading project data from {args.input_manifest_csv}...")
    try:
        projects_data = csv_utils.read_csv(args.input_manifest_csv, expect_headers=True)
    except Exception as e:
        print(f"Error reading manifest file {args.input_manifest_csv}: {e}")
        exit(1)

    if not projects_data:
        print("No project data found in the input file.")
        exit(0)

    # --- Filtering Logic ---
    tool_columns = [key for key in projects_data[0].keys() if key.startswith('uses_') and key != 'uses_any_tool']
    
    claude_only_adopters = []
    non_adopters = []

    for p in projects_data:
        # Check for non-adopters first
        if p.get('uses_any_tool') in ['0', 'False', 'false']:
            non_adopters.append({
                'github_url': p['url'],
                'category': 'non_adopter',
                'adoption_date': ''
            })
            continue

        # Check for pure "Claude Code" adopters
        is_claude_adopter = p.get('uses_Claude Code') in ['1', 'True', 'true']
        if is_claude_adopter:
            other_tools_used = False
            for tool_col in tool_columns:
                if tool_col != 'uses_Claude Code' and p.get(tool_col) in ['1', 'True', 'true']:
                    other_tools_used = True
                    break
            
            if not other_tools_used:
                claude_only_adopters.append({
                    'github_url': p['url'],
                    'category': 'claude_adopter',
                    'adoption_date': p.get('adoption_ts_Claude Code', '')
                })

    print(f"Found {len(claude_only_adopters)} projects using ONLY 'Claude Code'.")
    print(f"Found {len(non_adopters)} projects using NO tools.")

    # --- Sampling Logic ---
    selected_projects = []
    if args.sample_size:
        print(f"Performing sampling with a target size of {args.sample_size} for each group...")
        
        # Sample from adopters
        if len(claude_only_adopters) > args.sample_size:
            adopter_sample = random.sample(claude_only_adopters, args.sample_size)
        else:
            adopter_sample = claude_only_adopters
        
        # Sample from non-adopters to match the number of selected adopters
        if len(non_adopters) > len(adopter_sample):
            non_adopter_sample = random.sample(non_adopters, len(adopter_sample))
        else:
            non_adopter_sample = non_adopters

        print(f"Selected {len(adopter_sample)} adopters and {len(non_adopter_sample)} non-adopters.")
        selected_projects = adopter_sample + non_adopter_sample
        random.shuffle(selected_projects) # Shuffle to mix the groups
    else:
        # If no sampling, take all qualifying projects
        print("No sampling requested. Selecting all qualifying projects.")
        selected_projects = claude_only_adopters + non_adopters

    if not selected_projects:
        print("No repository URLs were selected based on the criteria.")
        exit(0)

    print(f"Total repositories selected: {len(selected_projects)}. Writing to {args.output_repos_csv}...")

    # --- Write Output ---
    header = ["github_url", "category", "adoption_date"]
    try:
        csv_utils.write_csv(args.output_repos_csv, selected_projects, headers=header)
        print("Successfully created the repository list for the pipeline.")
    except Exception as e:
        print(f"Error writing to {args.output_repos_csv}: {e}")
        exit(1)

if __name__ == "__main__":
    main()
