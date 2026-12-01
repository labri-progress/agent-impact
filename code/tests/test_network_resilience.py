"""Tests for network resilience (bead agent-impact-0fi).

Run from code/:  uv run python tests/test_network_resilience.py
"""
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils.cloning import is_retryable_clone_error
from utils.github import (
    NETWORK_ERRORS,
    is_transient_error,
    retry_with_backoff,
)


def _http_error(status: int) -> requests.exceptions.HTTPError:
    resp = requests.Response()
    resp.status_code = status
    return requests.exceptions.HTTPError(response=resp)


def test_is_transient_error():
    assert is_transient_error(requests.exceptions.ConnectionError("down"))
    assert is_transient_error(requests.exceptions.Timeout("slow"))
    assert is_transient_error(requests.exceptions.ChunkedEncodingError("cut"))
    for status in (429, 502, 503, 504):
        assert is_transient_error(_http_error(status)), status
    assert not is_transient_error(_http_error(404))
    assert not is_transient_error(_http_error(403))  # 403 w/o rate-limit text handled by token pool
    assert not is_transient_error(ValueError("nope"))
    print("ok: is_transient_error")


def test_retry_with_backoff_eventually_succeeds():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 4:
            raise requests.exceptions.ConnectionError("flaky")
        return "ok"

    t0 = time.monotonic()
    out = retry_with_backoff(flaky, deadline=30, initial_backoff=0.01, max_backoff=0.05)
    assert out == "ok" and calls["n"] == 4
    assert time.monotonic() - t0 < 5
    print("ok: retry_with_backoff retries connection errors then succeeds")


def test_retry_with_backoff_retries_http_503():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            raise _http_error(503)
        return "ok"

    assert retry_with_backoff(flaky, deadline=30, initial_backoff=0.01) == "ok"
    assert calls["n"] == 2
    print("ok: retry_with_backoff retries HTTP 503")


def test_retry_with_backoff_does_not_retry_permanent():
    calls = {"n": 0}

    def bad():
        calls["n"] += 1
        raise _http_error(404)

    try:
        retry_with_backoff(bad, deadline=30, initial_backoff=0.01)
        raise AssertionError("should have raised")
    except requests.exceptions.HTTPError as e:
        assert e.response.status_code == 404
    assert calls["n"] == 1  # no retry on permanent errors
    print("ok: no retry on permanent HTTP errors")


def test_retry_with_backoff_deadline():
    def always_down():
        raise requests.exceptions.ConnectionError("down")

    t0 = time.monotonic()
    try:
        retry_with_backoff(always_down, deadline=0.2, initial_backoff=0.05, max_backoff=0.1)
        raise AssertionError("should have raised")
    except requests.exceptions.ConnectionError:
        pass
    assert time.monotonic() - t0 < 5  # gave up around the deadline, not hanging
    print("ok: per-call deadline bounds multi-minute outages")


def test_is_retryable_clone_error():
    assert is_retryable_clone_error("fatal: unable to connect to github.com: Connection reset by peer")
    assert is_retryable_clone_error("error: RPC failed; HTTP/2 stream 1 was not closed cleanly")
    assert is_retryable_clone_error("fatal: Authentication failed") is False
    assert is_retryable_clone_error("Repository not found.") is False
    assert is_retryable_clone_error("fatal: could not resolve host: github.com")
    print("ok: is_retryable_clone_error")


if __name__ == "__main__":
    test_is_transient_error()
    test_retry_with_backoff_eventually_succeeds()
    test_retry_with_backoff_retries_http_503()
    test_retry_with_backoff_does_not_retry_permanent()
    test_retry_with_backoff_deadline()
    test_is_retryable_clone_error()
    print("all network-resilience tests passed")
