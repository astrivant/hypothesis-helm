"""
Publish a generated Git tree through the verified GitHub bot API.

The authenticated GitHub App creates the commit. A successful command prints its
object ID after a forward-only ref update; INFO diagnostics use stderr.
"""

from __future__ import annotations

import argparse
import base64
import json
import logging
import re
import subprocess
import time
from http import HTTPStatus
from pathlib import Path
from urllib.parse import quote

from attrs import frozen

from hypothesis_helm.environment import env
from hypothesis_helm.exceptions.publication import ConcurrentUpdate, PublicationError

__all__ = ("FileChange", "main", "publish")

OBJECT_ID = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})\Z")
MAX_REQUEST_BYTES = 40 * 1024 * 1024
MAX_TREE_BYTES = 8 * 1024 * 1024
MAX_RETRY_WAIT = 120
LOGGER = logging.getLogger(__name__)


@frozen
class FileChange:
    """
    Retain the exact regular-file change from a local Git tree.

    Attributes:
        path (str): Repository-relative UTF-8 path.
        mode (str): Preserved executable or ordinary file mode.
        oid (str | None): New blob identity, or None for a deletion.
        content (bytes | None): Exact new bytes, or None for a deletion.
    """

    path: str
    mode: str
    oid: str | None
    content: bytes | None


def _git(checkout: Path, *arguments: str) -> bytes:
    """
    Read or validate local Git state without modifying the working tree.

    Args:
        checkout (Path): Owned Git checkout.
        *arguments (str): Git arguments in their native order.

    Returns:
        bytes: Exact command output.

    Raises:
        subprocess.CalledProcessError: Git rejects the selected input.
        subprocess.TimeoutExpired: Local Git exceeds its bounded deadline.
    """
    return subprocess.run(["git", "-C", str(checkout), *arguments], env=env, check=True, capture_output=True, timeout=30).stdout


def _field(value: object, name: str) -> object:
    """
    Read a required field from a provider object.

    Args:
        value (object): Decoded provider value.
        name (str): Required field name.

    Returns:
        object: Field value for subsequent domain validation.

    Raises:
        PublicationError: The provider object or required field is absent.
    """
    if not isinstance(value, dict) or name not in value:
        raise PublicationError(f"GitHub response lacks {name}")
    result: object = value[name]
    return result


def _oid(value: object) -> str:
    """
    Validate a Git object identity.

    Args:
        value (object): Candidate provider or local identity.

    Returns:
        str: Lowercase SHA-1 or SHA-256 identity.

    Raises:
        PublicationError: The value has an unsupported identity shape.
    """
    if not isinstance(value, str) or OBJECT_ID.fullmatch(value) is None:
        raise PublicationError("Invalid Git object identity")
    return value


@frozen
class ApiResponse:
    """
    Retain the provider metadata needed for bounded diagnostics and backoff.

    Attributes:
        status (int | None): Parsed HTTP status, or None after a transport failure.
        headers (dict[str, str]): Lowercase response headers, kept in memory.
        body (object): Decoded JSON response, kept out of diagnostics.
    """

    status: int | None
    headers: dict[str, str]
    body: object


def _response(output: bytes) -> ApiResponse:
    """
    Separate included HTTP headers from a bounded GitHub response.

    Args:
        output (bytes): Native CLI stdout including response headers.

    Returns:
        ApiResponse: Final response metadata with an optional decoded body.

    Raises:
        PublicationError: The response exceeds the supported memory bound or has malformed headers.
    """
    if len(output) > MAX_REQUEST_BYTES:
        raise PublicationError("GitHub response exceeds 40 MiB")
    status = None
    headers: dict[str, str] = {}
    while output.startswith(b"HTTP/"):
        separator = b"\r\n\r\n" if b"\r\n\r\n" in output else b"\n\n"
        block, found, output = output.partition(separator)
        if not found:
            raise PublicationError("GitHub returned incomplete HTTP headers")
        lines = block.decode("ascii").splitlines()
        fields = lines[0].split()
        if len(fields) < 2 or len(fields[1]) != 3 or not fields[1].isdigit():
            raise PublicationError("GitHub returned an invalid HTTP status")
        status = int(fields[1])
        if not 100 <= status <= 599:
            raise PublicationError("GitHub returned an invalid HTTP status")
        headers = {}
        for line in lines[1:]:
            key, separator_text, value = line.partition(":")
            if separator_text:
                headers[key.strip().lower()] = value.strip()
    try:
        body: object = json.loads(output)
    except (ValueError, UnicodeError):
        body = None
    return ApiResponse(status, headers, body)


def _category(response: ApiResponse) -> str:
    """
    Classify provider failures without emitting response bodies or request fields.

    Args:
        response (ApiResponse): Parsed provider response.

    Returns:
        str: Bounded diagnostic category.
    """
    message = response.body.get("message") if isinstance(response.body, dict) else None
    if response.status == HTTPStatus.TOO_MANY_REQUESTS or (
        response.status == HTTPStatus.FORBIDDEN and isinstance(message, str) and "rate limit" in message.lower()
    ):
        return "rate-limit"
    if response.status is None:
        return "transport"
    if response.status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN):
        return "authorization"
    if response.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
        return "provider"
    return "request"


def _pause(seconds: float) -> None:
    """
    Keep writes serial and allow signal-interruptible provider backoff.

    Args:
        seconds (float): Validated bounded wait in seconds.

    Returns:
        None: The caller continues after the requested interval.
    """
    time.sleep(seconds)


def _retry_delay(response: ApiResponse, attempt: int, now: float) -> float | None:
    """
    Honor GitHub retry headers within a finite retry budget.

    Args:
        response (ApiResponse): Failed provider response.
        attempt (int): Zero-based completed attempt.
        now (float): Explicit UTC epoch used to interpret reset headers.

    Returns:
        float | None: Required wait, or None for a permanent or over-budget failure.
    """
    if attempt >= 2:
        return None
    category = _category(response)
    if category == "rate-limit":
        retry = response.headers.get("retry-after", "")
        reset = response.headers.get("x-ratelimit-reset", "")
        delay = float(retry) if retry.isdigit() and len(retry) <= 10 else 60.0 * 2**attempt
        if response.headers.get("x-ratelimit-remaining") == "0" and reset.isdigit() and len(reset) <= 12:
            delay = max(delay, float(reset) - now)
        return max(1.0, delay) if delay <= MAX_RETRY_WAIT else None
    if category == "provider":
        return float(2 ** (attempt + 1))
    return None


def _request(
    repository: str, route: str, payload: dict[str, object] | None = None, *, method: str = "GET", token: str | None = None
) -> object:
    """
    Use GitHub's authenticated CLI for one bounded API operation.

    Args:
        repository (str): Explicit owner/repository destination.
        route (str): Git API route below the repository.
        payload (dict[str, object] | None): JSON request fields, or None for reads.
        method (str): HTTP method for this operation.
        token (str | None): Optional reference-update credential; object creation retains the workflow bot.

    Returns:
        object: Decoded response, with credentials excluded from diagnostics.

    Raises:
        PublicationError: The request fails, exceeds the request bound or returns invalid JSON.
        subprocess.TimeoutExpired: The provider operation exceeds 60 seconds.
    """
    command = ["gh", "api", "--include", "--method", method, f"repos/{repository}/git/{route}"]
    body = None if payload is None else json.dumps(payload).encode()
    if body is not None:
        if len(body) > MAX_REQUEST_BYTES:
            raise PublicationError("Generated Git API request exceeds 40 MiB")
        command.extend(["--input", "-"])
    LOGGER.debug("Executing one bounded GitHub %s operation", method)
    child_env = dict(env)
    child_env.pop("BENCHMARK_PUBLISH_TOKEN", None)
    if token is not None:
        child_env["GH_TOKEN"] = token
    # Data-object creation is content-addressed; reference writes retain their separate acknowledgement protocol.
    retryable = method == "GET" or (method == "POST" and route in {"blobs", "trees"})
    for attempt in range(3):
        if method != "GET":
            _pause(1.0)
        result = subprocess.run(command, input=body, env=child_env, capture_output=True, timeout=60, check=False)
        response = _response(result.stdout)
        if result.returncode == 0:
            if response.status is None or response.body is None:
                raise PublicationError("GitHub returned an incomplete HTTP/JSON response")
            return response.body
        delay = _retry_delay(response, attempt, time.time()) if retryable else None
        operation = route.split("/", 1)[0]
        operation = operation if operation in {"blobs", "trees", "commits", "ref", "refs"} else "object"
        if delay is None:
            remaining = response.headers.get("x-ratelimit-remaining", "")
            remaining = remaining if remaining.isdigit() and len(remaining) <= 10 else "unknown"
            raise PublicationError(
                f"GitHub {method} {operation} failed: HTTP {response.status or 'unavailable'}; "
                f"category={_category(response)}; remaining={remaining}; exit={result.returncode}"
            )
        LOGGER.info("Retrying GitHub %s %s after %s: wait=%.0fs attempt=%s/3", method, operation, _category(response), delay, attempt + 1)
        _pause(delay)
    raise PublicationError("GitHub request exhausted its bounded attempt budget")


def _changes(checkout: Path, parent: str, commit: str) -> tuple[FileChange, ...]:
    """
    Extract regular-file updates while preserving binary bytes and modes.

    Args:
        checkout (Path): Owned Git checkout.
        parent (str): Expected remote parent.
        commit (str): Local generated-only draft.

    Returns:
        tuple[FileChange, ...]: Stable path-ordered additions, edits and deletions.

    Raises:
        PublicationError: A change uses a symlink, submodule or unexpected raw record.
        UnicodeError: A changed path lacks UTF-8 encoding.
    """
    records = _git(checkout, "diff-tree", "-r", "--no-commit-id", "--raw", "-z", "--no-renames", parent, commit).split(b"\0")
    if records[-1] != b"" or len(records) % 2 != 1:
        raise PublicationError("Malformed generated Git changes")
    selected = []
    for index in range(0, len(records) - 1, 2):
        parts = records[index].decode().split()
        if len(parts) != 5 or not parts[0].startswith(":") or parts[4] not in {"A", "M", "D"}:
            raise PublicationError("Unsupported generated Git change")
        mode = parts[0][1:] if parts[4] == "D" else parts[1]
        if mode not in {"100644", "100755"}:
            raise PublicationError("Generated publication requires regular files")
        path = records[index + 1].decode()
        deleted = parts[4] == "D"
        selected.append(
            FileChange(path, mode, None if deleted else _oid(parts[3]), None if deleted else _git(checkout, "show", f"{commit}:{path}"))
        )
    return tuple(sorted(selected, key=lambda change: change.path))


def publish(checkout: Path, repository: str, branch: str, parent: str, commit: str, *, reference_token: str | None = None) -> str:
    """
    Create and verify a bot commit before a forward-only branch update.

    Args:
        checkout (Path): Owned generated-output checkout.
        repository (str): Owner/repository authenticated by the caller's GitHub App.
        branch (str): Existing publication branch.
        parent (str): Expected current branch identity.
        commit (str): Local draft containing the fully merged generated outputs.
        reference_token (str | None): Existing protected-branch publisher credential, restricted to ref operations.

    Returns:
        str: Published verified commit identity.

    Raises:
        PublicationError: Tree identity, signature or an API operation fails validation.
        ConcurrentUpdate: Another writer advances the branch before publication.
    """
    parent, commit = _oid(parent), _oid(commit)
    if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository) is None:
        raise PublicationError("Provide an explicit owner/repository")
    _git(checkout, "check-ref-format", f"refs/heads/{branch}")
    ref = f"ref/heads/{quote(branch, safe='/')}"
    if _oid(_field(_field(_request(repository, ref), "object"), "sha")) != parent:
        raise ConcurrentUpdate("Publication branch advanced")
    parent_tree = _oid(_git(checkout, "rev-parse", f"{parent}^{{tree}}").decode().strip())
    if _oid(_field(_field(_request(repository, f"commits/{parent}"), "tree"), "sha")) != parent_tree:
        raise PublicationError("Remote parent tree differs from the selected source")

    # Upload exact changed blobs; the API reconstructs the local draft tree.
    selected = _changes(checkout, parent, commit)
    if not selected:
        raise PublicationError("Generated draft contains no regular-file changes")
    entries: list[dict[str, object]] = []
    encoded_bytes = 0
    current_tree = parent_tree
    batches = 0
    LOGGER.info("Preparing %s generated file changes in bounded tree batches", len(selected))
    for index, change in enumerate(selected, start=1):
        entry: dict[str, object] = {"path": change.path, "mode": change.mode, "type": "blob", "sha": None}
        if change.content is not None:
            # UTF-8 content can enter the tree request directly; binary and large entries retain exact blob verification.
            try:
                content = change.content.decode("utf-8")
            except UnicodeError:
                content = None
            candidate: dict[str, object] = {"path": change.path, "mode": change.mode, "type": "blob", "content": content}
            if content is not None and len(json.dumps(candidate).encode()) <= MAX_TREE_BYTES:
                entry = candidate
            else:
                response = _request(
                    repository, "blobs", {"content": base64.b64encode(change.content).decode("ascii"), "encoding": "base64"}, method="POST"
                )
                blob = _oid(_field(response, "sha"))
                if blob != change.oid:
                    raise PublicationError("Uploaded blob differs from the generated bytes")
                entry["sha"] = blob
        size = len(json.dumps(entry).encode()) + 2
        if entries and encoded_bytes + size > MAX_TREE_BYTES:
            tree = _request(repository, "trees", {"base_tree": current_tree, "tree": entries}, method="POST")
            current_tree = _oid(_field(tree, "sha"))
            batches += 1
            LOGGER.info("Uploaded tree batch %s; processed=%s/%s changes", batches, index - 1, len(selected))
            entries, encoded_bytes = [], 0
        entries.append(entry)
        encoded_bytes += size
    tree = _request(repository, "trees", {"base_tree": current_tree, "tree": entries}, method="POST")
    batches += 1
    expected_tree = _oid(_git(checkout, "rev-parse", f"{commit}^{{tree}}").decode().strip())
    if _oid(_field(tree, "sha")) != expected_tree:
        raise PublicationError("Uploaded tree differs from the generated draft")
    LOGGER.info("Verified complete generated tree after %s batches", batches)

    # Omitting human author/committer overrides lets the App own its verified commit.
    message = _git(checkout, "show", "-s", "--format=%B", commit).decode().rstrip("\n")
    created = _request(repository, "commits", {"tree": expected_tree, "parents": [parent], "message": message}, method="POST")
    published = _oid(_field(created, "sha"))
    verification = _field(created, "verification")
    if _field(verification, "verified") is not True or _field(verification, "reason") != "valid":
        raise PublicationError("GitHub App commit verification is required before publication")
    if _oid(_field(_field(created, "tree"), "sha")) != expected_tree:
        raise PublicationError("Verified commit has an unexpected tree")
    parents = _field(created, "parents")
    if not isinstance(parents, list) or len(parents) != 1 or _oid(_field(parents[0], "sha")) != parent:
        raise PublicationError("Verified commit has an unexpected parent")
    LOGGER.info("Verified generated commit for %s changed files", len(entries))

    _advance(repository, branch, parent, published, reference_token=reference_token)
    return published


def _advance(repository: str, branch: str, parent: str, published: str, *, reference_token: str | None = None) -> None:
    """
    Update one reference and reconcile ambiguous acknowledgements through reads.

    Args:
        repository (str): Explicit publication destination.
        branch (str): Existing publication branch.
        parent (str): Expected prior branch identity.
        published (str): Already verified generated commit identity.
        reference_token (str | None): Existing protected-branch credential, or None for the workflow bot.

    Returns:
        None: The response or a follow-up read proves the expected publication.

    Raises:
        PublicationError: The acknowledgement is invalid or the unchanged ref leaves a failed request unresolved.
        ConcurrentUpdate: Another writer advanced the selected reference.
        subprocess.TimeoutExpired: A timed-out write remains unacknowledged.
    """
    selected = quote(branch, safe="/")
    try:
        updated = _request(repository, f"refs/heads/{selected}", {"sha": published, "force": False}, method="PATCH", token=reference_token)
    except (PublicationError, subprocess.TimeoutExpired) as error:
        actual = _oid(_field(_field(_request(repository, f"ref/heads/{selected}", token=reference_token), "object"), "sha"))
        if actual == published:
            return
        if actual != parent:
            raise ConcurrentUpdate("Publication branch advanced") from error
        raise
    if _oid(_field(_field(updated, "object"), "sha")) != published:
        raise PublicationError("GitHub returned an unexpected publication identity")


def main() -> int:
    """
    Expose generated-tree publication with machine-readable stdout.

    Returns:
        int: Zero on publication, 75 for a concurrent advance, or one on failure.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--debug", action="store_true", help="Enable bounded diagnostic logging on stderr")
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--parent", required=True)
    parser.add_argument("--commit", required=True)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if arguments.debug else logging.INFO, format="%(levelname)s: %(message)s")
    LOGGER.info("Starting verified generated-tree publication")
    try:
        result = publish(
            arguments.checkout,
            arguments.repository,
            arguments.branch,
            arguments.parent,
            arguments.commit,
            reference_token=env.get("BENCHMARK_PUBLISH_TOKEN") or None,
        )
    except ConcurrentUpdate as error:
        LOGGER.info("%s", error)
        return 75
    except PublicationError as error:
        LOGGER.error("Generated-tree publication failed: %s", error)
        return 1
    except (OSError, subprocess.SubprocessError, UnicodeError):
        LOGGER.error("Generated-tree publication failed during a bounded local/provider operation")
        return 1
    LOGGER.info("Verified generated-tree publication completed")
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
