# code/aie/analysis/productivity/processor.py
import re
import hashlib
from typing import List

from aie.git.repository import GitRepository
from aie.analysis.filters import FileFilter
from .dataclasses import LineChange


class DiffProcessor:
    """Processes git diffs to extract line changes by parsing raw diff output."""

    def __init__(self, file_filter: FileFilter):
        self.file_filter = file_filter

    def process_commit(self, commit_data: dict, repo: GitRepository, category: str) -> List[LineChange]:
        """Process a single commit and return line changes."""
        try:
            # Construct a raw `git diff-tree` command.
            # -b ignores changes in whitespace amount.
            diff_command = ['diff-tree', '--patch', '--no-renames', '-b']
            if not commit_data['parents']:
                # This is a root commit (the first commit in the repo).
                diff_command.extend(['--root', commit_data['hash']])
            else:
                # This is a regular commit, diff against its first parent.
                diff_command.extend([commit_data['parents'][0], commit_data['hash']])

            diff_output = repo.run_command(diff_command)
            return self._parse_diff_text(diff_output, commit_data, category)

        except Exception as e:
            print(f"Warning: Error processing commit {commit_data['hash']}: {e}")
            return []

    def _parse_diff_text(self, diff_text: str, commit_data: dict, category: str) -> List[LineChange]:
        """Parse the raw text output of a git diff command."""
        changes = []
        if not diff_text:
            return []

        # The first part of the split will be empty if diff_text starts with 'diff --git'
        file_diffs = diff_text.split('diff --git ')
        
        print(f"DEBUG: Processing commit {commit_data['hash']}. Found {len(file_diffs) -1} file diffs.")

        for file_diff in file_diffs:
            if not file_diff.strip():
                continue
            
            # Prepend 'diff --git ' back to the chunk for the parser
            full_file_diff_lines = ('diff --git ' + file_diff).split('\n')
            
            file_changes = self._parse_single_file_diff(full_file_diff_lines, commit_data, category)
            changes.extend(file_changes)

        return changes

    def _parse_single_file_diff(self, lines: List[str], commit_data: dict, category: str) -> List[LineChange]:
        """Parses the diff lines for a single file."""
        try:
            file_path = None
            a_path, b_path = None, None
            is_binary = False

            for line in lines[:5]:
                if line.startswith('--- a/'):
                    a_path = line[6:]
                elif line.startswith('+++ b/'):
                    b_path = line[6:]
                elif line.startswith('Binary files'):
                    is_binary = True

            if a_path == '/dev/null': # File addition
                file_path = b_path
            elif b_path == '/dev/null': # File deletion
                file_path = a_path
            else: # File modification or rename
                file_path = b_path if b_path else a_path
            
            print(f"DEBUG:  -> Found file: {file_path} (a_path: {a_path}, b_path: {b_path})")

            if not file_path or not self.file_filter.should_include_file(file_path):
                print(f"DEBUG:  -> SKIPPING file {file_path} due to filter.")
                return []
            
            if is_binary:
                change_type = 'deleted' if b_path == '/dev/null' else 'added'
                print(f"DEBUG:  -> Counted 1 line change for binary file.")
                return [self._create_line_change(commit_data, file_path, 1, "binary_file", category, change_type)]

            file_changes = self._parse_diff_lines(lines, commit_data, category, file_path)
            print(f"DEBUG:  -> Found {len(file_changes)} line changes.")
            return file_changes

        except Exception as e:
            print(f"Warning: Error parsing a file diff for commit {commit_data['hash']}: {e}")
            return []

    def _parse_diff_lines(self, diff_lines: List[str], commit_data: dict, category: str, file_path: str) -> List[LineChange]:
        """Parse individual diff lines from a file's diff text."""
        changes = []
        current_line_a = 0
        current_line_b = 0

        for line in diff_lines:
            if line.startswith('@@'):
                hunk_match = re.match(r'@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@', line)
                if hunk_match:
                    current_line_a = int(hunk_match.group(1))
                    current_line_b = int(hunk_match.group(2))
            elif line.startswith('+') and not line.startswith('+++'):
                content = line[1:].strip()
                if content:
                    changes.append(self._create_line_change(commit_data, file_path, current_line_b, content, category, 'added'))
                current_line_b += 1
            elif line.startswith('-') and not line.startswith('---'):
                content = line[1:].strip()
                if content:
                    changes.append(self._create_line_change(commit_data, file_path, current_line_a, content, category, 'deleted'))
                current_line_a += 1
            elif line.startswith(' '):
                current_line_a += 1
                current_line_b += 1
        
        return changes

    def _create_line_change(self, commit_data: dict, path: str, line_num: int, content: str, category: str, change_type: str) -> LineChange:
        """Factory method to create a LineChange object."""
        return LineChange(
            commit_hash=commit_data['hash'],
            timestamp=commit_data['date'],
            file_path=path,
            line_number=line_num,
            content_hash=hashlib.md5(content.strip().encode()).hexdigest(),
            change_type=change_type,
            author=commit_data['author'],
            author_email=commit_data['email'],
            category=category
        )