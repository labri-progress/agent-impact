# code/aie/analysis/productivity/processor.py
from collections import Counter
import math
import re
import hashlib
from typing import List, Literal, Optional

from aie.git.repository import GitRepository
from aie.analysis.filters import FileFilter
from .dataclasses import LineChange, FileDiffResult, FileChangeStatus



class Tokenizer:
    """Handles different tokenization methods for text comparison"""
    
    @staticmethod
    def tokenize_chars(text: str) -> List[str]:
        """Character-based tokenization"""
        return list(text)
    
    @staticmethod
    def tokenize_words(text: str) -> List[str]:
        """Word-based tokenization (alphanumeric sequences)"""
        print(type(text), text)
        return re.findall(r'\w+', text)
    
    @staticmethod
    def tokenize_ngrams(text: str, n: int = 3) -> List[str]:
        """N-gram tokenization (default trigrams)"""
        if len(text) < n:
            return [text]
        return [text[i:i+n] for i in range(len(text) - n + 1)]
    
    @classmethod
    def tokenize(cls, method: str, text: str) -> List[str]:
        """Tokenize text using the specified method"""
        if method == "char":
            return cls.tokenize_chars(text)
        elif method == "word":
            return cls.tokenize_words(text)
        elif method == "ngram":
            return cls.tokenize_ngrams(text)
        else:
            raise ValueError(f"Unknown tokenization method: {method}")


class SimilarityCalculator:
    """Calculates various similarity metrics between token sets"""
    
    @staticmethod
    def levenshtein_distance(s1: str, s2: str) -> int:
        """Calculate Levenshtein distance between two strings"""
        if len(s1) < len(s2):
            return SimilarityCalculator.levenshtein_distance(s2, s1)
        
        if len(s2) == 0:
            return len(s1)
        
        previous_row = list(range(len(s2) + 1))
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row
        
        return previous_row[-1]
    
    @staticmethod
    def normalized_levenshtein(s1: str, s2: str) -> float:
        """Calculate normalized Levenshtein similarity (0-1)"""
        max_len = max(len(s1), len(s2))
        if max_len == 0:
            return 1.0
        distance = SimilarityCalculator.levenshtein_distance(s1, s2)
        return (max_len - distance) / max_len
    
    @staticmethod
    def cosine_similarity(tokens1: List[str], tokens2: List[str]) -> float:
        """Calculate cosine similarity between token lists"""
        if not tokens1 or not tokens2:
            return 0.0
        
        # Create TF-IDF-like vectors
        counter1 = Counter(tokens1)
        counter2 = Counter(tokens2)
        
        # Calculate dot product
        dot_product = sum(counter1[token] * counter2[token] 
                        for token in counter1 if token in counter2)
        
        # Calculate norms
        norm1 = math.sqrt(sum(count ** 2 for count in counter1.values()))
        norm2 = math.sqrt(sum(count ** 2 for count in counter2.values()))
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)
    
    @staticmethod
    def jaccard_similarity(tokens1: List[str], tokens2: List[str]) -> float:
        """Calculate Jaccard similarity between token lists"""
        set1 = set(tokens1)
        set2 = set(tokens2)
        
        if not set1 and not set2:
            return 1.0
        
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        
        return intersection / union if union > 0 else 0.0
    
    @staticmethod
    def overlap_similarity(tokens1: List[str], tokens2: List[str]) -> float:
        """Calculate overlap similarity between token lists"""
        set1 = set(tokens1)
        set2 = set(tokens2)
        
        if not set1 and not set2:
            return 1.0
        
        intersection = len(set1 & set2)
        min_size = min(len(set1), len(set2))
        
        return intersection / min_size if min_size > 0 else 0.0


class DiffProcessor:
    """Processes git diffs to extract line changes by parsing raw diff output."""

    def __init__(
        self,
        file_filter: FileFilter,
        diff_algorithm: Literal["git"] | Literal["ldiff"] = "ldiff",
        line_tokenizer: Literal["char"] | Literal["ngram"] | Literal["word"] = "word",
        line_metric: Literal["leven"]
        | Literal["cosine"]
        | Literal["jaccard"]
        | Literal["overlap"] = "overlap",
        line_threshold: float = 0.6,
    ):
        """
        diff_algorithm:
          - "git"  : current behavior (no special move detection)
          - "ldiff": enable simple LDiff-style pairing of identical add/delete lines to detect swaps
        """
        self.file_filter = file_filter
        self.diff_algorithm = diff_algorithm
        self.line_tokenizer = line_tokenizer
        self.line_metric = line_metric
        self.line_threshold = line_threshold

    def process_commit(self, commit_data: dict, repo: GitRepository, category: str, detect_renames: bool = False) -> List[FileDiffResult]:
        """Process a single commit and return a list of file diff results."""
        try:
            # For non-merge commits, use the first parent.
            # For root commits, parent_hash will be None.
            parent_hash = commit_data['parents'][0] if commit_data['parents'] else None
            
            # The get_raw_diff_tree method now centralizes the diff command logic.
            diff_output = repo.get_raw_diff_tree(commit_data['hash'], parent_hash, detect_renames=detect_renames)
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

        diff_start_index = diff_text.find('diff --git')
        if diff_start_index == -1:
            return []

        diff_content = diff_text[diff_start_index:]
        file_diffs = diff_content.split('diff --git ')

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
            a_path, b_path, old_path = None, None, None
            is_binary, is_new, is_deleted, is_renamed = False, False, False, False

            i = 0
            for line in lines[:10]:  # Check more lines for rename info
                if line.startswith('--- a/'):
                    a_path = line[6:]
                elif line.startswith('+++ b/'):
                    b_path = line[6:]
                elif line.startswith('Binary files'):
                    is_binary = True
                elif line.startswith('new file mode'):
                    is_new = True
                    parts = lines[i - 1].split(" ")
                    a_path, b_path = parts[-2][2:], parts[-1][2:]
                elif line.startswith('deleted file mode'):
                    is_deleted = True
                elif line.startswith('rename from'):
                    is_renamed = True
                    old_path = line[12:]
                elif line.startswith('rename to'):
                    b_path = line[10:]
                i += 1
            if is_renamed:
                status = FileChangeStatus.RENAMED
                file_path = b_path
            elif is_new:
                status = FileChangeStatus.ADDED
                file_path = b_path
            elif is_deleted:
                status = FileChangeStatus.DELETED
                file_path = a_path
            else:
                status = FileChangeStatus.MODIFIED
                file_path = b_path if b_path else a_path

            if not file_path or not self.file_filter.should_include_file(file_path):
                return None

            line_changes = []
            if is_binary:
                change_type = 'deleted' if status == FileChangeStatus.DELETED else 'added'
                line_changes.append(self._create_line_change(
                    commit_data, file_path, 1, "binary_file", category, change_type))
            else:
                line_changes = self._parse_hunk_lines(
                    lines, commit_data, category, file_path)

            return FileDiffResult(
                file_path=file_path,
                status=status,
                line_changes=line_changes,
                old_path=old_path
            )

        except Exception as e:
            print(
                f"Warning: Error parsing a file diff for commit {commit_data['hash']}: {e}")
            return None
        

    def calculate_line_similarity(self, line1: str, line2: str) -> float:
        """Calculate similarity between two lines"""
        if self.line_metric == "leven":
            return SimilarityCalculator.normalized_levenshtein(line1, line2)
        else:
            # Tokenize and use set-based metrics
            tokens1 = Tokenizer.tokenize(self.line_tokenizer, line1)
            tokens2 = Tokenizer.tokenize(self.line_tokenizer, line2)

            if self.line_metric == "cosine":
                return SimilarityCalculator.cosine_similarity(tokens1, tokens2)
            elif self.line_metric == "jaccard":
                return SimilarityCalculator.jaccard_similarity(tokens1, tokens2)
            elif self.line_metric == "overlap":
                return SimilarityCalculator.overlap_similarity(tokens1, tokens2)

        return 0.0

    def _parse_hunk_lines(self, diff_lines: List[str], commit_data: dict, category: str, file_path: str) -> List[LineChange]:
        """Parse individual diff lines from a file's diff text within hunks."""
        # We always collect raw adds/deletes first
        added_raw = []    # (line_b, content_str)
        deleted_raw = []  # (line_a, content_str)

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
                    added_raw.append((current_line_b, content))
                current_line_b += 1
            elif line.startswith('-') and not line.startswith('---'):
                content = line[1:].strip()
                if content:
                    deleted_raw.append((current_line_a, content))
                current_line_a += 1
            elif line.startswith(' '):
                current_line_a += 1
                current_line_b += 1

        # Default path: no special pairing
        if self.diff_algorithm != "ldiff":
            for ln, content in added_raw:
                changes.append(self._create_line_change(commit_data, file_path, ln, content, category, 'added'))
            for ln, content in deleted_raw:
                changes.append(self._create_line_change(commit_data, file_path, ln, content, category, 'deleted'))
            return changes
        

        # Calculate all pairwise similarities
        similarities = []
        for i, del_hunk in enumerate(deleted_raw):
            for j, add_hunk in enumerate(added_raw):
                if del_hunk and add_hunk:  # Check if hunks exist
                    similarity = self.calculate_line_similarity(del_hunk[1], add_hunk[1])
                    # print("\tSCORE: ", (del_hunk[1], add_hunk[1]), "OF:", similarity)

                    if similarity >= self.line_threshold:
                        similarities.append((similarity, i, j, del_hunk, add_hunk))
        
        # Sort by similarity (descending) and greedily match
        similarities.sort(reverse=True)
        consumed_adds = set()  # (hash, idx_in_list)
        consumed_dels = set()
        
        for similarity, del_idx, add_idx, del_hunk, add_hunk in similarities:
            if del_idx not in consumed_dels and add_idx not in consumed_adds:
                # Create a change hunk
                dest_ln, content = add_hunk
                src_ln, match_content = del_hunk
                # print("MATCHED: ", content, "WITH:", match_content)
                dst_lc = self._create_line_change(
                    commit_data, file_path, dest_ln, content, category, "moved", src_ln=src_ln
                )
                changes.append(dst_lc)

                consumed_dels.add(del_idx)
                consumed_adds.add(add_idx)

        # Emit remaining unmatched adds/deletes
        for i, (ln, content) in enumerate(added_raw):
            if i not in consumed_adds:
                changes.append(self._create_line_change(commit_data, file_path, ln, content, category, 'added'))

        for i, (ln, content) in enumerate(deleted_raw):
            if i not in consumed_dels:
                changes.append(self._create_line_change(commit_data, file_path, ln, content, category, 'deleted'))
        return changes


    def _create_line_change(self, commit_data: dict, path: str, line_num: int, content: str, category: str, change_type: str, src_ln: int = 0) -> LineChange:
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
            category=category,
            src_line_number=src_ln
        )
