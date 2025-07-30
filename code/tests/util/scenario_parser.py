# tests/util/scenario_parser.py
import os
import re
from typing import List, Dict, Tuple
from collections import defaultdict

from tests.util.churn_types import ChurnScenario, Commit, FileChange, ALICE, BOB

class ScenarioParser:
    """Parses scenario definition files into ChurnScenario objects."""

    def load_scenarios(self, directory_path: str) -> List[ChurnScenario]:
        """Loads all scenario files from a given directory."""
        scenarios = []
        if not os.path.isdir(directory_path):
            return []
        for filename in sorted(os.listdir(directory_path)):
            if filename.endswith(".txt"):
                file_path = os.path.join(directory_path, filename)
                try:
                    scenarios.append(self._parse_file(file_path))
                except Exception as e:
                    raise ValueError(f"Failed to parse scenario file: {file_path}") from e
        return scenarios

    def _parse_file(self, file_path: str) -> ChurnScenario:
        """Parses a single scenario file using a state machine."""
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
