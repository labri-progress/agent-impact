import pandas as pd
import argparse

def extract_github_urls(input_file, output_file):
    """
    Extract full GitHub URLs from filtered repository data and save as CSV.
    """
    
    # Read the filtered CSV file
    print(f"Reading {input_file}...")
    df = pd.read_csv(input_file)
    
    print(f"Found {len(df)} repositories in the input file")
    
    # Extract repository names and create full GitHub URLs
    # The 'name' field contains format like "owner/repo-name"
    github_urls = []
    
    for idx, row in df.iterrows():
        repo_name = row['name']
        # Create full GitHub URL
        github_url = f"https://github.com/{repo_name}"
        github_urls.append(github_url)
    
    # Create a new DataFrame with just the URLs
    urls_df = pd.DataFrame({'github_url': github_urls})
    
    # Save to CSV
    urls_df.to_csv(output_file, index=False)
    
    print(f"Extracted {len(github_urls)} GitHub URLs")
    print(f"URLs saved to {output_file}")
    
    # Display first few URLs as preview
    print(f"\nFirst 10 URLs:")
    for i, url in enumerate(github_urls[:10]):
        print(f"  {i+1}. {url}")
    
    if len(github_urls) > 10:
        print(f"  ... and {len(github_urls) - 10} more")

if __name__ == "__main__":
    # Set up command line argument parsing
    parser = argparse.ArgumentParser(description='Extract GitHub URLs from filtered repository CSV')
    parser.add_argument('input_file', help='Input CSV file (output from the filter script)')
    parser.add_argument('-o', '--output', default='github_urls.csv', 
                        help='Output CSV file path (default: github_urls.csv)')
    
    args = parser.parse_args()
    
    try:
        extract_github_urls(args.input_file, args.output)
    except FileNotFoundError:
        print(f"Error: Could not find file '{args.input_file}'")
        print("Please make sure the file exists and provide the correct file path.")
        print("This script expects the output CSV from the repository filter script.")
    except Exception as e:
        print(f"An error occurred: {e}")
        import traceback
        traceback.print_exc()
