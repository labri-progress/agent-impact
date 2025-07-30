# tests/util/scenario_parser.py
import os
import re
from typing import List, Dict, Tuple
from collections import defaultdict

from tests.util.churn_types import ChurnScenario, Commit, FileChange, ALICE, BOB
from tests.util.attribution_types import (
    AttributionScenario,
    Commit as AttributionCommit,
    AttributionExpectation,
)


class ScenarioParser:
    """Parses scenario definition files into ChurnScenario or AttributionScenario objects."""

    def load_scenarios(self, directory_path: str) -> List[ChurnScenario]:
        """Loads all churn scenario files from a given directory."""
        scenarios = []
        if not os.path.isdir(directory_path):
            return []
        for filename in sorted(os.listdir(directory_path)):
            if filename.endswith(".txt"):
                file_path = os.path.join(directory_path, filename)
                try:
                    scenarios.append(self._parse_file(file_path))
                except Exception as e:
                    raise ValueError(f"Failed to parse churn scenario file: {file_path}") from e
        return scenarios

    def load_attribution_scenarios(self, directory_path: str) -> List[AttributionScenario]:
        """Loads all attribution scenario files from a given directory."""
        scenarios = []
        if not os.path.isdir(directory_path):
            return []
        for filename in sorted(os.listdir(directory_path)):
            if filename.endswith(".txt"):
                file_path = os.path.join(directory_path, filename)
                try:
                    scenarios.append(self._parse_attribution_file(file_path))
                except Exception as e:
                    raise ValueError(f"Failed to parse attribution scenario file: {file_path}") from e
        return scenarios

    def _parse_attribution_file(self, file_path: str) -> AttributionScenario:
        """Parses a single attribution scenario file."""
        with open(file_path, 'r') as f:
            lines = f.readlines()

        header = {}
        history = []
        expected_metrics = defaultdict(list)
        
        state = "HEADER"
        current_commit = None
        current_file_content = []
        current_file_name = None
        current_window = None

        for line in lines:
            line = line.strip()
            if line.startswith("---") and not line.startswith("--- file:"):
                if state == "HEADER":
                    state = "COMMITS"
                elif state == "COMMITS":
                    state = "EXPECTED"
                continue

            if state == "HEADER":
                if ":" in line:
                    key, value = line.split(":", 1)
                    header[key.strip()] = value.strip()

            elif state == "COMMITS":
                commit_match = re.match(r"\[COMMIT \d+: (.*)\]", line)
                if commit_match:
                    if current_commit and current_file_name:
                        content = "\n".join(current_file_content).strip()
                        if content == "(empty)": content = ""
                        current_commit.changes.append(FileChange(current_file_name, content))
                    
                    current_file_content = []
                    current_file_name = None
                    
                    commit_meta_str = commit_match.group(1)
                    # Use a regex that can handle quoted values
                    meta = dict(re.findall(r'(\w+):\s*"?([^"|]+)"?', commit_meta_str))
                    message = commit_meta_str.split('|')[0].strip()
                    author = meta.get("author", ALICE).strip()
                    days_offset = int(meta.get("days_offset", 0))
                    category = meta.get("category", "human").strip()
                    
                    current_commit = AttributionCommit(
                        message=message,
                        days_offset=days_offset,
                        author=author,
                        category=category,
                        changes=[]
                    )
                    history.append(current_commit)
                    continue

                file_match = re.match(r"--- file: (.*) ---", line)
                if file_match:
                    if current_commit and current_file_name:
                        content = "\n".join(current_file_content).strip()
                        if content == "(empty)": content = ""
                        current_commit.changes.append(FileChange(current_file_name, content))
                    
                    current_file_name = file_match.group(1).strip()
                    current_file_content = []
                    continue
                
                if current_commit:
                    current_file_content.append(line)

            elif state == "EXPECTED":
                window_match = re.match(r"--- window: (\d+) ---", line)
                if window_match:
                    current_window = int(window_match.group(1))
                    continue
                
                if line.startswith("author:"):
                    parts = [p.strip() for p in line.split(',')]
                    data = {}
                    for part in parts:
                        key, value = part.split(':', 1)
                        key = key.strip()
                        value = value.strip()
                        if value.startswith('"') and value.endswith('"'):
                            data[key] = value[1:-1]
                        else:
                            data[key] = int(value)
                    
                    if current_window:
                        expected_metrics[current_window].append(AttributionExpectation(
                            author=data['author'],
                            category=data['category'],
                            lines_churned=data.get('lines_churned', 0),
                            lines_stable=data.get('lines_stable', 0),
                            lines_deleted=data.get('lines_deleted', 0),
                        ))

        # Capture the last file content of the last commit
        if current_commit and current_file_name:
            content = "\n".join(current_file_content).strip()
            if content == "(empty)": content = ""
            current_commit.changes.append(FileChange(current_file_name, content))

        return AttributionScenario(
            name=header.get("name", "Unnamed Scenario"),
            description=header.get("description", ""),
            history=history,
            expected_metrics=dict(expected_metrics)
        )

    def _parse_file(self, file_path: str) -> ChurnScenario:
        """Parses a single churn scenario file using a state machine."""
        with open(file_path, 'r') as f:
            lines = f.readlines()

        header = {}
        history = []
        expected_metrics = defaultdict(dict)
        
        state = "HEADER"
        current_commit = None
        current_file_content = []
        current_file_name = None

        for line in lines:
            line = line.strip()
            if line.startswith("---") and not line.startswith("--- file:"):
                if state == "HEADER":
                    state = "COMMITS"
                elif state == "COMMITS":
                    state = "EXPECTED"
                continue

            if state == "HEADER":
                if ":" in line:
                    key, value = line.split(":", 1)
                    header[key.strip()] = value.strip()

            elif state == "COMMITS":
                commit_match = re.match(r"\[COMMIT \d+: (.*)\]", line)
                if commit_match:
                    if current_commit and current_file_name:
                        content = "\n".join(current_file_content).strip()
                        if content == "(empty)": content = ""
                        current_commit.changes.append(FileChange(current_file_name, content))
                    
                    current_file_content = []
                    current_file_name = None
                    
                    commit_meta_str = commit_match.group(1)
                    meta = dict(re.findall(r"(\w+):\s*([^|]+)", commit_meta_str))
                    message = commit_meta_str.split('|')[0].strip()
                    author = meta.get("author", ALICE).strip()
                    days_offset = int(meta.get("days_offset", 0))
                    
                    current_commit = Commit(message=message, days_offset=days_offset, author=author, changes=[])
                    history.append(current_commit)
                    continue

                file_match = re.match(r"--- file: (.*) ---", line)
                if file_match:
                    if current_commit and current_file_name:
                        content = "\n".join(current_file_content).strip()
                        if content == "(empty)": content = ""
                        current_commit.changes.append(FileChange(current_file_name, content))
                    
                    current_file_name = file_match.group(1).strip()
                    current_file_content = []
                    continue
                
                if current_commit:
                    current_file_content.append(line)

            elif state == "EXPECTED":
                file_match = re.match(r"--- file: (.*) ---", line)
                if file_match:
                    current_file_name = file_match.group(1).strip()
                    continue
                
                if ":" in line:
                    window_str, metrics_str = line.split(":", 1)
                    window = int(window_str.strip())
                    metrics = eval(metrics_str.strip())
                    expected_metrics[current_file_name][window] = metrics

        # Capture the last file content of the last commit
        if current_commit and current_file_name:
            content = "\n".join(current_file_content).strip()
            if content == "(empty)": content = ""
            current_commit.changes.append(FileChange(current_file_name, content))

        return ChurnScenario(
            name=header.get("name", "Unnamed Scenario"),
            description=header.get("description", ""),
            history=history,
            expected_metrics=dict(expected_metrics)
        )
