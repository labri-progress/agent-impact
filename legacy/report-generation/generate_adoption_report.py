import argparse
import os
import sys

from data_processing import load_and_clean_data, apply_all_classifications
from report_generator import generate_report

def main():
    parser = argparse.ArgumentParser(description="Generate visualizations for AI tool adoption and project maturity.")
    parser.add_argument("--input-csv", required=True, help="Path to the consolidated CSV file.")
    parser.add_argument("--output-pdf", default="generated-reports/adoption_visualizations.pdf", help="Path to the output PDF file.")
    parser.add_argument("--filter-repos", help="Comma-separated list of repository names (e.g., 'owner/repo1,owner/repo2') to filter the dataset.")
    parser.add_argument("-a", "--active-month", type=int, choices=range(1, 13), help="Filter repositories by last commit date. Only include repos with a 'lastCommit' later than the specified month in 2025 (e.g., 8 for August).")
    parser.add_argument("--include-plots", help="Optional: Comma-separated list of plot names (or partial names) to include. E.g., '1-Adoption by Maturity,2-Cumulative Adoption'")
    args = parser.parse_args()

    # Load and clean data
    df = load_and_clean_data(args.input_csv, args.filter_repos, args.active_month)
    if df.empty:
        sys.exit(0)

    # Apply all classifications
    df = apply_all_classifications(df)

    os.makedirs(os.path.dirname(args.output_pdf), exist_ok=True)
    output_pdf_path = args.output_pdf

    if args.filter_repos:
        filter_suffix = "_" + args.filter_repos.replace(',', '_').replace('/', '-')
        base, ext = os.path.splitext(output_pdf_path)
        output_pdf_path = f"{base}{filter_suffix}{ext}"
        print(f"Output PDF path modified to: {output_pdf_path}")

    if args.active_month:
        active_month_suffix = f"_active_2025_{args.active_month:02d}"
        base, ext = os.path.splitext(output_pdf_path)
        output_pdf_path = f"{base}{active_month_suffix}{ext}"
        print(f"Output PDF path modified to: {output_pdf_path}")

    generate_report(df, output_pdf_path, args.include_plots, args.filter_repos, args.active_month)

if __name__ == "__main__":
    main()
