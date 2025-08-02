# code/aie/analysis/productivity/processor.py
import re
import hashlib
from typing import List, Optional

from aie.git.repository import GitRepository
from aie.analysis.filters import FileFilter
from .dataclasses import LineChange, FileDiffResult, FileChangeStatus


class DiffProcessor:
    """Processes git diffs to extract line changes by parsing raw diff output."""

    def __init__(self, file_filter: FileFilter):
        self.file_filter = file_filter

    def process_commit(self, commit_data: dict, repo: GitRepository, category: str) -> List[FileDiffResult]:
        """Process a single commit and return a list of file diff results."""
        try:
            diff_command = ['diff-tree', '--patch', '--no-renames', '-b']
            if not commit_data['parents']:
                diff_command.extend(['--root', commit_data['hash']])
            else:
                diff_command.extend(
                    [commit_data['parents'][0], commit_data['hash']])

            diff_output = repo.run_command(diff_command)
            return self._parse_diff_text(diff_output, commit_data, category)

        except Exception as e:
            print(
                f"Warning: Error processing commit {commit_data['hash']}: {e}")
            return []

    def _parse_diff_text(self, diff_text: str, commit_data: dict, category: str) -> List[FileDiffResult]:
        """Parse the raw text output of a git diff command into file-level results."""
        results = []
        if not diff_text:
            return []

        # Find the start of the diff content, skipping commit metadata
        diff_start_index = diff_text.find('diff --git')
        if diff_start_index == -1:
            return []

        diff_content = diff_text[diff_start_index:]
        file_diffs = diff_content.split('diff --git ')

        print(
            f"DEBUG: Processing commit {commit_data['hash']}. Found {len(file_diffs) - 1} file diffs.")

        for file_diff in file_diffs:
            if not file_diff.strip():
                continue

            full_file_diff_lines = ('diff --git ' + file_diff).split('\n')

            file_result = self._parse_single_file_diff(
                full_file_diff_lines, commit_data, category)
            if file_result:
                results.append(file_result)

        return results

    def _parse_single_file_diff(self, lines: List[str], commit_data: dict, category: str) -> Optional[FileDiffResult]:
        """Parses the diff lines for a single file and returns a structured result."""
        try:
            a_path, b_path = None, None
            is_binary, is_new, is_deleted = False, False, False

            for line in lines[:5]:
                if line.startswith('--- a/'):
                    a_path = line[6:]
                elif line.startswith('+++ b/'):
                    b_path = line[6:]
                elif line.startswith('Binary files'):
                    is_binary = True
                elif line.startswith('new file mode'):
                    is_new = True
                elif line.startswith('deleted file mode'):
                    is_deleted = True

            if is_new:
                status = FileChangeStatus.ADDED
                file_path = b_path
            elif is_deleted:
                status = FileChangeStatus.DELETED
                file_path = a_path
            else:
                status = FileChangeStatus.MODIFIED
                file_path = b_path if b_path else a_path

            print(
                f"DEBUG:  -> Found file: {file_path} (a_path: {a_path}, b_path: {b_path}, status: {status.value})")

            if not file_path or not self.file_filter.should_include_file(file_path):
                print(f"DEBUG:  -> SKIPPING file {file_path} due to filter.")
                return None

            line_changes = []
            if is_binary:
                change_type = 'deleted' if status == FileChangeStatus.DELETED else 'added'
                line_changes.append(self._create_line_change(
                    commit_data, file_path, 1, "binary_file", category, change_type))
            else:
                line_changes = self._parse_hunk_lines(
                    lines, commit_data, category, file_path)

            if not line_changes and status in [FileChangeStatus.ADDED, FileChangeStatus.DELETED]:
                # Ensure empty files that are added/deleted are still captured
                pass

            return FileDiffResult(
                file_path=file_path,
                status=status,
                line_changes=line_changes,
                old_path=a_path if status == FileChangeStatus.RENAMED else None
            )

        except Exception as e:
            print(
                f"Warning: Error parsing a file diff for commit {commit_data['hash']}: {e}")
            return None

    def _parse_hunk_lines(self, diff_lines: List[str], commit_data: dict, category: str, file_path: str) -> List[LineChange]:
        """Parse individual diff lines from a file's diff text within hunks."""
        changes = []
        current_line_a = 0
        current_line_b = 0

        for line in diff_lines:
            if line.startswith('@@'):
                hunk_match = re.match(
                    r'@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@', line)
                if hunk_match:
                    current_line_a = int(hunk_match.group(1))
                    current_line_b = int(hunk_match.group(2))
            elif line.startswith('+') and not line.startswith('+++'):
                content = line[1:].strip()
                if content:
                    changes.append(self._create_line_change(
                        commit_data, file_path, current_line_b, content, category, 'added'))
                current_line_b += 1
            elif line.startswith('-') and not line.startswith('---'):
                content = line[1:].strip()
                if content:
                    changes.append(self._create_line_change(
                        commit_data, file_path, current_line_a, content, category, 'deleted'))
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
