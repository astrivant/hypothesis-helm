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
    runner = Mock(return_value=subprocess.CompletedProcess([], 0, b'{"sha":"value"}', b""))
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
