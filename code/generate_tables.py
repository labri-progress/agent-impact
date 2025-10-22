#!/usr/bin/env python3
"""
Generate GitHub search URL tables from heuristic pattern CSVs.

Usage:
    python generate_heuristics_tables.py <input_directory> [--per-tool-md]

The input directory should contain:
    - authors.csv
    - files.csv
    - branches.csv
    - labels.csv
    - tools.csv (optional: name,url)

Outputs (in current directory):
    - heuristics.csv
    - heuristics.md
    - heuristics.tex
    - tools/ (if --per-tool-md is specified)
"""

import csv
import urllib.parse
import sys
import re
from pathlib import Path
from collections import defaultdict

def build_file_url(pattern: str) -> str:
    """Build a GitHub search URL for a file/directory path pattern (readable, not percent-encoded)."""
    if pattern.endswith('/'):
        suffix = ''  # for directories
    else:
        suffix = '$'  # for files, match end of path

    escaped_pattern = pattern.replace('.', r'\.').replace('-', r'\-').replace('/', r'\/')
    regex = f"(?:^|\\/)({escaped_pattern}){suffix}/"
    encoded = urllib.parse.quote(f"path:/{regex}")
    return f"https://github.com/search?q={encoded}&type=code"

def build_file_url_old(pattern: str) -> str:
    """Build a GitHub search URL for a file/directory path pattern (readable, not percent-encoded)."""
    if pattern.endswith('/'):
        suffix = ''  # for directories
    else:
        suffix = '$'  # for files, match end of path

    escaped_pattern = pattern.replace('.', r'\.').replace('-', r'\-').replace('/', r'\/')
    regex = f"(?:^|\/)({escaped_pattern}){suffix}/"
    # Don't percent-encode; GitHub search supports raw query strings
    query = f"path:/{regex}"
    return f"https://github.com/search?q={query}&type=code"

def build_author_url(pattern: str) -> str:
    """Build a GitHub commits search URL for commits authored by the pattern."""
    # readable form without encoding
    #query = f'author:"{pattern}"'
    encoded = urllib.parse.quote(f'author:"{pattern}"')
    return f"https://github.com/search?q={encoded}&type=commits"


def build_coauthor_url(pattern: str) -> str:
    """Build a GitHub commits search URL for Co-authored-by matching the pattern."""
    encoded = urllib.parse.quote(f'Co-authored-by:"{pattern}"')
    return f"https://github.com/search?q={encoded}&type=commits"


def build_branch_url(pattern: str) -> str:
    """Build a GitHub search URL for PR branch names."""
    query = urllib.parse.quote(f'head:{pattern} type:pr')
    return f"https://github.com/search?q={query}&type=pullrequests"


def build_label_url(pattern: str) -> str:
    """Build a GitHub search URL for PR labels."""
    query = urllib.parse.quote(f'label:{pattern} type:pr')
    return f"https://github.com/search?q={query}&type=pullrequests"


def sanitize_filename(name: str) -> str:
    """Sanitize tool name for use as filename."""
    # Replace spaces and special characters with underscores
    sanitized = re.sub(r'[^\w\-]', '_', name)
    # Remove multiple consecutive underscores
    sanitized = re.sub(r'_+', '_', sanitized)
    # Remove leading/trailing underscores
    sanitized = sanitized.strip('_')
    return sanitized.lower()


def read_patterns(csv_path: Path) -> list[dict]:
    """Read patterns from a CSV file."""
    patterns = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            patterns.append({
                'pattern': row['pattern'].strip(),
                'type': row['type'].strip(),
                'subtype': row['subtype'].strip()
            })
    return patterns


def read_tool_urls(csv_path: Path) -> dict:
    """Read tool URLs from tools.csv."""
    tool_urls = {}
    if not csv_path.exists():
        return tool_urls

    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = row['name'].strip()
            url = row['url'].strip()
            tool_urls[name] = url

    return tool_urls


def group_by_tool(input_dir: Path) -> dict:
    """
    Read all CSV files and group patterns by tool (subtype).

    Returns:
        dict mapping tool_name -> {
            'files': [(pattern, url), ...],
            'authors': [(pattern, url), ...],
            'coauthors': [(pattern, url), ...],
            'branches': [(pattern, url), ...],
            'labels': [(pattern, url), ...]
        }
    """
    tools = defaultdict(lambda: {
        'files': [],
        'authors': [],
        'coauthors': [],
        'branches': [],
        'labels': []
    })

    # Process files
    files_path = input_dir / "files.csv"
    if files_path.exists():
        for row in read_patterns(files_path):
            url = build_file_url(row['pattern'])
            tools[row['subtype']]['files'].append((row['pattern'], url))

    # Process authors (both author and coauthor)
    authors_path = input_dir / "authors.csv"
    if authors_path.exists():
        for row in read_patterns(authors_path):
            author_url = build_author_url(row['pattern'])
            coauthor_url = build_coauthor_url(row['pattern'])
            tools[row['subtype']]['authors'].append((row['pattern'], author_url))
            tools[row['subtype']]['coauthors'].append((row['pattern'], coauthor_url))

    # Process branches
    branches_path = input_dir / "branches.csv"
    if branches_path.exists():
        for row in read_patterns(branches_path):
            url = build_branch_url(row['pattern'])
            tools[row['subtype']]['branches'].append((row['pattern'], url))

    # Process labels
    labels_path = input_dir / "labels.csv"
    if labels_path.exists():
        for row in read_patterns(labels_path):
            url = build_label_url(row['pattern'])
            tools[row['subtype']]['labels'].append((row['pattern'], url))

    return dict(tools)


def generate_csv_table(tools: dict, tool_urls: dict, output_path: Path):
    """Generate CSV table with double columns (pattern, URL)."""
    fieldnames = [
        'Tool', 'Tool_URL',
        'File_Pattern', 'File_URL',
        'Commit_CoAuth_Pattern', 'Commit_CoAuth_URL',
        'Commit_Auth_Pattern', 'Commit_Auth_URL',
        'Branch_Pattern', 'Branch_URL',
        'Label_Pattern', 'Label_URL'
    ]

    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for tool in sorted(tools.keys()):
            data = tools[tool]

            # Join multiple patterns/URLs with semicolon
            file_patterns = '; '.join(p for p, _ in data['files'])
            file_urls = '; '.join(u for _, u in data['files'])

            coauth_patterns = '; '.join(p for p, _ in data['coauthors'])
            coauth_urls = '; '.join(u for _, u in data['coauthors'])

            auth_patterns = '; '.join('auth' for _ in data['authors'])
            auth_urls = '; '.join(u for _, u in data['authors'])

            branch_patterns = '; '.join(p for p, _ in data['branches'])
            branch_urls = '; '.join(u for _, u in data['branches'])

            label_patterns = '; '.join(p for p, _ in data['labels'])
            label_urls = '; '.join(u for _, u in data['labels'])

            writer.writerow({
                'Tool': tool,
                'Tool_URL': tool_urls.get(tool, ''),
                'File_Pattern': file_patterns,
                'File_URL': file_urls,
                'Commit_CoAuth_Pattern': coauth_patterns,
                'Commit_CoAuth_URL': coauth_urls,
                'Commit_Auth_Pattern': auth_patterns,
                'Commit_Auth_URL': auth_urls,
                'Branch_Pattern': branch_patterns,
                'Branch_URL': branch_urls,
                'Label_Pattern': label_patterns,
                'Label_URL': label_urls
            })

    print(f"✅ CSV table generated: {output_path}")


def generate_markdown_table(tools: dict, tool_urls: dict, output_path: Path):
    """Generate Markdown table with clickable links."""
    with open(output_path, 'w', encoding='utf-8') as f:
        # Header
        f.write("| Tool | File | Commit | Branches | Labels |\n")
        f.write("|------|------|--------|----------|--------|\n")

        for tool in sorted(tools.keys()):
            data = tools[tool]

            # Tool column with optional link
            if tool in tool_urls:
                tool_cell = f"[{tool}]({tool_urls[tool]})"
            else:
                tool_cell = tool

            # File column
            if data['files']:
                file_links = ', '.join(f"[{p}]({u})" for p, u in data['files'])
            else:
                file_links = '-'

            # Commit column - pair coauthor and author links
            commit_parts = []
            for i in range(max(len(data['coauthors']), len(data['authors']))):
                if i < len(data['coauthors']):
                    p, u = data['coauthors'][i]
                    commit_parts.append(f"[{p}]({u})")
                if i < len(data['authors']):
                    _, u = data['authors'][i]
                    commit_parts.append(f"[auth]({u})")
            commit_links = ', '.join(commit_parts) if commit_parts else '-'

            # Branches column
            if data['branches']:
                branch_links = ', '.join(f"[{p}]({u})" for p, u in data['branches'])
            else:
                branch_links = '-'

            # Labels column
            if data['labels']:
                label_links = ', '.join(f"[{p}]({u})" for p, u in data['labels'])
            else:
                label_links = '-'

            f.write(f"| {tool_cell} | {file_links} | {commit_links} | {branch_links} | {label_links} |\n")

    print(f"✅ Markdown table generated: {output_path}")

def write_latex_command(f):
    # Write LaTeX command definition
    f.write("% Styling command for heuristic links based on result count\n")
    f.write("% Usage: \\heuristiclink{text}{url}{count}\n")
    f.write("% Count thresholds:\n")
    f.write("%   < 500: hidden (no output)\n")
    f.write("%   500-1000: gray text\n")
    f.write("%   1000-10000: black text (normal)\n")
    f.write("%   10K-100K: bold black\n")
    f.write("%   100K-1M: bold orange\n")
    f.write("%   > 1M: bold red\n")
    f.write("% Automatically adds commas between links (but not after hidden or last link)\n")
    f.write("\\makeatletter\n")
    f.write("\\newcommand{\\heuristiclink}[3]{%\n")
    f.write("  \\ifnum#3<500\n")
    f.write("    % Hide links with < 500 results\n")
    f.write("  \\else\\ifnum#3<1000\n")
    f.write("    % 500-1000: gray\n")
    f.write("    {\\color{gray}\\href{#2}{#1}}%\n")
    f.write("    \\@ifnextchar\\heuristiclink{, }{}%\n")
    f.write("  \\else\\ifnum#3<10000\n")
    f.write("    % 1000-10000: normal black\n")
    f.write("    \\href{#2}{#1}%\n")
    f.write("    \\@ifnextchar\\heuristiclink{, }{}%\n")
    f.write("  \\else\\ifnum#3<100000\n")
    f.write("    % 10K-100K: bold\n")
    f.write("    \\textbf{\\href{#2}{#1}}%\n")
    f.write("    \\@ifnextchar\\heuristiclink{, }{}%\n")
    f.write("  \\else\\ifnum#3<1000000\n")
    f.write("    % 100K-1M: bold orange\n")
    f.write("    {\\color{orange}\\textbf{\\href{#2}{#1}}}%\n")
    f.write("    \\@ifnextchar\\heuristiclink{, }{}%\n")
    f.write("  \\else\n")
    f.write("    % > 1M: bold red\n")
    f.write("    {\\color{red}\\textbf{\\href{#2}{#1}}}%\n")
    f.write("    \\@ifnextchar\\heuristiclink{, }{}%\n")
    f.write("  \\fi\\fi\\fi\\fi\\fi\n")
    f.write("}\n")
    f.write("\\makeatother\n\n")

def generate_latex_table(tools: dict, tool_urls: dict, output_path: Path):
    """Generate LaTeX table with clickable hyperlinks and count-based styling."""
    def escape_latex_text(text: str) -> str:
        """Escape special LaTeX characters in visible text (labels)."""
        replacements = {
            '\\': r'\textbackslash{}',
            '&': r'\&',
            '%': r'\%',
            '$': r'\$',
            '#': r'\#',
            '_': r'\_',
            '{': r'\{',
            '}': r'\}',
            '~': r'\textasciitilde{}',
            '^': r'\textasciicircum{}',
        }
        for old, new in replacements.items():
            text = text.replace(old, new)
        return text

    def escape_latex_url(url: str) -> str:
        """Escape only LaTeX-breaking characters in URLs for \href{}."""
        replacements = {
            '\\': r'\\',
            '&': r'\&',
            '%': r'\%',
            '$': r'\$',
            '#': r'\#',
            '_': r'\_',
        }
        for old, new in replacements.items():
            url = url.replace(old, new)
        return url
        # return url.replace('\\', r'\\').replace('%', r'\%').replace('#', r'\#').replace('~', r'\~{}').replace('&', r'\&').replace('_', r'\_')#.replace('$', r'\$')

    with open(output_path, 'w', encoding='utf-8') as f:
        # Write LaTeX command definition
        write_latex_command(f)

        # Table preamble
        f.write("\\begin{table*}[htbp]\n")
        f.write("\\centering\n")
        f.write("\\begin{tabular}{>{\\raggedright\\arraybackslash}p{2.5cm}>{\\raggedright\\arraybackslash}p{5cm}>{\\raggedright\\arraybackslash}p{4.5cm}>{\\raggedright\\arraybackslash}p{2cm}>{\\raggedright\\arraybackslash}p{2cm}}\n")
        f.write("\\hline\n")
        f.write("\\textbf{Tool} & \\textbf{File} & \\textbf{Commit} & \\textbf{Branches} & \\textbf{Labels} \\\\\n")
        f.write("\\hline\n")

        for tool in sorted(tools.keys()):
            data = tools[tool]
            tool_escaped = escape_latex_text(tool)

            # Tool column with optional hyperlink
            if tool in tool_urls:
                tool_cell = f"\\href{{{escape_latex_url(tool_urls[tool])}}}{{{tool_escaped}}}"
            else:
                tool_cell = tool_escaped

            # File column
            if data['files']:
                file_links = ' '.join(
                    f"\\heuristiclink{{{escape_latex_text(p)}}}{{{escape_latex_url(u)}}}{{1000}}"
                    for p, u in data['files']
                )
            else:
                file_links = '-'

            # Commit column
            commit_parts = []
            for i in range(max(len(data['coauthors']), len(data['authors']))):
                if i < len(data['coauthors']):
                    p, u = data['coauthors'][i]
                    commit_parts.append(
                        f"\\heuristiclink{{{escape_latex_text(p)}}}{{{escape_latex_url(u)}}}{{1000}}"
                    )
                if i < len(data['authors']):
                    _, u = data['authors'][i]
                    commit_parts.append(
                        f"\\heuristiclink{{auth}}{{{escape_latex_url(u)}}}{{1000}}"
                    )
            commit_links = ' '.join(commit_parts) if commit_parts else '-'

            # Branches column
            if data['branches']:
                branch_links = ' '.join(
                    f"\\heuristiclink{{{escape_latex_text(p)}}}{{{escape_latex_url(u)}}}{{1000}}"
                    for p, u in data['branches']
                )
            else:
                branch_links = '-'

            # Labels column
            if data['labels']:
                label_links = ' '.join(
                    f"\\heuristiclink{{{escape_latex_text(p)}}}{{{escape_latex_url(u)}}}{{1000}}"
                    for p, u in data['labels']
                )
            else:
                label_links = '-'

            # Write table row
            f.write(f"{tool_cell} & {file_links} & {commit_links} & {branch_links} & {label_links} \\\\\n")
            f.write("\\hline\n")

        f.write("\\end{tabular}\n")
        f.write("\\caption{GitHub Search Heuristics by Tool}\n")
        f.write("\\label{tab:heuristics}\n")
        f.write("\\end{table*}\n")

    print(f"✅ LaTeX table generated: {output_path}")


def generate_per_tool_markdown(tools: dict, tool_urls: dict, output_dir: Path):
    """Generate individual markdown files for each tool."""

    def escape_markdown_url(url: str) -> str:
        """Escape characters that can interfere with Markdown formatting."""
        escape_map = {
            '|': r'\|',
            '[': r'\[',
            ']': r'\]',
            '(': r'\(',
            ')': r'\)',
        }
        for char, escaped in escape_map.items():
            url = url.replace(char, escaped)
        return url


    output_dir.mkdir(exist_ok=True)

    for tool in sorted(tools.keys()):
        data = tools[tool]
        filename = sanitize_filename(tool) + ".md"
        filepath = output_dir / filename

        with open(filepath, 'w', encoding='utf-8') as f:
            # Title
            f.write(f"# {tool}\n\n")

            # Tool URL if available
            if tool in tool_urls:
                f.write(f"[Tool Website]({tool_urls[tool]})\n\n")

            # Files section
            f.write("## Files\n\n")
            if data['files']:
                for pattern, url in data['files']:
                    f.write(f"- [{pattern}]({url})\n")
            else:
                f.write("No heuristic yet\n")
            f.write("\n")

            # Commits section
            f.write("## Commits\n\n")
            if data['coauthors'] or data['authors']:
                for i in range(max(len(data['coauthors']), len(data['authors']))):
                    parts = []
                    if i < len(data['coauthors']):
                        p, u = data['coauthors'][i]
                        parts.append(f"[{p}]({u})")
                    if i < len(data['authors']):
                        _, u = data['authors'][i]
                        parts.append(f"[auth]({u})")
                    f.write(f"- {', '.join(parts)}\n")
            else:
                f.write("No heuristic yet\n")
            f.write("\n")

            # Branches section
            f.write("## Branches\n\n")
            if data['branches']:
                for pattern, url in data['branches']:
                    f.write(f"- [{pattern}]({url})\n")
            else:
                f.write("No heuristic yet\n")
            f.write("\n")

            # Labels section
            f.write("## Labels\n\n")
            if data['labels']:
                for pattern, url in data['labels']:
                    f.write(f"- [{pattern}]({url})\n")
            else:
                f.write("No heuristic yet\n")
            f.write("\n")

    print(f"✅ Per-tool markdown files generated in {output_dir}/ ({len(tools)} files)")

def generate_counts_csv(tools: dict, output_path: Path):
    """Generate a CSV file template for heuristic counts to be filled in later."""
    fieldnames = ['tool', 'heuristic_type', 'pattern', 'count']

    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for tool in sorted(tools.keys()):
            data = tools[tool]

            # File patterns
            for pattern, _ in data['files']:
                writer.writerow({
                    'tool': tool,
                    'heuristic_type': 'file',
                    'pattern': pattern,
                    'count': ''
                })

            # Co-author patterns
            for pattern, _ in data['coauthors']:
                writer.writerow({
                    'tool': tool,
                    'heuristic_type': 'co_author',
                    'pattern': pattern,
                    'count': ''
                })

            # Author patterns
            for pattern, _ in data['authors']:
                writer.writerow({
                    'tool': tool,
                    'heuristic_type': 'author',
                    'pattern': pattern,
                    'count': ''
                })

            # Branch patterns
            for pattern, _ in data['branches']:
                writer.writerow({
                    'tool': tool,
                    'heuristic_type': 'branch',
                    'pattern': pattern,
                    'count': ''
                })

            # Label patterns
            for pattern, _ in data['labels']:
                writer.writerow({
                    'tool': tool,
                    'heuristic_type': 'label',
                    'pattern': pattern,
                    'count': ''
                })

    print(f"✅ Counts template generated: {output_path}")

def main():
    if len(sys.argv) < 2:
        print("Usage: python generate_heuristics_tables.py <input_directory> [--per-tool-md]")
        sys.exit(1)

    input_dir = Path(sys.argv[1])
    generate_per_tool = "--per-tool-md" in sys.argv

    if not input_dir.is_dir():
        print(f"Error: {input_dir} is not a directory")
        sys.exit(1)

    # Check for required files
    required_files = ['authors.csv', 'files.csv', 'branches.csv', 'labels.csv']
    for filename in required_files:
        if not (input_dir / filename).exists():
            print(f"Warning: {filename} not found in {input_dir}")

    # Read tool URLs (optional)
    tool_urls = read_tool_urls(input_dir / "tools.csv")
    if tool_urls:
        print(f"Loaded URLs for {len(tool_urls)} tools")

    # Read and group patterns by tool
    print(f"Reading patterns from {input_dir}...")
    tools = group_by_tool(input_dir)
    print(f"Found {len(tools)} tools")

    # Generate output files in current directory
    generate_csv_table(tools, tool_urls, Path("heuristics.csv"))
    generate_markdown_table(tools, tool_urls, Path("heuristics.md"))
    generate_latex_table(tools, tool_urls, Path("heuristics.tex"))

    # Generate per-tool markdown if requested
    if generate_per_tool:
        generate_per_tool_markdown(tools, tool_urls, Path("tools"))

    generate_counts_csv(tools, Path("counts.csv"))

    print("\n✅ All tables generated successfully!")


if __name__ == "__main__":
    main()
