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

    def _transform_legacy_to_yaml(self, content: str) -> str:
        """
        Transforms a legacy commit block with '--- file:' separators into a
        valid YAML string with a 'changes' list.
        """
        lines = content.strip().split('\n')
        meta_lines = []
        change_blocks = []
        
        current_file_content = []
        current_file_name = None

        # First, split the content into metadata and file change blocks
        in_metadata = True
        for line in lines:
            if line.startswith('--- file:'):
                in_metadata = False
                if current_file_name: # Save previous file block
                    change_blocks.append({
                        "file_name": current_file_name,
                        "content": "\n".join(current_file_content)
                    })
                current_file_name = re.search(r'--- file: (.*) ---', line).group(1).strip()
                current_file_content = []
            elif in_metadata:
                # Quote messages to handle colons
                if line.startswith('message:'):
                    parts = line.split(':', 1)
                    # Strip existing quotes before adding new ones
                    message_val = parts[1].strip().strip("'\"")
                    line = f'{parts[0]}: "{message_val}"'
                meta_lines.append(line)
            else:
                current_file_content.append(line)
        
        if current_file_name: # Save the last file block
            change_blocks.append({
                "file_name": current_file_name,
                "content": "\n".join(current_file_content).strip()
            })

        # Reconstruct as a valid YAML string
        yaml_str = "\n".join(meta_lines)
        if change_blocks:
            yaml_str += "\nchanges:\n"
            for block in change_blocks:
                file_name = block['file_name']
                content = block['content']
                
                if content == '(deleted)':
                    content_str = "'(deleted)'"
                elif content == '(empty)':
                    content_str = "''"
                else:
                    # Use a literal block scalar for multi-line content, properly indented
                    indented_content = "\n".join("      " + line for line in content.split('\n'))
                    content_str = f"|\n{indented_content}"

                yaml_str += f"  - file_name: {file_name}\n    content: {content_str}\n"
        
        return yaml_str

    def _parse_scenario_file(self, content: str, file_path: str) -> TestScenario:
        """Parses a single scenario file's content."""
        # Split the file into major sections based on the # --- SEPARATOR ---
        sections = re.split(r'# --- (HEADER|COMMIT \d+|EXPECTATIONS) ---', content)
        
        # The first element is empty, so we start from index 1
        header_content = sections[2]
        header_data = yaml.safe_load(header_content)
        name = header_data.get("name", "Unnamed Scenario")
        description = header_data.get("description", "")

        history = []
        i = 3
        while i < len(sections) and sections[i].strip().startswith('COMMIT'):
            commit_content = sections[i+1].strip()
            
            # Transform legacy format to YAML if necessary before parsing
            if '--- file:' in commit_content:
                commit_content = self._transform_legacy_to_yaml(commit_content)
            
            history.append(self._parse_commit_section(commit_content))
            i += 2

        # The last section is the expectations
        expectations_content = sections[i+1]
        raw_expectations = yaml.safe_load(expectations_content.strip())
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
        """Parses a commit section that is now guaranteed to be a valid YAML string."""
        commit_data = yaml.safe_load(content)

        message = commit_data.get("message")
        author = commit_data.get("author", ALICE)
        days_offset = commit_data.get("days_offset")
        metadata = commit_data.get("metadata", {})

        changes = []
        if 'changes' in commit_data:
            for change_spec in commit_data['changes']:
                file_name = change_spec['file_name']
                raw_content = change_spec.get('content')
                
                if raw_content == '(deleted)':
                    file_content = None
                elif raw_content == '(empty)':
                    file_content = ''
                else:
                    file_content = raw_content
                
                changes.append(FileState(file_name=file_name, content=file_content))

        if message is None or days_offset is None:
            raise ValueError(f"Commit section is missing required fields 'message' or 'days_offset'. Content: {content}")

        return CommitSpec(
            message=message,
            author=author,
            days_offset=days_offset,
            changes=changes,
            metadata=metadata
        )