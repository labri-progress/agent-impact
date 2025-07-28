import pytest

def pytest_addoption(parser):
    """
    Adds a custom command-line option to pytest for specifying the test 
    repository directory.
    """
    parser.addoption(
        "--test-repo-path", 
        action="store", 
        default=None,
        help="Specify the base path to create test repositories in."
    )
    parser.addoption(
        "--keep-test-repo",
        action="store_true",
        default=False,
        help="If set, the test repository will not be deleted after the test run."
    )
