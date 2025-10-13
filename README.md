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
- in the code directory, run the following for a small test (20 projects, a couple of minutes)
```
python run.py ../data/claude-test.csv ../data/claude-test.csv git-test
```
- the first argument is the list of projects to analyze; the second is the list of projects to sample; the third is the name of the directory in ../temp
- to run on all the data, run (overnight, maybe start early, and you'll need ~300 GBs :-) ):
```
python run.py ../data/projects-29-08.csv ../data/non_adopters_10k.csv <dir_name>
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

## How to run the visalizations

- once some data is generated (some visualizations may not work if the data is very small)
- for the adoption overview:
```
python reports/viz_ratio.py ../temp/<dir_name>/analyzis_report_<N>.csv
```

- for the timeline report:
```
python reports/timeline.py ../temp/<dir_name>
```
- this shows how to get data from all the project subdirectories in a single dataframe for analysis

- for the velocity report:

```
python reports/velocity.py ../temp/<dir_name>
```

- for the sankey/adoption evolution report:

```
python reports/sankey.py ../temp/<dir_name>
```
