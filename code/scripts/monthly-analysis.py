#!/usr/bin/env python3
"""
Git Repository Analysis Script
Analyzes multiple git repositories to compare AI-assisted vs human commits
"""

import os
import sys
import subprocess
import json
import csv
import re
from datetime import datetime, timedelta
from collections import defaultdict, Counter
from pathlib import Path
import requests
from urllib.parse import urlparse
import argparse

# Common source code file extensions for ~50 most popular languages
SOURCE_EXTENSIONS = {
    '.py', '.js', '.ts', '.jsx', '.tsx', '.java', '.c', '.cpp', '.cc', '.cxx',
    '.h', '.hpp', '.cs', '.php', '.rb', '.go', '.rs', '.swift', '.kt', '.scala',
    '.clj', '.hs', '.ml', '.fs', '.vb', '.pl', '.r', '.m', '.mm', '.dart',
    '.lua', '.sh', '.bash', '.zsh', '.fish', '.ps1', '.bat', '.cmd', '.sql',
    '.html', '.css', '.scss', '.sass', '.less', '.vue', '.svelte', '.elm',
    '.ex', '.exs', '.erl', '.jl', '.nim', '.cr', '.zig', '.v', '.d'
}

class GitRepoAnalyzer:
    def __init__(self, repos_dir, ai_authors, bot_authors, github_token=None):
        self.repos_dir = Path(repos_dir)
        self.ai_authors = set(ai_authors)
        self.bot_authors = set(bot_authors)
        self.github_token = github_token
        self.github_session = requests.Session()
        if github_token:
            self.github_session.headers.update({'Authorization': f'token {github_token}'})
    
    def is_source_file(self, filepath):
        """Check if file is a source code file based on extension"""
        return Path(filepath).suffix.lower() in SOURCE_EXTENSIONS
    
    def get_commit_data(self, repo_path):
        """Extract commit data from a git repository"""
        print("repo_path: ", repo_path)
        try:
            # Get all commits since Jan 1, 2025 with detailed info
            cmd = [
                'git', 'log', '--since=2025-01-01', '--pretty=format:%H|%ae|%an|%ad|%P',
                '--date=iso', '--numstat'
            ]
            
            result = subprocess.run(cmd, cwd=repo_path, capture_output=True, text=True, check=True)
            return self.parse_git_log(result.stdout)
        except subprocess.CalledProcessError as e:
            print(f"Error getting commit data for {repo_path}: {e}")
            return []
        
    def normalize_git_date(self, d):
        d = d.replace(" ", "T", 1)  # Only first space should be replaced
        d = re.sub(r'([+-]\d{2})(\d{2})$', r'\1:\2', d)  # Fix timezone offset
        return d
    
    def parse_git_log(self, log_output):
        """Parse git log output into structured commit data"""
        commits = []
        lines = log_output.strip().split('\n')
        i = 0
        #print("log lines: ", len(lines))
        
        while i < len(lines):
            if not lines[i].strip():
                i += 1
                continue
                
            # Parse commit header
            parts = lines[i].split('|')
            if len(parts) != 5:
                i += 1
                continue
                
            commit_hash, author_email, author_name, date_str, parents = parts
            #print(commit_hash)

            # Skip merge commits (have multiple parents)
            if len(parents.split()) > 1:
                #print("merge")
                i += 1
                # Skip numstat lines for merge commits
                while i + 1 < len(lines) and not lines[i + 1].strip().startswith(('commit', '')) and '|' not in lines[i + 1]:
                    i += 1
                continue
            
            # Parse date and make it timezone-naive
            try:
                #print("date: ", date_str)
                commit_date = datetime.fromisoformat(self.normalize_git_date(date_str))
                #print("no conversion error?")
                # Remove timezone info to make it naive
                if commit_date.tzinfo is not None:
                    commit_date = commit_date.replace(tzinfo=None)
                    #print("no replace error?")
            except ValueError as e:
                print(f"Error: {e}")
                i += 1
                print("date problem?")
                continue
            
            # Collect file changes
            i += 1
            file_changes = []
            while i < len(lines) and lines[i].strip() and '|' not in lines[i]:
                parts = lines[i].strip().split('\t')
                if len(parts) >= 3:
                    added, deleted, filename = parts[0], parts[1], parts[2]
                    try:
                        added_lines = int(added) if added != '-' else 0
                        deleted_lines = int(deleted) if deleted != '-' else 0
                        file_changes.append({
                            'filename': filename,
                            'added': added_lines,
                            'deleted': deleted_lines,
                            'is_source': self.is_source_file(filename)
                        })
                    except ValueError:
                        print("file change issue?")
                        pass
                i += 1
            
            commits.append({
                'hash': commit_hash,
                'author_email': author_email.lower(),
                'author_name': author_name,
                'date': commit_date,
                'file_changes': file_changes
            })
        
        return commits
    
    def classify_commit(self, commit):
        """Classify commit as AI, human, or bot"""
        author_email = commit['author_email']
        author_name = commit['author_name'].lower()
        
        # Check if it's a bot (non-AI)
        for bot in self.bot_authors:
            if bot.lower() in author_email or bot.lower() in author_name:
                return 'bot'
        
        # Check if it's AI-assisted
        for ai in self.ai_authors:
            if ai.lower() in author_email or ai.lower() in author_name:
                return 'ai'
        
        return 'human'
    
    def get_monthly_periods(self):
        """Generate monthly periods from Jan 2025 to now"""
        periods = []
        start = datetime(2025, 1, 1)
        now = datetime.now()
        
        current = start
        while current <= now:
            # Get the last day of the month
            if current.month == 12:
                next_month = current.replace(year=current.year + 1, month=1)
            else:
                next_month = current.replace(month=current.month + 1)
            
            end_of_month = next_month - timedelta(days=1)
            end_of_month = end_of_month.replace(hour=23, minute=59, second=59)
            
            periods.append({
                'name': current.strftime('-%m'),
                'start': current,
                'end': min(end_of_month, now)
            })
            
            current = next_month
        
        return periods
    
    def analyze_commits_by_period(self, commits):
        """Analyze commits grouped by monthly periods"""
        periods = self.get_monthly_periods()
        results = {}
        #print("n commits: ", len(commits))
        for period in periods:
            #print(period)
            period_commits = [
                c for c in commits 
                if period['start'] <= c['date'] <= period['end']
            ]
            #print(len(period_commits))
            
            ai_commits = []
            human_commits = []
            
            for commit in period_commits:
                commit_type = self.classify_commit(commit)
                if commit_type == 'ai':
                    ai_commits.append(commit)
                elif commit_type == 'human':
                    human_commits.append(commit)
                # Skip bot commits
            
            # Calculate metrics
            ai_count = len(ai_commits)
            human_count = len(human_commits)
            total_count = ai_count + human_count
            
            ai_frequency = ai_count / total_count if total_count > 0 else 0
            
            # Calculate churn metrics
            ai_churn = self.calculate_churn(ai_commits)
            human_churn = self.calculate_churn(human_commits)
            
            results[period['name']] = {
                'ai_commits': ai_count,
                'human_commits': human_count,
                'ai_frequency': ai_frequency,
                'ai_avg_added': ai_churn['avg_added'],
                'ai_avg_deleted': ai_churn['avg_deleted'],
                'ai_total_added': ai_churn['total_added'],
                'ai_total_deleted': ai_churn['total_deleted'],
                'human_avg_added': human_churn['avg_added'],
                'human_avg_deleted': human_churn['avg_deleted'],
                'human_total_added': human_churn['total_added'],
                'human_total_deleted': human_churn['total_deleted']
            }
        
        return results
    
    def calculate_churn(self, commits):
        """Calculate churn metrics for a list of commits"""
        if not commits:
            return {
                'avg_added': 0, 'avg_deleted': 0,
                'total_added': 0, 'total_deleted': 0
            }
        
        total_added = 0
        total_deleted = 0
        
        for commit in commits:
            commit_added = 0
            commit_deleted = 0
            
            for change in commit['file_changes']:
                if change['is_source']:
                    commit_added += change['added']
                    commit_deleted += change['deleted']
            
            total_added += commit_added
            total_deleted += commit_deleted
        
        return {
            'avg_added': total_added / len(commits),
            'avg_deleted': total_deleted / len(commits),
            'total_added': total_added,
            'total_deleted': total_deleted
        }
    
    def get_repo_url(self, repo_path):
        """Extract repository URL from git remote"""
        try:
            result = subprocess.run(
                ['git', 'remote', 'get-url', 'origin'],
                cwd=repo_path, capture_output=True, text=True, check=True
            )
            url = result.stdout.strip()
            
            # Remove personal access token if present
            if '@' in url and 'https://' in url:
                # Format: https://token@github.com/user/repo.git
                parts = url.split('@')
                if len(parts) == 2:
                    url = 'https://' + parts[1]
            
            return url
        except subprocess.CalledProcessError:
            return ''
    
    def get_github_languages(self, repo_url):
        """Get programming languages from GitHub API"""
        if not self.github_token:
            return ''
        
        try:
            # Extract owner/repo from URL
            parsed = urlparse(repo_url)
            if 'github.com' not in parsed.netloc:
                return ''
            
            path_parts = parsed.path.strip('/').split('/')
            if len(path_parts) < 2:
                return ''
            
            owner, repo = path_parts[0], path_parts[1]
            repo = repo.replace('.git', '')
            
            # Query GitHub API
            api_url = f'https://api.github.com/repos/{owner}/{repo}/languages'
            response = self.github_session.get(api_url)
            
            if response.status_code == 200:
                languages = response.json()
                # Sort by bytes of code, return top languages
                sorted_langs = sorted(languages.items(), key=lambda x: x[1], reverse=True)
                return ', '.join([lang for lang, _ in sorted_langs[:5]])  # Top 5 languages
            
        except Exception as e:
            print(f"Error getting languages for {repo_url}: {e}")
        
        return ''
    
    def analyze_all_repos(self):
        """Analyze all repositories in the directory"""
        results = []
        
        for repo_dir in self.repos_dir.iterdir():
            if not repo_dir.is_dir() or not (repo_dir / '.git').exists():
                continue
            
            print(f"Analyzing repository: {repo_dir.name}")
            
            # Get basic repo info
            repo_url = self.get_repo_url(repo_dir)
            languages = self.get_github_languages(repo_url)
            
            # Analyze commits
            commits = self.get_commit_data(repo_dir)
            period_analysis = self.analyze_commits_by_period(commits)
            
            # Prepare result row
            row = {
                'project_name': repo_dir.name,
                'project_url': repo_url,
                'programming_languages': languages
            }
            
            # Add monthly data
            for period_name, metrics in period_analysis.items():
                #print("metrics")
                print(metrics)
                suf = f"{period_name}"
                row.update({
                    f"ai_commits{suf}": metrics['ai_commits'] if metrics['ai_commits'] > 0 else '',
                    f"human_commits{suf}": metrics['human_commits'] if metrics['human_commits'] > 0 else '',
                    f"ai_freq{suf}": f"{metrics['ai_frequency']:.3f}" if metrics['ai_commits'] > 0 or metrics['human_commits'] > 0 else '',
                    f"ai_avg_add{suf}": f"{metrics['ai_avg_added']:.1f}" if metrics['ai_commits'] > 0 else '',
                    f"ai_avg_del{suf}": f"{metrics['ai_avg_deleted']:.1f}" if metrics['ai_commits'] > 0 else '',
                    f"ai_all_add{suf}": metrics['ai_total_added'] if metrics['ai_commits'] > 0 else '',
                    f"ai_all_del{suf}": metrics['ai_total_deleted'] if metrics['ai_commits'] > 0 else '',
                    f"human_avg_add{suf}": f"{metrics['human_avg_added']:.1f}" if metrics['human_commits'] > 0 else '',
                    f"human_avg_del{suf}": f"{metrics['human_avg_deleted']:.1f}" if metrics['human_commits'] > 0 else '',
                    f"human_all_add{suf}": metrics['human_total_added'] if metrics['human_commits'] > 0 else '',
                    f"human_all_del{suf}": metrics['human_total_deleted'] if metrics['human_commits'] > 0 else ''
                })
            
            results.append(row)
        
        return results
    
    def save_results_to_csv_old_order(self, results, output_file):
        """Save analysis results to CSV file"""
        if not results:
            print("No results to save")
            return
        
        # Get all possible column names
        all_columns = set()
        for row in results:
            all_columns.update(row.keys())
        
        # Sort columns logically
        base_columns = ['project_name', 'project_url', 'programming_languages']
        period_columns = sorted([col for col in all_columns if col not in base_columns])
        
        fieldnames = base_columns + period_columns
        
        with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(results)
        
        print(f"Results saved to {output_file}")

    def save_results_to_csv(self, results, output_file):
        """Save analysis results to CSV file"""
        if not results:
            print("No results to save")
            return
        
        # Get all possible column names
        all_columns = set()
        for row in results:
            all_columns.update(row.keys())
        
        # Base columns
        base_columns = ['project_name', 'project_url', 'programming_languages']
        
        # Extract period names and metric types
        period_columns = [col for col in all_columns if col not in base_columns]
        periods = sorted(set(col.split('-')[1] for col in period_columns))
        
        # Define metric order for better readability
        metric_order = [
            'ai_commits', 'human_commits', 'ai_freq',
            'ai_avg_add', 'ai_avg_del', 
            'human_avg_add', 'human_avg_del',
            'ai_all_add', 'ai_all_del',
            'human_all_add', 'human_all_del'
        ]

        
        # Group columns by metric, then by period
        ordered_period_columns = []
        for metric in metric_order:
            for period in periods:
                col_name = f"{metric}-{period}"
                if col_name in period_columns:
                    ordered_period_columns.append(col_name)
                else:
                    print(col_name)
        
        fieldnames = base_columns + ordered_period_columns
        #print("fieldnames")
        #print(fieldnames)
        #print("period columns")
        #print(period_columns)
        with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(results)
        
        print(f"Results saved to {output_file}")


def load_bots_from_csv(csv_file, column_name='botname'):
    """Load bot names from a CSV file into a list"""
    try:
        with open(csv_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            return [row[column_name].strip() for row in reader if row[column_name].strip()]
    except FileNotFoundError:
        print(f"Warning: {csv_file} not found, using empty bot list")
        return []
    except KeyError:
        print(f"Warning: Column '{column_name}' not found in {csv_file}")
        return []

def main():
    parser = argparse.ArgumentParser(description='Analyze git repositories for AI vs human commit patterns')
    parser.add_argument('repos_dir', help='Directory containing git repositories')
    parser.add_argument('--github-token', help='GitHub personal access token')
    parser.add_argument('-o','--output', default='repo_monthly_analysis.csv', help='Output CSV file')
    
    args = parser.parse_args()
    
    if not os.path.exists(args.repos_dir):
        print(f"Error: Directory {args.repos_dir} does not exist")
        return 1
    ai_authors = ["(aider)", "Claude", "Copilot", "openhands", "devin-ai-integration", "google-labs-jules", "copilot-swe-agent", "cline", "junie", "gru-agent", "cursor","gemini-code-assist", "sweep-ai", "coderabbit", "sourcery-ai","deepsource", "gpt-engineer","codegen", "Cursor Agent", "windsurf-bot","dev@fly.io"]
    bot_authors = load_bots_from_csv('bots.csv')
    token = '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'  # Optional: Set for higher rate limits
    analyzer = GitRepoAnalyzer(
        repos_dir=args.repos_dir,
        ai_authors=ai_authors,
        bot_authors=bot_authors,
        github_token=token
    )
    
    print(f"Starting analysis of repositories in {args.repos_dir}")
    print(f"AI authors: {ai_authors}")
    print(f"Bot authors: {bot_authors}")
    
    results = analyzer.analyze_all_repos()
    analyzer.save_results_to_csv(results, args.output)
    
    print(f"Analysis complete. Processed {len(results)} repositories.")
    return 0

if __name__ == '__main__':
    sys.exit(main())
