# tests/harnesses/processor.py
from typing import Any, Dict, List, NamedTuple, Optional
from collections import defaultdict
from aie.analysis.productivity.processor import DiffProcessor
from aie.analysis.productivity.dataclasses import FileChangeStatus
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
    # Optional fields for enhanced line number validation
    added_line_numbers: Optional[List[int]] = None
    removed_line_numbers: Optional[List[int]] = None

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
        
        diff_results = processor.process_commit(latest_commit, repo, 'default')
        
        # Aggregate FileDiffResult objects into file-level summaries
        aggregated_results = []
        for result in diff_results:
            added_lines = [lc for lc in result.line_changes if lc.change_type == 'added']
            removed_lines = [lc for lc in result.line_changes if lc.change_type == 'deleted']
            
            aggregated_results.append({
                "file_path": result.file_path,
                "added_lines": len(added_lines),
                "removed_lines": len(removed_lines),
                "is_new_file": result.status == FileChangeStatus.ADDED,
                "is_deleted_file": result.status == FileChangeStatus.DELETED,
                "is_renamed_file": result.status == FileChangeStatus.RENAMED,
                "added_line_numbers": sorted([lc.line_number for lc in added_lines]),
                "removed_line_numbers": sorted([lc.line_number for lc in removed_lines]),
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
        expected_results = [ProcessorExpectedRow(
            file_path=row['file_path'],
            added_lines=row['added_lines'],
            removed_lines=row['removed_lines'],
            is_new_file=row['is_new_file'],
            is_deleted_file=row['is_deleted_file'],
            is_renamed_file=row['is_renamed_file'],
            added_line_numbers=row.get('added_line_numbers'), # Can be None
            removed_line_numbers=row.get('removed_line_numbers') # Can be None
        ) for row in expected_raw_results]

        actual_converted = []
        for row in actual_results:
            actual_converted.append(ProcessorExpectedRow(
                file_path=row['file_path'],
                added_lines=row['added_lines'],
                removed_lines=row['removed_lines'],
                is_new_file=row['is_new_file'],
                is_deleted_file=row['is_deleted_file'],
                is_renamed_file=row['is_renamed_file'],
                added_line_numbers=row.get('added_line_numbers'),
                removed_line_numbers=row.get('removed_line_numbers'),
            ))

        # Sort for consistent comparison
        actual_sorted = sorted(actual_converted, key=lambda x: x.file_path)
        expected_sorted = sorted(expected_results, key=lambda x: x.file_path)

        # Perform detailed comparison
        if len(actual_sorted) != len(expected_sorted):
            self.failures.append(
                f"Mismatch in number of files processed.\n"
                f"Expected: {len(expected_sorted)} files\n"
                f"Actual: {len(actual_sorted)} files"
            )
            self.failures.append(f"Expected files: {[e.file_path for e in expected_sorted]}")
            self.failures.append(f"Actual files: {[a.file_path for a in actual_sorted]}")
            return

        for actual, expected in zip(actual_sorted, expected_sorted):
            mismatches = []
            if actual.added_lines != expected.added_lines:
                mismatches.append(f"added_lines (E:{expected.added_lines}, A:{actual.added_lines})")
            if actual.removed_lines != expected.removed_lines:
                mismatches.append(f"removed_lines (E:{expected.removed_lines}, A:{actual.removed_lines})")
            if actual.is_new_file != expected.is_new_file:
                mismatches.append(f"is_new_file (E:{expected.is_new_file}, A:{actual.is_new_file})")
            if actual.is_deleted_file != expected.is_deleted_file:
                mismatches.append(f"is_deleted_file (E:{expected.is_deleted_file}, A:{actual.is_deleted_file})")
            
            # Compare line numbers if the expectation is provided
            if expected.added_line_numbers is not None and actual.added_line_numbers != expected.added_line_numbers:
                mismatches.append(f"added_line_numbers (E:{expected.added_line_numbers}, A:{actual.added_line_numbers})")
            if expected.removed_line_numbers is not None and actual.removed_line_numbers != expected.removed_line_numbers:
                mismatches.append(f"removed_line_numbers (E:{expected.removed_line_numbers}, A:{actual.removed_line_numbers})")

            if mismatches:
                self.failures.append(f"Mismatch for file '{actual.file_path}': {', '.join(mismatches)}")