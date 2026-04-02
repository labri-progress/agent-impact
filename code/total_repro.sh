
#! /bin/bash

#export ADOP="$1"
export ADOP="../temp/new_adopters/"
export OUT="$1/report"
export PY="uv run python"
export METRICS="../data/projects-aug-25-feb-26.csv"

mkdir -p "$OUT"
mkdir -p "$OUT/rq1"
mkdir -p "$OUT/rq2"

# table 1, overall adoption
#$PY reports/basic_stats.py $ADOP --exclude dotfiles

# table 2, file level adoption and commit level adoption
#$PY reports/tool_metrics_table_spark.py $ADOP --exclude dotfiles

# figure 3, correlation between adoption metrics
#$PY reports/tool_metrics_report.py $ADOP --exclude dotfiles

# table 3 file adoption stats vs project-level metrics, and effect sizes
#$PY reports/table_ratios.py --exclude dotfiles $ADOP --metric-file $METRICS
#$PY reports/table_ratios.py --exclude dotfiles $ADOP --metric-file $METRICS --no-one-year
#$PY reports/table_ratios.py --exclude dotfiles $ADOP --metric-file $METRICS --no-two-year

# table 4, commit adoption by project categories
#$PY reports/commit_ratio_spark.py --exclude dotfiles $ADOP --metric-file $METRICS

# top 20 organizations
#$PY reports/top_organizations.py --exclude dotfiles $ADOP --metric-file $METRICS

# Figure 4, topic adoption
# change topic threshold as needed
# change language threshold as needed
#$PY reports/repo_properties_report.py --exclude dotfiles $ADOP --metric-file $METRICS --topic-threshold 100 --lang-threshold 50

# Programming languages and figures with commit ratio
# $PY reports/consolidate_metrics.py --exclude dotfiles $ADOP --metric-file $METRICS

# $PY reports/ratio_pl_report.py --exclude dotfiles $ADOP 
#--input-file consolidated_metrics_pl.csv

# not used
# $PY reports/ratio_category_report.py --exclude dotfiles $ADOP 
#../data/consolidated_data_main.csv

# Evolution figures are all in this script (thank god...)
# $PY reports/rq2-timeline-latex.py --exclude dotfiles $ADOP

# Commit size figures
# $PY reports/commit_sizes.py --exclude dotfiles --no-cache $ADOP

# generate final report
$PY reports/full_report.py $ADOP

# extra visualizations
#uv run python reports/commit_ratio_report.py ../temp/new_adopters/ --exclude dotfiles
#uv run python reports/sankey.py ../temp/new_adopters/
