from pydriller import RepositoryMining, GitRepository
from collections import defaultdict, deque
import os
import sys

def find_branch_roots(repo_path):
    """
    Returns a dictionary mapping branch names to their root commit hashes.
    """
    gr = GitRepository(repo_path)
    branches = gr.get_list_of_branches()
    branch_roots = {}

    for branch in branches:
        commits = list(RepositoryMining(repo_path, only_in_branch=branch).traverse_commits())
        if commits:
            branch_roots[branch] = commits[-1].hash  # The earliest commit in this branch
    return branch_roots

def build_branch_tree(branch_roots):
    """
    Constructs a tree where branches are connected if they share a root.
    """
    tree = defaultdict(list)
    root_parents = {}

    # Invert the mapping: commits -> branches
    for branch, root in branch_roots.items():
        root_parents.setdefault(root, []).append(branch)

    # Build tree based on shared ancestry
    used = set()
    for branch, root in branch_roots.items():
        parent_branch = None
        for other_branch, other_root in branch_roots.items():
            if branch == other_branch:
                continue
            if root.startswith(other_root[:8]):
                parent_branch = other_branch
                break
        if parent_branch:
            tree[parent_branch].append(branch)
            used.add(branch)
        else:
            tree[None].append(branch)  # Top-level branches

    return tree

def print_tree(tree, node=None, prefix=""):
    """
    Recursively prints the branch tree in ASCII.
    """
    children = tree.get(node, [])
    for i, child in enumerate(sorted(children)):
        is_last = (i == len(children) - 1)
        connector = "└── " if is_last else "├── "
        print(prefix + connector + child)
        extension = "    " if is_last else "│   "
        print_tree(tree, child, prefix + extension)

def main(repo_path):
    if not os.path.isdir(repo_path):
        print(f"Invalid path: {repo_path}")
        return

    print(f"\nAnalyzing Git repo at: {repo_path}")
    branch_roots = find_branch_roots(repo_path)
    tree = build_branch_tree(branch_roots)

    print("\nBranch Tree:\n")
    print_tree(tree)

if __name__ == "__main__":
    repo_path = sys.argv[1] if len(sys.argv) > 1 else "."
    main(repo_path)

