import numpy as np
# import pingouin as pg
import seaborn as sns
import pandas as pd

from scipy.stats import chisquare
import matplotlib.pyplot as plt
from statsmodels.stats.gof import chisquare_effectsize

# this data came from method 'print_adoption_by_metric' in file table_ratios.py

observed_frequency_code_lines=[605, 691, 816, 831, 1004, 1134, 1306, 1275, 1330, 1297]
expected_frequency_code_lines=[1028.9951965334853, 1028.9158660889143, 1028.836535644343, 1028.9951965334853, 1028.7572051997718, 1028.9158660889143, 1028.836535644343, 1028.9158660889143, 1028.9158660889143, 1028.9158660889143]

observed_frequency_contributors=[983, 1679, 580, 868, 878, 1035, 938, 938, 981, 1409]
expected_frequency_contributors=[1080.4156672994707, 1600.0982235186987, 584.0771403435663, 895.5690682347857, 988.0717692272075, 1121.7838280008027, 993.1534626722847, 1011.4157984905311, 999.1085721782346, 1015.3064700344183]

observed_frequency_commits=[1008, 904, 886, 842, 914, 925, 962, 1048, 1280, 1520]
expected_frequency_commits=[1037.64221499175, 1028.3605529769156, 1028.6778747552005, 1022.4107696340731, 1031.6924316489074, 1026.5359527517771, 1027.4085876420609, 1028.7572051997718, 1029.0745269780568, 1028.439883421487]

observed_frequency_total_issues=[1870, 944, 966, 841, 940, 962, 1030, 1131, 1605]
expected_frequency_total_issues=[2147.0784823204676, 1015.9056731792317, 1024.076708970069, 970.2906675507718, 1040.4981109963146, 1008.1312896112507, 1029.3918487563417, 1025.4253265277798, 1028.201892087773]

observed_frequency_total_pull_requests=[614, 756, 761, 947, 928, 939, 1014, 1061, 1232, 2037]
expected_frequency_total_pull_requests=[1048.113833675153, 1072.071627935666, 1003.2128020478342, 1018.1269256272262, 1012.0184813952413, 1026.2979614180636, 1023.5213958580703, 1029.6298400900553, 1027.5672485312032, 1028.439883421487]

observed_frequency_age_years=[2773, 1291, 1140, 814, 824, 816, 747, 657, 638, 589]
expected_frequency_age_years=[1039.1494934386035, 1053.2703125722833, 1073.9755586053757, 984.4908171290228, 1035.1829712100418, 1030.7404663140528, 1043.9093201128776, 1007.0206633872534, 1025.2666656386373, 995.9937315918518]

metrics = {
    "loc": (observed_frequency_code_lines, expected_frequency_code_lines),
    "contributors": (observed_frequency_contributors, expected_frequency_contributors),
    "commits": (observed_frequency_commits, expected_frequency_commits),
    "issues": (observed_frequency_total_issues, expected_frequency_total_issues),
    "pull_requests": (observed_frequency_total_pull_requests, expected_frequency_total_pull_requests),
    "age_years": (observed_frequency_age_years, expected_frequency_age_years)
}

def run_chi2_tests():
    for metric, (observed_data, expected_data) in metrics.items():

        observed = np.array(observed_data)
        expected = np.array(expected_data)

        chi2_stat, p_value = chisquare(observed, expected)
        std_residuals = (observed - expected) / np.sqrt(expected)
        effect_size = chisquare_effectsize(observed, expected)

        print(f"{metric}, Chi-squared Statistic: {chi2_stat:.4f}, p-value: {p_value}, Effect Size: {effect_size:.4f}, Interpretation: {effect_size_interpretation(effect_size)}")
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