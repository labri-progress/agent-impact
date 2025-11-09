
from reports.common import default_args, generate_visualization_report
import pandas as pd



if __name__ == "__main__":
    """Main function to find data, generate plots, and create a report."""
    parser = default_args("Analyse commit ratios")
    args = parser.parse_args()

    df = pd.read_csv(args.input)
    df = df[df['since_adoption_commits'] > 10]
    print(df.head())
