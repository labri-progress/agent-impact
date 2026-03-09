# python scripts/tool_use_percent.py
# takes as input the output of scripts/count_org_repos.py, but with some manual changes for a manual grouping

import pandas as pd
import re
from pathlib import Path
import subprocess

from reports.common import merge_dataframes_by_github_url, default_args, filter_df, find_and_select_report

# === Input file paths ===
orgs_file = "../config/patterns/top-orgs.csv"         # CSV with org names (no header)
repos_file = "../data/projects-29-08.csv"                # CSV with column 'github_url'
adoption_file = "../temp/october-31/analysis_report_129698.csv"
groups_file = "../data/org_repo_counts.csv"     # Output CSV
output_file = "../temp/org_adoption.csv"



parser = default_args("Generates decile-based adoption statistics ")
parser.add_argument("--metric-file", default="../data/projects-29-08.csv", help="Path where project metrics are, if needed")
args = parser.parse_args()
adoption_file = find_and_select_report(Path(args.input))



# === Read input files ===
groups_df = pd.read_csv(groups_file)
repos_df = merge_dataframes_by_github_url(repos_file, adoption_file)
repos_df = filter_df(repos_df, args, "github_url")


# === Clean up ===
repos_df['tool_use'] = repos_df['tool_use'] | repos_df['ignored_tools']
repos_df["tool_use"] = repos_df["tool_use"].astype(str).str.upper().eq("TRUE")
groups_df = groups_df.dropna(subset=["group"])  # drop orgs with no group

# === Build group mapping: group -> list of orgs ===
group_to_orgs = (
    groups_df.groupby("group")["organization"]
    .apply(list)
    .to_dict()
)

# === Function to check if URL belongs to an org ===
def url_matches_org(url, org):
    pattern = fr"github\.com/{re.escape(org)}(/|$)"
    return re.search(pattern, url, re.IGNORECASE) is not None

# === Compute tool_use percentage for each group ===
results = []
for group, orgs in group_to_orgs.items():
    # Find repos matching any org in this group
    mask = repos_df["github_url"].apply(
        lambda url: any(url_matches_org(url, org) for org in orgs)
    )
    group_repos = repos_df[mask]

    if len(group_repos) == 0:
        continue

    tool_use_pct = group_repos["tool_use"].mean() * 100
    repo_count = len(group_repos)
    results.append({
        "group": group,
        "tool_use_percentage": round(tool_use_pct, 2),
        "repo_count": repo_count
    })
# === Save results ===
result_df = pd.DataFrame(results).sort_values(by="repo_count", ascending=False)
result_df.to_csv(output_file, index=False)

print(f"✅ Done! Results saved to {output_file}")

# === Compute macro and micro averages ===
result_df = result_df.head(30)
macro_avg = result_df["tool_use_percentage"].mean()
micro_avg = (result_df["tool_use_percentage"] * result_df["repo_count"]).sum() / result_df["repo_count"].sum()

# === Print numeric summary ===
print("\n=== Summary of tool_use adoption ===")
print(f"Macro average (unweighted): {macro_avg:.2f}%")
print(f"Micro average (weighted by repo count): {micro_avg:.2f}%")

# === Define LaTeX commands for inclusion in paper ===
latex_macros = f"""
% ==========================================
% LaTeX command definitions for averages
% ==========================================
\\newcommand{{\\TopTwentyMacroToolUse}}{{{macro_avg:.2f}\\%}}
\\newcommand{{\\TopTwentyMicroToolUse}}{{{micro_avg:.2f}\\%}}
"""

print(latex_macros)

# === Define per-group LaTeX commands ===
latex_cmds = ["% ==========================================",
              "% LaTeX command definitions per group",
              "% =========================================="]

for _, row in result_df.iterrows():
    group = row["group"]
    pct = row["tool_use_percentage"]
    repos = int(row["repo_count"])
    # Create safe command names (letters only, no dashes or numbers)
    safe_group = ''.join(ch for ch in group.title() if ch.isalnum())
    latex_cmds.append(f"\\newcommand{{\\{safe_group}ToolUse}}{{{pct:.2f}\\%}}")
    latex_cmds.append(f"\\newcommand{{\\{safe_group}RepoCount}}{{{repos}}}")

latex_cmd_block = "\n".join(latex_cmds)
print(latex_cmd_block)
# === Generate compact two-column LaTeX table using macros ===
latex_df = result_df.sort_values(by="repo_count", ascending=False).reset_index(drop=True)

# Capitalize group names
latex_df["GroupName"] = latex_df["group"].str.title()

# Build the LaTeX-safe command names
latex_df["MacroName"] = latex_df["group"].apply(lambda g: ''.join(ch for ch in g.title() if ch.isalnum()))

# Create references to LaTeX macros
latex_df["ToolUseCmd"] = latex_df["MacroName"].apply(lambda x: f"\\{x}ToolUse")
latex_df["RepoCountCmd"] = latex_df["MacroName"].apply(lambda x: f"\\{x}RepoCount")

# Split into two halves
mid = (len(latex_df) + 1) // 2
left = latex_df.iloc[:mid].reset_index(drop=True)
right = latex_df.iloc[mid:].reset_index(drop=True)

# Pad right side if needed
while len(right) < len(left):
    right.loc[len(right)] = [None] * len(right.columns)

# Combine into one table with duplicate column sets
combined = pd.DataFrame({
    "Group_1": left["GroupName"],
    "ToolUse_1": left["ToolUseCmd"],
    "Repos_1": left["RepoCountCmd"],
    "Group_2": right["GroupName"],
    "ToolUse_2": right["ToolUseCmd"],
    "Repos_2": right["RepoCountCmd"]
})

# Convert to LaTeX table
latex_table = combined.to_latex(
    index=False,
    escape=False,
    column_format="lrlrlr",
    caption="Tool use percentage by group (two-column layout, using LaTeX macros)",
    label="tab:tool_use_by_group_twocol"
)

print("\n=== LaTeX table (two-column layout, capitalized, macro-based) ===")
print(latex_table)


# Optionally save to file
output_path = Path(f'organization_adoption.tex')
with open(output_path, 'w') as f:
        f.write("% Generated by reports/top_organizations.py\n")
        f.write(latex_macros)
        f.write("\n\n")
        f.write(latex_cmd_block)
        f.write("\n\n %====== \n\n")
        f.write(latex_table)
print(f"\n\nLaTeX table saved to {output_path}")
subprocess.run(f"cat organization_adoption.tex | pbcopy", shell=True, check=True)
print("\n\n ready to paste!")
