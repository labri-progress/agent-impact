# tests/util/scenario_parser.py
import os
import re
from typing import List, Tuple
import yaml

from tests.util.scenario_types import (
    TestScenario,
    CommitSpec,
    FileState,
    Expectation,
    ALICE
)


class ScenarioParser:
    """
    Parses scenario definition files that follow the new, unified format into
    TestScenario objects.
    """

    def load_scenarios(self, directory_path: str) -> Tuple[List[TestScenario], List[str]]:
        """
        Loads all valid scenario files from a directory and returns them along
        with sanitized, pytest-ready IDs.
        """
        scenarios = []
        scenario_ids = []
        if not os.path.isdir(directory_path):
            return [], []
            
        for filename in sorted(os.listdir(directory_path)):
            if filename.endswith(".txt"):
                file_path = os.path.join(directory_path, filename)
                try:
                    with open(file_path, 'r') as f:
                        content = f.read()
                        if content.strip().startswith("# --- HEADER ---"):
                            scenario = self._parse_scenario_file(content, file_path)
                            scenarios.append(scenario)
                            # Sanitize the scenario name to create a valid pytest ID
                            sanitized_id = re.sub(r'[^a-zA-Z0-9_-]', '_', scenario.name.lower())
                            scenario_ids.append(sanitized_id)
                except Exception as e:
                    raise ValueError(
                        f"Failed to parse scenario file: {file_path}") from e
        return scenarios, scenario_ids

    def _parse_scenario_file(self, content: str, file_path: str) -> TestScenario:
        """Parses a single scenario file's content."""
        try:
            header_part, rest = content.split('# --- COMMIT 1 ---', 1)
            rest = '# --- COMMIT 1 ---' + rest
        except ValueError:
            raise ValueError(f"Scenario file {file_path} must contain '# --- COMMIT 1 ---'")

        name_match = re.search(r"name:\s*(.*)", header_part)
        desc_match = re.search(r"description:\s*(.*)", header_part)
        name = name_match.group(1).strip() if name_match else "Unnamed Scenario"
        description = desc_match.group(1).strip() if desc_match else ""

        try:
            commits_part, expectations_part = re.split(r'# --- EXPECTATIONS ---', rest, 1)
        except ValueError:
            raise ValueError(f"Scenario file {file_path} must contain '# --- EXPECTATIONS ---'")

        commit_sections = re.split(r'# --- COMMIT \d+ ---', commits_part)
        history = [self._parse_commit_section(s.strip()) for s in commit_sections if s.strip()]

        raw_expectations = yaml.safe_load(expectations_part.strip())
        expectations = []
        if raw_expectations:
            for raw_exp in raw_expectations:
                exp_type = raw_exp.pop('type')
                expectations.append(Expectation(type=exp_type, data=raw_exp))
        
        if not history:
            raise ValueError("Scenario file must contain at least one commit.")
        if not expectations:
            raise ValueError("Scenario file must contain at least one expectation.")

        return TestScenario(name=name, description=description, history=history, expectations=expectations)

    def _parse_commit_section(self, content: str) -> CommitSpec:
        """Parses a commit section to extract its metadata and file changes."""
        parts = re.split(r'--- file: (.*) ---', content)
        meta_block = parts[0]

        message = re.search(r"message:\s*(.*)", meta_block).group(1).strip()
        author_match = re.search(r"author:\s*(.*)", meta_block)
        author = author_match.group(1).strip() if author_match else ALICE
        
        days_offset = int(re.search(r"days_offset:\s*([+-]?\d+)", meta_block).group(1))
        
        metadata = {}
        metadata_match = re.search(r"metadata:\s*\n((?:\s+.*:.*\n?)+)", meta_block, re.MULTILINE)
        if metadata_match:
            metadata_yaml = metadata_match.group(1)
            metadata = yaml.safe_load(metadata_yaml)

        changes = []
        for i in range(1, len(parts), 2):
            file_name = parts[i].strip()
            file_content_raw = parts[i+1].strip()
            if file_content_raw == "(deleted)":
                content = None
            elif file_content_raw == "(empty)":
                content = ""
            else:
                content = file_content_raw
            changes.append(FileState(file_name=file_name, content=content))

        return CommitSpec(
            message=message,
            author=author,
            days_offset=days_offset,
            changes=changes,
            metadata=metadata
        )