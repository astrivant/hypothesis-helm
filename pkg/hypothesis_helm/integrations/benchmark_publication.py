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
from pathlib import Path
from urllib.parse import quote

from attrs import frozen

from hypothesis_helm.environment import env
from hypothesis_helm.exceptions.publication import ConcurrentUpdate, PublicationError

__all__ = ("FileChange", "main", "publish")

OBJECT_ID = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})\Z")
MAX_REQUEST_BYTES = 40 * 1024 * 1024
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
    return subprocess.run(["git", "-C", str(checkout), *arguments], check=True, capture_output=True, timeout=30).stdout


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
    command = ["gh", "api", "--method", method, f"repos/{repository}/git/{route}"]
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
    result = subprocess.run(command, input=body, env=child_env, capture_output=True, timeout=60, check=False)
    if result.returncode:
        raise PublicationError(f"GitHub {method} operation failed (exit {result.returncode})")
    try:
        response: object = json.loads(result.stdout)
    except (ValueError, UnicodeError) as error:
        raise PublicationError("GitHub returned invalid JSON") from error
    return response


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
    for change in selected:
        blob = None
        if change.content is not None:
            response = _request(
                repository, "blobs", {"content": base64.b64encode(change.content).decode("ascii"), "encoding": "base64"}, method="POST"
            )
            blob = _oid(_field(response, "sha"))
            if blob != change.oid:
                raise PublicationError("Uploaded blob differs from the generated bytes")
        entries.append({"path": change.path, "mode": change.mode, "type": "blob", "sha": blob})
    expected_tree = _oid(_git(checkout, "rev-parse", f"{commit}^{{tree}}").decode().strip())
    tree = _request(repository, "trees", {"base_tree": parent_tree, "tree": entries}, method="POST")
    if _oid(_field(tree, "sha")) != expected_tree:
        raise PublicationError("Uploaded tree differs from the generated draft")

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
