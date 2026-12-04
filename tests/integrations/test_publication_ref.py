"""
Verify ambiguous generated-output writes without repeating mutations.
"""

from __future__ import annotations

import json
import logging
import subprocess
from unittest.mock import Mock, call

import pytest
from hypothesis_helm.exceptions.publication import ConcurrentUpdate, PublicationError
from hypothesis_helm.integrations import benchmark_publication as publication


@pytest.mark.parametrize("failure", [PublicationError("transport"), subprocess.TimeoutExpired("synthetic-gh", 60)])
def test_acknowledgement_loss_requires_one_write_and_one_read(monkeypatch: pytest.MonkeyPatch, failure: Exception) -> None:
    """
    Accept an already applied reference update through independent read evidence.

    Args:
        monkeypatch (pytest.MonkeyPatch): Replace the provider boundary.
        failure (Exception): Lost acknowledgement represented by a provider error or deadline.

    Returns:
        None: Exactly one mutation and one read establish publication.
    """
    parent, generated = "1" * 40, "2" * 40
    api = Mock(side_effect=[failure, {"object": {"sha": generated}}])
    monkeypatch.setattr(publication, "_request", api)
    publication._advance("example/charts", "study", parent, generated)
    assert api.call_args_list == [
        call("example/charts", "refs/heads/study", {"sha": generated, "force": False}, method="PATCH", token=None),
        call("example/charts", "ref/heads/study", token=None),
    ]


@pytest.mark.parametrize("observed", ["1" * 40, "3" * 40])
def test_ambiguous_write_preserves_failure_or_concurrent_advance(monkeypatch: pytest.MonkeyPatch, observed: str) -> None:
    """
    Preserve unresolved failure and concurrent ownership after an ambiguous response.

    Args:
        monkeypatch (pytest.MonkeyPatch): Replace the provider boundary.
        observed (str): Unchanged or independently advanced branch identity.

    Returns:
        None: The original failure or explicit concurrent-change diagnostic remains visible.
    """
    failure = PublicationError("transport")
    api = Mock(side_effect=[failure, {"object": {"sha": observed}}])
    monkeypatch.setattr(publication, "_request", api)
    expected = PublicationError if observed == "1" * 40 else ConcurrentUpdate
    with pytest.raises(expected) as result:
        publication._advance("example/charts", "study", "1" * 40, "2" * 40)
    assert result.value is failure if observed == "1" * 40 else result.value.__cause__ is failure
    assert api.call_count == 2


def test_reference_credential_is_scoped_to_child_reference_requests(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """
    Preserve bot object ownership while restricting the existing publisher credential to a child environment.

    Args:
        monkeypatch (pytest.MonkeyPatch): Replace the authenticated provider process and central snapshot.
        caplog (pytest.LogCaptureFixture): Capture bounded debug diagnostics.

    Returns:
        None: Credentials stay out of arguments, payloads, logs and shared snapshot mutations.
    """
    snapshot = {"GH_TOKEN": "synthetic-bot", "PATH": "/synthetic/bin", "BENCHMARK_PUBLISH_TOKEN": "synthetic-publisher"}
    monkeypatch.setattr(publication, "env", snapshot)
    monkeypatch.setattr(publication, "_pause", Mock())
    runner = Mock(return_value=subprocess.CompletedProcess([], 0, b'HTTP/2.0 200 OK\r\n\r\n{"sha":"value"}', b""))
    monkeypatch.setattr(publication.subprocess, "run", runner)
    with caplog.at_level(logging.DEBUG, logger=publication.__name__):
        publication._request("example/charts", "commits", {"message": "generated"}, method="POST")
        publication._request(
            "example/charts", "refs/heads/main", {"sha": "value", "force": False}, method="PATCH", token="synthetic-publisher"
        )
    creation, reference = runner.call_args_list
    assert creation.kwargs["env"]["GH_TOKEN"] == "synthetic-bot"
    assert reference.kwargs["env"]["GH_TOKEN"] == "synthetic-publisher"
    assert snapshot["GH_TOKEN"] == "synthetic-bot"
    assert "BENCHMARK_PUBLISH_TOKEN" not in creation.kwargs["env"]
    assert "BENCHMARK_PUBLISH_TOKEN" not in reference.kwargs["env"]
    assert "synthetic-publisher" not in str(reference.args)
    assert "synthetic-publisher" not in str(json.loads(reference.kwargs["input"]))
    assert "synthetic-publisher" not in caplog.text
    assert "synthetic-bot" not in caplog.text


def test_reference_recovery_uses_the_selected_publisher(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Carry the existing publisher through a lost acknowledgement and its independent read.

    Args:
        monkeypatch (pytest.MonkeyPatch): Replace the provider request boundary.

    Returns:
        None: Only the two reference operations receive the selected credential.
    """
    generated = "2" * 40
    api = Mock(side_effect=[PublicationError("transport"), {"object": {"sha": generated}}])
    monkeypatch.setattr(publication, "_request", api)
    publication._advance("example/charts", "main", "1" * 40, generated, reference_token="synthetic-publisher")
    assert api.call_args_list == [
        call("example/charts", "refs/heads/main", {"sha": generated, "force": False}, method="PATCH", token="synthetic-publisher"),
        call("example/charts", "ref/heads/main", token="synthetic-publisher"),
    ]


@pytest.mark.parametrize("status", [401, 403, 404, 422])
def test_permanent_api_failure_is_redacted_and_stops_once(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    status: int,
) -> None:
    """
    Preserve useful HTTP diagnostics while excluding arbitrary provider payloads and tokens.

    Args:
        monkeypatch (pytest.MonkeyPatch): Replace only the provider process and pacing boundary.
        caplog (pytest.LogCaptureFixture): Capture operational diagnostics.
        status (int): Permanent provider error status.

    Returns:
        None: One request fails with a bounded category and zero response-body disclosure.
    """
    body = json.dumps({"message": "synthetic-private-response", "token": "synthetic-private-token"}).encode()
    output = f"HTTP/2.0 {status} Error\r\nX-RateLimit-Remaining: 20\r\n\r\n".encode() + body
    runner = Mock(return_value=subprocess.CompletedProcess([], 1, output, b"synthetic-private-stderr"))
    monkeypatch.setattr(publication.subprocess, "run", runner)
    monkeypatch.setattr(publication, "_pause", Mock())
    with caplog.at_level(logging.DEBUG, logger=publication.__name__), pytest.raises(PublicationError) as error:
        publication._request("example/charts", "blobs", {"content": "synthetic-private-request"}, method="POST")
    assert f"HTTP {status}" in str(error.value)
    assert "remaining=20" in str(error.value)
    assert runner.call_count == 1
    assert "synthetic-private" not in str(error.value) + caplog.text


@pytest.mark.parametrize(("status", "headers", "expected_delay"), [(429, "Retry-After: 2\r\n", 2.0), (503, "", 2.0)])
def test_content_addressed_requests_use_bounded_backoff(
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    headers: str,
    expected_delay: float,
) -> None:
    """
    Retry rejected or transient data-object requests with deterministic pacing.

    Args:
        monkeypatch (pytest.MonkeyPatch): Replace provider responses and observed waits.
        status (int): Initial transient response.
        headers (str): Explicit retry metadata.
        expected_delay (float): Required bounded delay.

    Returns:
        None: The second response succeeds after one backoff and each write is paced.
    """
    failed = f"HTTP/2.0 {status} Error\r\n{headers}\r\n".encode() + b'{"message":"synthetic failure"}'
    success = b'HTTP/2.0 201 Created\r\n\r\n{"sha":"value"}'
    runner = Mock(side_effect=[subprocess.CompletedProcess([], 1, failed, b""), subprocess.CompletedProcess([], 0, success, b"")])
    pause = Mock()
    monkeypatch.setattr(publication.subprocess, "run", runner)
    monkeypatch.setattr(publication, "_pause", pause)
    assert publication._request("example/charts", "trees", {"tree": []}, method="POST") == {"sha": "value"}
    assert runner.call_count == 2
    assert pause.call_args_list == [call(1.0), call(expected_delay), call(1.0)]


def test_rate_limit_wait_budget_and_attempt_limit() -> None:
    """
    Respect primary reset deadlines and stop when a wait exceeds the finite budget.

    Returns:
        None: Header-directed waits and exponential secondary delays retain explicit stopping conditions.
    """
    response = publication.ApiResponse(403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "2000"}, {"message": "rate limit"})
    assert publication._retry_delay(response, 0, 1000.0) is None
    secondary = publication.ApiResponse(403, {}, {"message": "secondary rate limit"})
    assert publication._retry_delay(secondary, 0, 1000.0) == 60.0
    assert publication._retry_delay(secondary, 1, 1000.0) == 120.0
    assert publication._retry_delay(secondary, 2, 1000.0) is None


def test_header_parser_retains_final_response_without_payload_logging() -> None:
    """
    Accept native header styles and preserve the final response after a redirect envelope.

    Returns:
        None: Parsed metadata and body remain distinct from diagnostics.
    """
    response = publication._response(b'HTTP/1.1 302 Redirect\r\n\r\nHTTP/2.0 200 OK\nX-RateLimit-Remaining: 5\n\n{"sha":"value"}')
    assert response.status == 200
    assert response.headers == {"x-ratelimit-remaining": "5"}
    assert response.body == {"sha": "value"}
    with pytest.raises(PublicationError, match="invalid HTTP status"):
        publication._response(b"HTTP/2.0 999 Invalid\n\n{}")
