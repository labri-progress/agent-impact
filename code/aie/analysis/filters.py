# code/aie/analysis/filters.py
import re
import os

class FileFilter:
    """Handles filtering of auto-generated and unwanted files"""

    def __init__(self):
        self.excluded_extensions = {
            # Generated code
            '.min.js', '.min.css', '.bundle.js', '.chunk.js', '.vendor.js',
            '.d.ts', '.pb.go', '.pb.js', '.pb.cc', '.pb.h',
            '.pb2.py', '.pb2_grpc.py', '.thrift.py', '.thrift.go', '.thrift.js',
            # Build artifacts
            '.o', '.obj', '.exe', '.dll', '.so', '.dylib', '.a', '.lib',
            '.class', '.jar', '.war', '.ear', '.pyc', '.pyo', '.pyd',
            '.wasm', '.bc', '.ll', '.s', '.asm', '.beam', '.cmi', '.cmo', '.cmx',
            '.hi', '.dyn_hi', '.dyn_o',
            # Assets
            '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.svg', '.ico', '.webp',
            '.mp4', '.avi', '.mov', '.wmv', '.flv', '.mp3', '.wav', '.ogg',
            '.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
            '.zip', '.tar', '.gz', '.rar', '.7z', '.bz2', '.xz',
            '.ttf', '.otf', '.woff', '.woff2', '.eot',
            # Lock files
            '.lock', '.sum', '.resolved'
        }

        self.excluded_directories = {
            'node_modules', 'vendor', 'third_party', 'external',
            'build', 'dist', 'out', 'target', 'bin', 'obj', '.build',
            'generated', 'gen', 'auto', 'codegen',
            '__pycache__', '.pytest_cache', '.coverage', '.tox',
            '.git', '.svn', '.hg', '.bzr',
            '.idea', '.vscode', '.vs', '.settings',
            'bower_components', 'jspm_packages',
            'Pods', 'DerivedData', 'site-packages',
            'cmake-build-debug', 'cmake-build-release', '.cmake',
            'META-INF', 'WEB-INF', 'classes',
            '.bundle', '.gem', 'pkg'
        }

        self.excluded_patterns = [
            r'.*\.generated\..*',
            r'.*\.gen\..*',
            r'.*\.auto\..*',
            r'.*_pb2\.py$',
            r'.*_pb2_grpc\.py$',
            r'.*\.pb\.go$',
            r'package-lock\.json$',
            r'yarn\.lock$',
            r'Gemfile\.lock$',
            r'composer\.lock$',
            r'go\.sum$',
            r'Cargo\.lock$',
            r'.*\.designer\.cs$',
            r'.*\.resx$',
            r'AssemblyInfo\.cs$',
            r'R\.java$',
            r'BuildConfig\.java$',
            r'.*\.xcassets/.*',
            r'.*\.storyboard$',
            r'.*\.xib$',
            r'Makefile\.in$',
            r'configure$',
            r'config\.h\.in$'
        ]

    def should_include_file(self, file_path: str) -> bool:
        """Determine if a file should be included in analysis"""
        if not file_path:
            return False

        # Check extension
        _, ext = os.path.splitext(file_path)
        if ext.lower() in self.excluded_extensions:
            return False

        # Check directory components
        path_parts = file_path.split('/')
        if any(part in self.excluded_directories for part in path_parts):
            return False

        # Check patterns
        for pattern in self.excluded_patterns:
            if re.match(pattern, file_path, re.IGNORECASE):
                return False

        return True


class CommitFilter:
    """Handles filtering of unwanted commits"""

    def __init__(self):
        self.bot_patterns = [
            r'.*bot.*@.*',
            r'.*ci.*@.*',
            r'noreply@github\.com',
            r'.*automated.*@.*',
            r'.*dependabot.*@.*',
            r'.*renovate.*@.*'
        ]
        self.bot_patterns = []  # done in another way

        self.message_patterns = [
            r'^Revert\s+',
            r'^Merge\s+',
            r'^Update dependencies',
            r'^Bump version',
            r'^Auto-format',
            r'^Automatic\s+',
            r'^Release v\d+\.\d+\.\d+',
            r'^Version bump',
            r'^Merge pull request',
            r'^Merge branch',
            r'^\[skip ci\]',
            r'^\[ci skip\]',
            r'^Update\s+.*\.lock$',
            r'^Regenerate\s+',
            r'^Auto-update\s+'
        ]

    def should_include_commit(self, commit_data: dict) -> bool:
        """Determine if a commit should be included in analysis"""
        # Skip merge commits
        if len(commit_data['parents']) > 1:
            return False

        # Check author email patterns
        author_email = commit_data['email'].lower()
        for pattern in self.bot_patterns:
            if re.match(pattern, author_email, re.IGNORECASE):
                return False

        # Check commit message patterns
        message = commit_data['message'].strip()
        for pattern in self.message_patterns:
            if re.match(pattern, message, re.IGNORECASE):
                return False

        return True
