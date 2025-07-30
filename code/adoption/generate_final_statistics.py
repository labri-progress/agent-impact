#!/usr/bin/env python3
"""
Generates the final adoption statistics report.

This script is the final step in the adoption analysis pipeline. It takes the
aggregated results from the main processing task and calculates the final
adoption percentages, correctly accounting for the total number of repositories
analyzed.
"""

import argparse
import csv
from pathlib import Path
import sys
from collections import defaultdict
import re

from aie.io import csv as aie_csv

def load_and_compile_tool_patterns(patterns_csv: str) -> Dict[str, re.Pattern]:
    """Loads patterns from a CSV and compiles them into a single regex per tool."""
    patterns_by_tool = defaultdict(list)
    try:
        with open(patterns_csv, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                tool_name = row['tool_name'].strip()
                pattern_str = row['file_pattern'].strip()
                if '.' in pattern_str and r'\.' not in pattern_str:
                    pattern_str = pattern_str.replace('.', r'\.')
                if not pattern_str.startswith('(^|/)') and not pattern_str.startswith('^'):
                    pattern_str = '(^|/)' + pattern_str
                patterns_by_tool[tool_name].append(pattern_str)
    except FileNotFoundError:
        print(
            f"Error: Pattern file '{patterns_csv}' not found.", file=sys.stderr)
        sys.exit(1)

    compiled_patterns = {}
    for tool_name, patterns in patterns_by_tool.items():
        combined_regex_str = "|".join(f"({p})" for p in patterns)
        compiled_patterns[tool_name] = re.compile(combined_regex_str)

    return compiled_patterns


def write_adoption_statistics(output_csv: str, summary_csv_path: str, all_tools: List[str], total_repos: int):
    """Calculates and writes adoption statistics to a CSV file."""
    print("\n--- Calculating final adoption statistics ---")

    try:
        summary_data = aie_csv.read_csv(summary_csv_path)
    except FileNotFoundError:
        print(f"Error: Summary CSV '{summary_csv_path}' not found.", file=sys.stderr)
        sys.exit(1)

    repos_with_tools = {row['url'] for row in summary_data if row.get('uses_any_tool') == 'True'}
    
    tool_summary = defaultdict(int)
    for tool_name in all_tools:
        count = sum(1 for row in summary_data if row.get(f'uses_{tool_name}', '0') != '0')
        tool_summary[tool_name] = count

    with open(output_csv, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['metric', 'value', 'percentage'])

        repos_using_any_tool = len(repos_with_tools)
        any_tool_pct = (repos_using_any_tool / total_repos * 100) if total_repos else 0

        writer.writerow(['total_repositories_analyzed', total_repos, '100.0%'])
        writer.writerow(
            ['repos_using_any_tool', repos_using_any_tool, f'{any_tool_pct:.1f}%'])
        writer.writerow(['repos_using_no_tools', total_repos - repos_using_any_tool, f'{100 - any_tool_pct:.1f}%'])
        writer.writerow([])

        for tool_name in all_tools:
            count = tool_summary[tool_name]
            pct = (count / total_repos * 100) if total_repos else 0
            writer.writerow([f'{tool_name}_adoption', count, f'{pct:.1f}%'])

    print(f"✅ Final adoption statistics written to {output_csv}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate the final adoption statistics report.")
    parser.add_argument(
        "summary_csv", help="Path to the final, aggregated summary CSV from the main task.")
    parser.add_argument(
        "patterns_csv", help="Path to the CSV file containing tool patterns.")
    parser.add_argument(
        "output_csv", help="Path for the final statistics CSV report.")
    parser.add_argument(
        "--total-repos", type=int, required=True, help="The total number of repositories to use as the denominator for statistics.")
    
    args = parser.parse_args()

    tool_patterns = load_and_compile_tool_patterns(args.patterns_csv)
    all_tool_names = sorted(tool_patterns.keys())

    write_adoption_statistics(
        args.output_csv,
        args.summary_csv,
        all_tool_names,
        args.total_repos
    )

if __name__ == "__main__":
    main()
