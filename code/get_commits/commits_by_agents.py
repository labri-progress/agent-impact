from collections import defaultdict
from datetime import datetime
from typing import Generator
from pydriller import Repository, Commit


def __parse_co_author(line: str) -> tuple[str, str]:
    parts = line.split("<")
    name = parts[0].strip(" ><")
    mail = parts[1].strip(" ><")
    return name, mail


def parse_other_authors(commit_message: str) -> list[tuple[str, str]]:
    """
    Takes a commit message and returns the list of co-authors (name, mail).

    See <https://docs.github.com/en/pull-requests/committing-changes-to-your-project/creating-and-editing-commits/creating-a-commit-with-multiple-authors>
    """
    out = []
    for line in commit_message.splitlines()[::-1]:
        if line.strip().startswith("Co-authored-by:"):
            out.append(__parse_co_author(line[line.find("by:") + len("by:") :]))
        else:
            break
    return out


def message_prefix_filter(prefix: str, tag: str):
    def accept(commit: Commit) -> tuple[bool, str]:
        message: str = commit.msg
        return message.startswith(prefix), tag

    return accept


def authors_filter(coauthors: list[str]):
    def accept(commit: Commit) -> tuple[bool, str]:
        message: str = commit.msg
        co_authors = parse_other_authors(message)
        authors = [commit.author] + commit.co_authors
        for target in coauthors:
            if isinstance(target, tuple):
                target, tag = target
            else:
                tag = target
            if any(author.name.lower() == target.lower() for author in authors):
                return True, tag
            if any(name.lower() == target.lower() for name, mail in co_authors):
                return True, tag
        return False, None

    return accept


def get_commits_by_filters(
    repository: str,
    filters: list,
    since: datetime = datetime(2025, 3, 1),
    **kwargs
) -> Generator[tuple[str, Commit], None, None]:
    """
    Produces the list of commits of main branch that matches filter.
    filters is a list of (Commit -> (bool, str)) functions, if the filter returns true, then the commit is yielded with the str returned by the filter.
    """
    delayed_commits = defaultdict(list)
    main_branch = None
    possibles = None
    for commit in Repository(
        repository, since=since, **kwargs
    ).traverse_commits():
        if not commit.in_main_branch:
            continue
        if main_branch is None:
            for branch in commit.branches:
                delayed_commits[branch].append(commit)
            if possibles is None:
                possibles = commit.branches
            else:
                possibles = possibles.intersection(commit.branches)
            if len(possibles) == 1:
                main_branch = list(possibles).pop()
            
            for commit in delayed_commits[main_branch]:
                for accept in filters:
                    accepted, tag = accept(commit)
                    if accepted:
                        yield tag, commit
            del delayed_commits
        else:
            if main_branch in commit.branches:
                for accept in filters:
                    accepted, tag = accept(commit)
                    if accepted:
                        yield tag, commit