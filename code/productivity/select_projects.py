#!/usr/bin/env python3
"""
Selects projects from a larger manifest file for the productivity pipeline.

This script filters projects based on their usage of specific tools. It can
select projects that exclusively use one of a given list of tools, as well
as projects that use none of the tracked tools (non-adopters).
"""
import os
import argparse
import random
import re
from typing import List, Dict
from collections import defaultdict

from aie.io import csv as csv_utils

def slugify(text: str) -> str:
    """Converts a string into a URL-friendly slug."""
    text = text.lower()
    text = re.sub(r'[\s_]+', '-', text)
    text = re.sub(r'[^a-z0-9-]', '', text)
    return text

def main():
    parser = argparse.ArgumentParser(
        description="Selects and samples project URLs from a manifest CSV based on tool usage.")
    parser.add_argument("input_manifest_csv",
                        help="Path to the main manifest CSV file with 'url' and 'uses_*' columns.")
    parser.add_argument("output_repos_csv",
                        help="Path to the output CSV file to be created with project category and adoption date.")
    parser.add_argument("--tools", nargs='+', required=True,
                        help="A list of tool names to check for (e.g., 'Claude Code' 'Copilot').")
    parser.add_argument("-n", "--sample-size", type=int,
                        help="Number of projects to sample from each tool's adopters and from non-adopters.")
    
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
    print(f"Filtering for projects that exclusively use one of: {', '.join(args.tools)}")
    
    # Find all 'uses_*' columns in the manifest
    all_tool_columns = [key for key in projects_data[0].keys() if key.startswith('uses_') and key != 'uses_any_tool']
    
    # Normalize the input tool names for matching
    target_tools_lower = [tool.lower() for tool in args.tools]

    exclusive_adopters = defaultdict(list)
    non_adopters = []

    for p in projects_data:
        # Find which tools this project uses
        used_tools = []
        for col in all_tool_columns:
            if p.get(col) in ['1', 'True', 'true']:
                # Extract tool name from column name 'uses_Tool Name'
                used_tools.append(col[5:])
        
        # --- Categorize the project ---
        if not used_tools:
            non_adopters.append({
                'github_url': p['url'],
                'category': 'non_adopter',
                'adoption_date': ''
            })
            continue

        # Check if the project uses exactly one of the target tools and no others
        matched_target_tools = []
        for used_tool in used_tools:
            for target_tool in target_tools_lower:
                if target_tool in used_tool.lower():
                    matched_target_tools.append(used_tool)
                    break # Move to the next used_tool
        
        if len(used_tools) == 1 and len(matched_target_tools) == 1:
            tool_name = matched_target_tools[0]
            category_slug = slugify(tool_name)
            
            exclusive_adopters[tool_name].append({
                'github_url': p['url'],
                'category': category_slug,
                'adoption_date': p.get(f'adoption_ts_{tool_name}', '')
            })

    # --- Report Findings ---
    for tool_name, projects in exclusive_adopters.items():
        print(f"Found {len(projects)} projects using ONLY '{tool_name}'.")
    print(f"Found {len(non_adopters)} projects using NO tools.")

    # --- Sampling and Final Selection ---
    selected_projects = []
    
    # Handle non-adopters first
    if args.sample_size and len(non_adopters) > args.sample_size:
        print(f"Sampling {args.sample_size} non-adopters...")
        selected_projects.extend(random.sample(non_adopters, args.sample_size))
    else:
        selected_projects.extend(non_adopters)

    # Handle each tool's adopters
    for tool_name, projects in exclusive_adopters.items():
        if args.sample_size and len(projects) > args.sample_size:
            print(f"Sampling {args.sample_size} adopters for '{tool_name}'...")
            selected_projects.extend(random.sample(projects, args.sample_size))
        else:
            selected_projects.extend(projects)

    if not selected_projects:
        print("No repository URLs were selected based on the criteria.")
        exit(0)
        
    random.shuffle(selected_projects)
    print(f"\nTotal repositories selected: {len(selected_projects)}. Writing to {args.output_repos_csv}...")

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