# tests/harnesses/processor.py
from typing import Any, Dict, List, NamedTuple
from collections import defaultdict
from aie.analysis.productivity.processor import DiffProcessor
from aie.git.repository import GitRepository
from tests.util.harness import ScenarioHarness
from aie.analysis.filters import FileFilter

class PermissiveFileFilter:
    """A dummy filter that includes all files for testing purposes."""
    def should_include_file(self, file_path: str) -> bool:
        return True

class ProcessorExpectedRow(NamedTuple):
    file_path: str
    added_lines: int
    removed_lines: int
    is_new_file: bool
    is_deleted_file: bool
    is_renamed_file: bool

class ProcessorHarness(ScenarioHarness):
    def run_analysis(self) -> List[Dict[str, Any]]:
        repo = GitRepository(self.repo_path)
        
        # Default to the strict filter
        file_filter_type = 'default'
        processor_expectation = next((exp for exp in self.scenario.expectations if exp.type == 'processor'), None)
        if processor_expectation and 'parameters' in processor_expectation.data:
            file_filter_type = processor_expectation.data['parameters'].get('file_filter', 'default')

        if file_filter_type == 'permissive':
            file_filter = PermissiveFileFilter()
        else:
            file_filter = FileFilter()
            
        processor = DiffProcessor(file_filter)
        
        # Get all commits, sorted newest first, and only process the most recent one.
        all_commits = repo.get_commit_info(all_branches=True, include_merges=False)
        if not all_commits:
            return []
            
        latest_commit = all_commits[0]
        
        line_changes = processor.process_commit(latest_commit, repo, 'default')
        
        # Aggregate LineChange objects into file-level summaries
        summary_by_file = defaultdict(lambda: {'added': 0, 'removed': 0})
        for lc in line_changes:
            if lc.change_type == 'added':
                summary_by_file[lc.file_path]['added'] += 1
            elif lc.change_type == 'deleted':
                summary_by_file[lc.file_path]['removed'] += 1

        # Convert the aggregated data into a list of dictionaries
        aggregated_results = []
        for file_path, counts in summary_by_file.items():
            is_new = counts['removed'] == 0 and counts['added'] > 0
            is_deleted = counts['added'] == 0 and counts['removed'] > 0
            
            aggregated_results.append({
                "file_path": file_path,
                "added_lines": counts['added'],
                "removed_lines": counts['removed'],
                "is_new_file": is_new,
                "is_deleted_file": is_deleted,
                "is_renamed_file": False
            })
            
        return aggregated_results

    def assert_expectations(self, actual_results: List[Dict[str, Any]]):
        processor_expectation = next(
            (exp for exp in self.scenario.expectations if exp.type == 'processor'),
            None
        )
        if not processor_expectation:
            self.failures.append("No 'processor' expectation found in scenario.")
            return

        expected_raw_results = processor_expectation.data.get('expected_output', [])
        expected_results = [ProcessorExpectedRow(**row) for row in expected_raw_results]

        actual_converted = []
        for row in actual_results:
            actual_converted.append(ProcessorExpectedRow(
                file_path=row['file_path'],
                added_lines=row['added_lines'],
                removed_lines=row['removed_lines'],
                is_new_file=row['is_new_file'],
                is_deleted_file=row['is_deleted_file'],
                is_renamed_file=row['is_renamed_file'],
            ))

        # Sort for consistent comparison
        actual_sorted = sorted(actual_converted, key=lambda x: x.file_path)
        expected_sorted = sorted(expected_results, key=lambda x: x.file_path)

        if actual_sorted != expected_sorted:
            self.failures.append(
                f"Mismatch in processor results.\n"
                f"Expected: {expected_sorted}\n"
                f"Actual: {actual_sorted}"
            )
