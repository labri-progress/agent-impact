#!/usr/bin/env python3
"""
Generate main.tex from report parts scattered across RQ1-RQ5 and r2 subdirectories.
Uses common.py's partial path functionality to read and write files.
"""

import argparse
import shutil
from pathlib import Path
from typing import Dict, List

from common import set_input_path, get_report_path, write_file


def get_section_metadata() -> Dict[str, Dict[str, str]]:
    """
    Return metadata for each research question section.
    """
    return {
        "rq1": {
            "title": "RQ1: Overview and Adoption Statistics",
            "intro": "We begin with overall statistics of tool adoption across the surveyed repositories.",
        },
        "rq2": {
            "title": "RQ2: Adoption Ratios and Effect Sizes",
            "intro": "We analyze the adoption ratios for different metrics and compute effect sizes to understand the magnitude of adoption changes.",
        },
        "rq3": {
            "title": "RQ3: Property Analysis and Categorization",
            "intro": "We examine repository properties and categorize adoption patterns across different dimensions.",
        },
        "rq4": {
            "title": "RQ4: Tool-Specific Adoption Patterns",
            "intro": "We present visualizations of tool-specific adoption patterns and co-adoption relationships.",
        },
        "rq5": {
            "title": "RQ5: Commit Size Analysis",
            "intro": "We analyze how tool adoption affects commit sizes across the studied repositories.",
        },
        "r2": {
            "title": "Appendix: Replication Analysis",
            "intro": "Additional analysis and replication studies.",
        },
    }


def discover_report_files(report_root: Path) -> Dict[str, Dict]:
    """
    Discover all report parts (tex files and subdirs with PDFs).
    
    Returns:
        {section_name: {"tex_files": [...], "subdirs": [...]}}
    """
    sections = {}
    section_order = ["rq1", "rq2", "rq3", "rq4", "rq5", "r2"]

    for section in section_order:
        section_path = report_root / section
        if not section_path.exists():
            continue

        tex_files = []
        subdirs = []

        for item in sorted(section_path.iterdir()):
            if item.name.startswith("."):
                continue

            if item.is_file() and item.suffix == ".tex":
                tex_files.append(item.name)
            elif item.is_dir():
                # Check if subdir has content (PDFs, PNGs, etc.)
                has_content = any(
                    f.suffix.lower() in [".pdf", ".png", ".jpg", ".jpeg"]
                    for f in item.rglob("*")
                    if f.is_file()
                )
                if has_content:
                    subdirs.append(item.name)

        if tex_files or subdirs:
            sections[section] = {"tex_files": tex_files, "subdirs": subdirs}

    return sections


def filename_to_subsection_name(dirname: str) -> str:
    """Convert directory name to nice subsection title."""
    # Convert snake_case to Title Case
    return dirname.replace("_", " ").title()


def read_figure_metadata(txt_path: Path) -> tuple[str, str] | None:
    """
    Read label and caption from companion .txt file.
    
    Format:
    Line 1: fig:label-name
    Line 2+: Caption text
    
    Returns:
        (label, caption) tuple or None if file doesn't exist
    """
    if not txt_path.exists():
        return None
    
    try:
        lines = txt_path.read_text().strip().split('\n', 1)
        if len(lines) < 2:
            return None
        label = lines[0].strip()
        caption = lines[1].strip()
        return (label, caption)
    except Exception as e:
        print(f"   ⚠️  Error reading {txt_path.name}: {e}")
        return None


def generate_latex_document(sections: Dict[str, Dict], metadata: Dict[str, Dict]) -> str:
    """
    Generate main.tex content from discovered sections.
    """
    lines = [
        r"\documentclass{article}",
        r"\usepackage{inputenc}",
        r"\title{Agent Impact Report}",
        r"\author{Automated Analysis}",
        r"\date{\today}",
        "",
    ]
    
    # Include resource files (commands, sparklines, etc.)
    resources_dir = get_report_path("resources")
    if resources_dir.exists():
        for resource_file in sorted(resources_dir.glob("*.tex")):
            lines.append(f"\\input{{resources/{resource_file.stem}}}")
    
    lines.extend([
        "",
        r"\begin{document}",
        r"\maketitle",
        r"\tableofcontents",
        r"\newpage",
        "",
    ])

    for section_name, content in sections.items():
        meta = metadata.get(section_name, {})
        title = meta.get("title", section_name.upper())
        intro = meta.get("intro", "")

        # Add section heading
        lines.append(f"\\section{{{title}}}")
        lines.append("")

        # Add intro if available
        if intro:
            lines.append(intro)
            lines.append("")

        # Add tex files
        for tex_file in content.get("tex_files", []):
            # Remove .tex extension for \input command
            tex_name = tex_file[:-4] if tex_file.endswith(".tex") else tex_file
            lines.append(f"\\input{{{section_name}/{tex_name}}}")

        if content.get("tex_files"):
            lines.append("")

        # Add subdirectories (PDFs)
        for subdir in content.get("subdirs", []):
            subsection_title = filename_to_subsection_name(subdir)
            lines.append(f"\\subsection{{{subsection_title}}}")
            lines.append("")

            # Include all PDFs in the subdir
            subdir_path = get_report_path(f"{section_name}/{subdir}")
            pdf_files = sorted([f for f in subdir_path.glob("*.pdf")])

            for pdf in pdf_files:
                # Create relative path from report root
                rel_path = pdf.relative_to(get_report_path(""))
                
                # Check for companion .txt file with label and caption
                txt_path = pdf.with_suffix(".txt")
                fig_metadata = read_figure_metadata(txt_path)
                
                if fig_metadata:
                    label, caption = fig_metadata
                    # Generate LaTeX figure environment with label and caption
                    lines.append(r"\begin{figure}[h]")
                    lines.append(r"\centering")
                    lines.append(f"\\includegraphics[width=\\textwidth]{{{rel_path}}}")
                    lines.append(f"\\caption{{{caption}}}")
                    lines.append(f"\\label{{{label}}}")
                    lines.append(r"\end{figure}")
                else:
                    # No metadata, just include the PDF directly
                    lines.append(f"\\includepdf[pages=-]{{{rel_path}}}")

            lines.append("")

        lines.append(r"\newpage")
        lines.append("")

    lines.append(r"\end{document}")

    return "\n".join(lines)


def copy_resources(report_root: Path) -> None:
    """
    Copy LaTeX resource files to report root.
    """
    resources_src = Path(__file__).parent / "resources"
    resources_dst = report_root / "resources"
    
    if resources_src.exists():
        # Create destination directory if it doesn't exist
        resources_dst.mkdir(exist_ok=True)
        
        # Copy all .tex files
        for tex_file in resources_src.glob("*.tex"):
            shutil.copy2(tex_file, resources_dst / tex_file.name)
            print(f"   Copied: {tex_file.name}")


def main(input_path: str) -> None:
    """
    Generate main.tex from report directory.
    """
    set_input_path(input_path)
    report_root = get_report_path("")

    print(f"📂 Scanning report directory: {report_root}")
    
    # Copy resource files
    print(f"📋 Copying LaTeX resources...")
    copy_resources(report_root)

    sections = discover_report_files(report_root)
    metadata = get_section_metadata()

    print(f"✅ Found sections: {list(sections.keys())}")
    for section, content in sections.items():
        n_tex = len(content["tex_files"])
        n_sub = len(content["subdirs"])
        print(f"   {section}: {n_tex} tex files, {n_sub} subdirs")

    latex_content = generate_latex_document(sections, metadata)

    output_path = "main.tex"
    write_file(output_path, latex_content)

    print(f"✅ Generated main.tex")
    print(f"   Path: {get_report_path(output_path)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate main.tex from report parts (RQ1-RQ5, r2)"
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="../temp/new_adopters",
        help="Input directory containing the report structure",
    )
    args = parser.parse_args()

    main(args.input)
