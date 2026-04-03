# agent-impact
Empirical study on the adoption and usage of software engineering agents in Github

- code contains the code and its configuration; see GEMINI.md there for an overview
- data contains projects lists to kick start the analysis
- config contains the patterns we look for, your github tokens, the github yaml linguist stuff
- legacy contains old visualization scripts, possibly some things to reuse
- a temp directory is generated with all the data generated

## Dependencies

(PyPI / pip package names)

- pandas
- pyyaml
- requests
- seaborn
- tqdm
- upsetplot

## How to run the data gathering

- add one or more github tokens in config/tokens.ini, following config/tokens.ini.template

### Quick Start: Using `full_reproduction.sh`

The recommended way to run the full pipeline (analysis + reports):

```bash
cd code
./full_reproduction.sh ../data/projects.csv ../temp/my_experiment
```

This runs both `run.py` (data gathering) and `run_analysis.sh` (report generation) in sequence.

Options:
```bash
./full_reproduction.sh ../data/projects.csv ../temp/my_experiment --num-workers 24 --analysis-date 2024-08-01
```

### Manual Run: Using `run.py` directly

- in the code directory, run the following for a small test (20 projects, a couple of minutes):
```
python run.py ../data/claude-test.csv ../data/claude-test.csv git-test
```
- the first argument is the list of projects to analyze; the second is the list of projects to sample; the third is the name of the directory in ../temp

- to run on all the data (overnight, maybe start early, ~300 GBs):
```
python run.py ../data/projects-29-08.csv ../data/non_adopters_10k.csv <dir_name>
```

- or for full analysis of all projects (no sampling):
```
python run.py ../data/projects.csv <dir_name> --analyze-all
```
- this generates a lot of data:
	- an overall analysis report with the main petrics
	- metrics about the pull requests gathered for each project
	- most important commit ratios computed

- in addition each project has data in its directory, which is found in a subdirectory
	- tool_only_adopters 
	- commit_only_adopters
	- tool_commit_adopters
	- non_adopters

- in each proejct directory, you will have:
	- file lists
	- file matching a file heuristic checked out
	- pull request data
	- commit data
	- commit statistics
	- computed metrics and commit ratios


