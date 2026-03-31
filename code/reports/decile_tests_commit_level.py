import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# import pingouin as pg
import seaborn as sns
from scipy.stats import chisquare
from statsmodels.stats.gof import chisquare_effectsize

# this data came from file commit_ratio_spark.py

# all_files = [2515, 719, 1552, 1582, 1228]
# all_files_with_commits = [719, 1552, 1582, 1228]
# file_level = [607, 1327, 1378, 1138]
# files_ignored_only = [112, 225, 204, 90]
# commits_only = [160, 396, 348, 131]

# updated from february
all_files = [3215, 1102, 2712, 2886, 2112]
all_files_with_commits = [0, 1102, 2712, 2886, 2112]
file_level = [0, 946, 2354, 2552, 1950]
files_ignored_only = [0, 156, 358, 334, 162]
commits_only = [0, 1300, 3562, 3337, 1441]


metrics = {
    "all_files": all_files,
    "all_files_with_commits": all_files_with_commits,
    "file_level": file_level,
    "files_ignored_only": files_ignored_only,
    "commits_only": commits_only,
}


def run_chi2_tests():
    for metric, observed_data in metrics.items():
        observed = np.array(observed_data)
        expected = np.full_like(observed, observed.sum() / len(observed), dtype=float)

        chi2_stat, p_value = chisquare(observed, expected)
        std_residuals = (observed - expected) / np.sqrt(expected)
        effect_size = chisquare_effectsize(observed, expected)

        print(
            f"{metric}, Chi-squared Statistic: {chi2_stat:.4f}, p-value: {p_value}, Effect Size: {effect_size:.4f}, Interpretation: {effect_size_interpretation(effect_size)}"
        )
        # print("Standardized residuals:", np.round(std_residuals, 2))


def effect_size_interpretation(effect_size):
    if effect_size < 0.1:
        return "Negligible"
    elif effect_size < 0.3:
        return "Small"
    elif effect_size < 0.5:
        return "Medium"
    else:
        return "Large"


run_chi2_tests()
