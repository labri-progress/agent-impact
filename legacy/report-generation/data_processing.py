import pandas as pd
import argparse
import re
import json
import numpy as np

# --- Classification functions (moved from analysis/consolidate_and_classify_data.py) ---

#!!!! this is hard-coded but ok for now???
end_date = pd.to_datetime('2025-08-31', utc=True)
study_start_date = pd.to_datetime('2024-08-31', utc=True)

def get_file_adoption_level(files_count, files_lines, files_mods) -> tuple[str, str]:
    """
    Classifies adoption based purely on file-based evidence.
    """
    if files_count == 0:
        return ("F0", "No Configuration")
    if files_mods >= 5:
        return ("F4", "Highly Managed Config")
    if files_mods > 0:
        return ("F3", "Managed Config")
    if files_count == 1 and files_lines < 10:
        return ("F1", "Superficial Config")
    return ("F2", "Static Config")

def get_commit_adoption_level(ai_commits, ai_ratio, start_date, prefix='C', name_suffix='') -> tuple[str, str]:
    """
    Generic commit-based classification logic with time-normalized thresholds.
    """
    if pd.isna(ai_commits) or ai_commits == 0:
        return (f"{prefix}0", f"No{name_suffix} Commits")
    try:
        start_dt = pd.to_datetime(start_date, utc=True)
    except (ValueError, TypeError):
        start_dt = study_start_date
    period_months = (end_date - start_dt).days / 30.44
    PERVASIVE_MIN_RATE = 5
    CONSISTENT_MIN_RATE = 2
    pervasive_dynamic_threshold = PERVASIVE_MIN_RATE * period_months
    consistent_dynamic_threshold = CONSISTENT_MIN_RATE * period_months
    if ai_ratio >= 0.20 and ai_commits >= pervasive_dynamic_threshold:
        return (f"{prefix}4", f"Pervasive{name_suffix} Use")
    if ai_ratio >= 0.05 and ai_commits >= consistent_dynamic_threshold:
        return (f"{prefix}3", f"Consistent{name_suffix} Use")
    if ai_ratio >= 0.01 or ai_commits >= 5:
        return (f"{prefix}2", f"Limited{name_suffix} Use")
    return (f"{prefix}1", f"Experimental{name_suffix}")

def get_post_adoption_level(ai_commit_count_since_adoption, ai_commit_ratio_since_adoption, start_date):
    return get_commit_adoption_level(ai_commit_count_since_adoption, ai_commit_ratio_since_adoption, start_date, prefix='P', name_suffix=' Post-Adoption')

def get_recent_adoption_level(ai_commit_count_recent, ai_commit_ratio_recent, start_date):
    return get_commit_adoption_level(ai_commit_count_recent, ai_commit_ratio_recent, start_date, prefix='R', name_suffix=' Recent')

def classify_repository(age_years, contributors, commits, total_issues, total_pull_requests, code_lines):
    """
    Classify repository maturity based on the six-level system with Rising Star.
    """
    if age_years < 2:
        rising_star_criteria = 0
        github_engagement = total_issues + total_pull_requests
        if contributors >= 20: rising_star_criteria += 1
        if commits >= 800: rising_star_criteria += 1
        if code_lines >= 50000: rising_star_criteria += 1
        if github_engagement >= 200: rising_star_criteria += 1
        if rising_star_criteria >= 3:
            return "Rising Star", 1.5
    if age_years < 1: max_level_idx = 0
    elif age_years < 3: max_level_idx = 2
    elif age_years < 7: max_level_idx = 3
    elif age_years < 10: max_level_idx = 4
    else: max_level_idx = 5
    levels = [
        {"name": "Experimental", "age": 0, "contributors": 0, "commits": 0, "code_lines": 0, "issues_bonus": 20, "pr_bonus": 50},
        {"name": "Rising Star", "age": 0, "contributors": 0, "commits": 0, "code_lines": 0, "issues_bonus": 0, "pr_bonus": 0},
        {"name": "Developing", "age": 1, "contributors": 5, "commits": 200, "code_lines": 5000, "issues_bonus": 100, "pr_bonus": 200},
        {"name": "Established", "age": 3, "contributors": 15, "commits": 800, "code_lines": 25000, "issues_bonus": 800, "pr_bonus": 600},
        {"name": "Mature", "age": 7, "contributors": 50, "commits": 3000, "code_lines": 75000, "issues_bonus": 800, "pr_bonus": 600},
        {"name": "Veteran", "age": 10, "contributors": 150, "commits": 5000, "code_lines": 100000, "issues_bonus": 1500, "pr_bonus": 1000}
    ]
    base_level_idx = 0
    for i in [5, 4, 3, 2, 0]:
        level = levels[i]
        if i > max_level_idx: continue
        if (age_years >= level["age"] and contributors >= level["contributors"] and commits >= level["commits"] and code_lines >= level["code_lines"]):
            base_level_idx = i
            break
    bonus_boost = 0.0
    current_level = levels[base_level_idx]
    if total_issues >= current_level["issues_bonus"]:
        bonus_boost += 0.2
    if total_pull_requests >= current_level["pr_bonus"]:
        bonus_boost += 0.2
    final_numerical_level = base_level_idx + bonus_boost
    final_level_idx = min(int(final_numerical_level), max_level_idx)
    return levels[final_level_idx]["name"], round(final_numerical_level, 1)

def apply_all_classifications(df: pd.DataFrame) -> pd.DataFrame:
    """
    Applies all classification functions to the DataFrame and returns it.
    """
    # File Adoption Level
    def apply_file_adoption(row):
        required_cols = ['matched_files_count', 'matched_files_lines', 'matched_files_mods']
        if any(pd.isna(row.get(c)) for c in required_cols):
            return None, None
        return get_file_adoption_level(row['matched_files_count'], row['matched_files_lines'], row['matched_files_mods'])
    df[['file_adoption_level', 'file_adoption_level_name']] = df.apply(lambda r: pd.Series(apply_file_adoption(r)), axis=1)

    # Post-Adoption Level
    def apply_post_adoption(row):
        required_cols = ['ai_commit_count_since_adoption', 'ai_commit_ratio_since_adoption', 'unified_adoption_date']
        if any(pd.isna(row.get(c)) for c in required_cols):
            return None, None
        return get_post_adoption_level(row['ai_commit_count_since_adoption'], row['ai_commit_ratio_since_adoption'], row['unified_adoption_date'])
    df[['post_adoption_level', 'post_adoption_level_name']] = df.apply(lambda r: pd.Series(apply_post_adoption(r)), axis=1)

    # Recent Adoption Level
    def apply_recent_adoption(row):
        required_cols = ['ai_commit_count_recent', 'ai_commit_ratio_recent', 'recent_period_start_date']
        if any(pd.isna(row.get(c)) for c in required_cols):
            return None, None
        return get_recent_adoption_level(row['ai_commit_count_recent'], row['ai_commit_ratio_recent'], row['recent_period_start_date'])
    df[['recent_adoption_level', 'recent_adoption_level_name']] = df.apply(lambda r: pd.Series(apply_recent_adoption(r)), axis=1)

    # Repository Maturity Classification
    def apply_repo_maturity(row):
        required_cols = ['age_years', 'contributors', 'commits', 'total_issues', 'total_pull_requests', 'code_lines']
        if any(pd.isna(row.get(c)) for c in required_cols):
            return None, None
        return classify_repository(row['age_years'], row['contributors'], row['commits'], row['total_issues'], row['total_pull_requests'], row['code_lines'])
    df[['repository_maturity_level', 'repository_maturity_numerical_level']] = df.apply(lambda r: pd.Series(apply_repo_maturity(r)), axis=1)

    # Helper to convert adoption level codes (e.g., 'F0', 'P1') to numerical values (0, 1)
    def get_numerical_level(level_code):
        if pd.isna(level_code):
            return None
        try:
            # Extract the numerical part from codes like 'F0', 'P1'
            return int(level_code[1])
        except (ValueError, IndexError):
            return None

    df['file_adoption_numerical_level'] = df['file_adoption_level'].apply(get_numerical_level)
    df['post_adoption_numerical_level'] = df['post_adoption_level'].apply(get_numerical_level)

    # Calculate estimated_numerical_intensity
    df['estimated_numerical_intensity'] = df['file_adoption_numerical_level'].fillna(0) + df['post_adoption_numerical_level'].fillna(0)

    return df

# --- Data Processing Functions ---

def load_and_clean_data(csv_path: str, filter_repos: str = None, active_month: int = None) -> pd.DataFrame:
    """
    Loads a CSV file, performs initial data cleaning, and applies optional filtering.
    """
    try:
        df = pd.read_csv(csv_path)
    except FileNotFoundError:
        print(f"Error: Input file not found at {csv_path}")
        return pd.DataFrame()

    # Data cleaning and preparation
    if 'uses_any_tool' in df.columns:
        df['uses_any_tool'] = df['uses_any_tool'].fillna(False).astype(bool)

    # Apply repository filtering if specified
    if filter_repos:
        filter_terms = [term.strip().lower() for term in filter_repos.split(',')]
        if 'github_url' in df.columns:
            df['repo_path'] = df['github_url'].str.replace('https://github.com/', '', regex=False).str.lower()
            df = df[df['repo_path'].apply(lambda x: any(term in x for term in filter_terms))]
            print(f"Filtered dataset to {len(df)} repositories based on --filter-repos: {filter_repos}")
        else:
            print("Warning: 'github_url' column not found for repository filtering.")
        
        if df.empty:
            print("Warning: No repositories left after filtering.")
            return pd.DataFrame()

    # Apply active month filtering if specified
    if active_month:
        if 'lastCommit' in df.columns:
            df['lastCommit'] = pd.to_datetime(df['lastCommit'])
            filter_date = pd.Timestamp(year=2025, month=active_month, day=1)
            df = df[df['lastCommit'] >= filter_date]
            print(f"Filtered dataset to {len(df)} repositories based on --active-month: {active_month} (2025)")
        else:
            print("Warning: 'lastCommit' column not found. Skipping active month filtering.")
        
        if df.empty:
            print("Warning: No repositories left after active month filtering.")
            return pd.DataFrame()
            
    return df

def coalesce_columns(df: pd.DataFrame, columns_to_coalesce: list[str]) -> pd.DataFrame:
    """
    Coalesces duplicated columns (e.g., 'col', 'col_1', 'col_merged') into a single column.
    """
    for base_col in columns_to_coalesce:
        # Find all variants of the base column (e.g., 'contributors', 'contributors_1', 'contributors_merged')
        variants = [c for c in df.columns if re.fullmatch(f"{re.escape(base_col)}(_[0-9]+|_merged)?", c)]

        if len(variants) > 1:
            print(f"Coalescing column '{base_col}' from variants: {variants}")
            coalesced_series = df[variants[0]].copy()
            for i in range(1, len(variants)):
                coalesced_series.fillna(df[variants[i]], inplace=True)
            df.drop(columns=variants, inplace=True)
            df[base_col] = coalesced_series
    return df

def find_columns_by_prefix(df: pd.DataFrame, prefix: str) -> list[str]:
    """
    Finds and returns a list of column names that start with the given prefix.
    """
    return [col for col in df.columns if col.startswith(prefix)]

def get_significant_languages(row, min_percentage_threshold=0.05):
    """Helper to extract significant languages from a JSON string of languages."""
    try:
        if pd.isna(row['languages']): return []
        languages_dict = json.loads(row['languages'])
        if not isinstance(languages_dict, dict): return []
    except (json.JSONDecodeError, TypeError):
        return []

    total_size = sum(languages_dict.values())
    if total_size == 0: return []
    return [lang for lang, size in languages_dict.items() if size / total_size >= min_percentage_threshold]

def get_all_languages_from_df(df: pd.DataFrame) -> set[str]:
    """Extracts all unique languages from the 'languages' column in a DataFrame."""
    all_languages = set()
    for _, row in df.dropna(subset=['languages']).iterrows():
        try:
            languages_dict = json.loads(row['languages'])
            if isinstance(languages_dict, dict):
                for lang in languages_dict.keys():
                    all_languages.add(lang.lower())
        except (json.JSONDecodeError, TypeError):
            continue
    return all_languages
