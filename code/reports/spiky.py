import pandas as pd
import numpy as np
from typing import Dict, List, Optional

def detect_spiky_activity(df: pd.DataFrame,
                          threshold: float = 0.9,
                          min_active_months: int = 2,
                          min_spiky_metrics: int = 1,
                          min_months_threshold: int = 2,
                          metrics: Optional[List[str]] = None) -> Dict:
    """
    Detect if activity is dominated by the top months (spiky pattern).

    Parameters:
    -----------
    df : pd.DataFrame
        DataFrame with activity data
    threshold : float
        Minimum ratio for the top months to be considered dominant (default: 0.5 = 50%)
    min_active_months : int
        Minimum number of months with activity to consider (default: 2)
    min_spiky_metrics : int
        Minimum number of metrics that must exceed the threshold to consider spiky (default: 2)
    min_months_threshold : int
        Number of top months to consider for dominance (default: 2)
    metrics : List[str], optional
        List of column names to check for spikiness
        (default: ['commits', 'commit_ratio'])

    Returns:
    --------
    dict : Contains is_spiky, dominant_month, metrics, and details
    """

    # Default metrics if none provided
    if metrics is None:
        metrics = ['commits', 'commit_ratio'] #, 'added_lines', 'deleted_lines', 'files']

    # Validate that all metrics exist in the dataframe
    missing_metrics = [m for m in metrics if m not in df.columns]
    if missing_metrics:
        raise ValueError(f"Metrics not found in dataframe: {missing_metrics}")

    # Filter out months with no activity (using first metric as indicator)
    active_df = df[df[metrics[0]] > 0].copy()

    # Need at least min_active_months to detect spikiness
    if len(active_df) < min_active_months:
        return {
            'is_spiky': False,
            'reason': f'Insufficient active months ({len(active_df)} < {min_active_months})',
            'active_months': len(active_df)
        }

    # Calculate totals and ratios for each metric
    metric_ratios = {}
    metric_details = {}

    for metric in metrics:
        total = active_df[metric].sum()
        if total > 0:
            # Sort by metric descending and sum top min_months_threshold months
            sorted_values = active_df[metric].sort_values(ascending=False)
            top_sum = sorted_values.head(min_months_threshold).sum()
            ratio = top_sum / total
            metric_ratios[metric] = ratio
            metric_details[metric] = f"{top_sum}/{total} ({ratio:.1%})"
        else:
            metric_ratios[metric] = 0
            metric_details[metric] = "0/0 (N/A)"

    # Count how many metrics exceed the threshold
    spiky_metrics = {k: v for k, v in metric_ratios.items() if v >= threshold}

    # Consider it spiky if at least min_spiky_metrics show dominance
    is_spiky = len(spiky_metrics) >= min_spiky_metrics

    # Find the dominant month (the one with most of the first metric)
    dominant_idx = active_df[metrics[0]].idxmax()
    dominant_month = active_df.loc[dominant_idx]

    result = {
        'is_spiky': is_spiky,
        'active_months': len(active_df),
        'dominant_month_start': dominant_month['period_start'],
        'dominant_month_end': dominant_month.get('period_end'),
        'metrics': metric_ratios,
        'spiky_metrics': spiky_metrics,
        'threshold': threshold,
        'min_spiky_metrics': min_spiky_metrics,
        'min_months_threshold': min_months_threshold,
        'details': metric_details
    }

    return result


def analyze_spikiness(df: pd.DataFrame,
                      threshold: float = 0.5,
                      min_spiky_metrics: int = 2,
                      min_months_threshold: int = 2,
                      metrics: Optional[List[str]] = None) -> None:
    """
    Analyze and print spikiness results for a dataframe.

    Parameters:
    -----------
    df : pd.DataFrame
        DataFrame to analyze
    threshold : float
        Threshold for considering the top months dominant (default: 0.5)
    min_spiky_metrics : int
        Minimum number of metrics that must exceed the threshold to consider spiky (default: 2)
    min_months_threshold : int
        Number of top months to consider for dominance (default: 2)
    metrics : List[str], optional
        List of column names to check for spikiness
    """
    result = detect_spiky_activity(df, threshold=threshold, min_spiky_metrics=min_spiky_metrics, min_months_threshold=min_months_threshold, metrics=metrics)

    print("=" * 60)
    print("SPIKY ACTIVITY DETECTION RESULTS")
    print("=" * 60)

    if result['is_spiky']:
        print(f"✓ SPIKY PATTERN DETECTED")
        print(f"\nActive months: {result['active_months']}")
        print(f"Dominant month: {result['dominant_month_start']} to {result['dominant_month_end']}")
        print(f"\nMetrics where top {min_months_threshold} months exceed {threshold:.0%} threshold ({min_spiky_metrics} required for spiky):")
        for metric, ratio in result['spiky_metrics'].items():
            print(f"  • {metric}: {ratio:.1%}")
        print(f"\nDetailed breakdown:")
        for metric, detail in result['details'].items():
            print(f"  • {metric}: {detail}")
    else:
        print(f"✗ NO SPIKY PATTERN")
        print(f"Reason: {result.get('reason', 'Activity is distributed across months')}")
        if 'metrics' in result:
            print(f"\nMetric ratios:")
            for metric, ratio in result['metrics'].items():
                print(f"  • {metric}: {ratio:.1%}")

    print("=" * 60)


# Example usage:
if __name__ == "__main__":
    # Example with your data
    data = {
        'name': ['monthly'] * 10,
        'type': ['overall'] * 10,
        'period_start': [
            '2025-01-01T00:00:00+00:00', '2025-02-01T00:00:00+00:00',
            '2025-03-01T00:00:00+00:00', '2025-04-01T00:00:00+00:00',
            '2025-05-01T00:00:00+00:00', '2025-06-01T00:00:00+00:00',
            '2025-07-01T00:00:00+00:00', '2025-08-01T00:00:00+00:00',
            '2025-09-01T00:00:00+00:00', '2025-10-01T00:00:00+00:00'
        ],
        'commits': [0, 0, 0, 0, 0, 0, 48, 0, 1, 1],
        'added_lines': [0, 0, 0, 0, 0, 0, 2688, 0, 183, 22],
        'deleted_lines': [0, 0, 0, 0, 0, 0, 2200, 0, 120, 11],
        'files': [0, 0, 0, 0, 0, 0, 61, 0, 2, 4]
    }

    df = pd.DataFrame(data)

    # Analyze with default threshold (50%)
    analyze_spikiness(df)

    # Or just get the result dictionary
    result = detect_spiky_activity(df, threshold=0.5, min_spiky_metrics=2, min_months_threshold=2)
    print(f"\nIs spiky? {result['is_spiky']}")
