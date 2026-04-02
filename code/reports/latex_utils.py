"""
Shared LaTeX generation utilities for report generation.

Consolidates duplicated functionality across multiple report scripts.
"""


def number_to_word(n: int) -> str:
    """Convert number to word for LaTeX command names."""
    words = [
        "zero",
        "one",
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "ten",
    ]
    return words[n] if n < len(words) else str(n)


def effect_size_interpretation(effect_size: float) -> str:
    """Interpret chi-squared effect size."""
    if effect_size < 0.1:
        return "Negligible"
    elif effect_size < 0.3:
        return "Small"
    elif effect_size < 0.5:
        return "Medium"
    else:
        return "Large"


def sanitize_latex_command_name(name: str) -> str:
    """
    Convert a string to a valid LaTeX command name.
    
    Removes/replaces problematic characters:
    - underscores
    - spaces
    - comparison operators (>, <, =)
    - hyphens
    """
    name = name.replace(" ", "").replace("_", "")
    name = name.replace(">", "gt").replace("<", "lt").replace("=", "eq")
    name = name.replace("-", "")
    return name


def generate_sparkline_command(
    values: list[float],
    command_name: str,
    scale_factor: float = 1.0,
    use_tikz_bars: bool = True,
) -> str:
    """
    Generate a LaTeX sparkline command definition.
    
    Parameters
    ----------
    values : list[float]
        Numeric values to include in sparkline
    command_name : str
        Full command name (including backslash), e.g., "\\mysparkline"
    scale_factor : float
        Scale factor to apply to values (default 1.0)
    use_tikz_bars : bool
        If True, use sparklineTikzBars; if False, use sparklineTikzLine
    
    Returns
    -------
    str
        LaTeX command definition
    """
    scaled_values = [f"{v * scale_factor:.2f}" for v in values]
    coords = ", ".join(scaled_values)
    
    if use_tikz_bars:
        return f"\\newcommand{{{command_name}}}{{\\sparklineTikzBars{{{coords}}}}}"
    else:
        return f"\\newcommand{{{command_name}}}{{\\sparklineTikzLine{{{coords}}}}}"


def format_chi2_results_as_latex(chi2_results: list[dict]) -> str:
    """
    Format chi-squared test results as LaTeX table.
    
    Parameters
    ----------
    chi2_results : list[dict]
        List of dicts with keys: metric/mask_name, chi2, p_value, effect_size, interpretation
    
    Returns
    -------
    str
        LaTeX table code
    """
    latex = "% Chi-Squared Test Results\n\n"
    latex += "\\begin{table}[ht]\n"
    latex += "\\centering\n"
    latex += "\\caption{Chi-squared goodness-of-fit tests}\n"
    latex += "\\label{tab:chi2_results}\n"
    latex += "\\begin{tabular}{lrrrl}\n"
    latex += "\\toprule\n"
    
    # Determine column header based on result keys
    if chi2_results and "mask_name" in chi2_results[0]:
        header_label = "Category"
    else:
        header_label = "Metric"
    
    latex += f"\\textbf{{{header_label}}} & \\textbf{{Chi-squared}} & \\textbf{{p-value}} & \\textbf{{Effect Size}} & \\textbf{{Interpretation}} \\\\\n"
    latex += "\\midrule\n"

    for result in chi2_results:
        # Handle both metric and mask_name keys
        if "mask_name" in result:
            name = result["mask_name"]
        else:
            name = result["metric"].replace("_", " ").title()
        
        chi2 = f"{result['chi2']:.4f}"
        p_value = f"{result['p_value']:.6f}"
        effect_size = f"{result['effect_size']:.4f}"
        interpretation = result["interpretation"]

        latex += f"{name} & {chi2} & {p_value} & {effect_size} & {interpretation} \\\\\n"

    latex += "\\bottomrule\n"
    latex += "\\end{tabular}\n"
    latex += "\\end{table}\n"

    return latex
