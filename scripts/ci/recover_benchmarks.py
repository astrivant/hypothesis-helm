"""
Recover authenticated benchmark publication archives in a disposable CI checkout.

GitHub's pinned download action verifies complete archive digests. This adapter
binds their retained evidence to an unchanged measured implementation before
copying publication files. The caller owns the fresh checkout and its artifacts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import subprocess
from pathlib import Path, PurePosixPath

from attrs import frozen
from cattrs import Converter

LOGGER = logging.getLogger(__name__)
ALLOWED_CHANGES = frozenset(
    {
        ".github/pr-benchmarks.sh",
        ".github/CODEOWNERS",
        ".pre-commit-config.yaml",
        ".github/workflows/ci.yml",
        ".github/workflows/stage-benchmark-recovery.yml",
        "scripts/ci/recover_benchmarks.py",
        "tests/integrations/test_benchmark_publication.py",
        "tests/integrations/test_publication_ref.py",
        "tests/integrations/fixtures/benchmark-gh",
        "pkg/hypothesis_helm/integrations/benchmark_publication.py",
        "pkg/hypothesis_helm/tests/integrations/test_workflows.py",
        "pkg/hypothesis_helm/tests/integrations/test_pr_benchmarks.py",
        "tests/integrations/fixtures/benchmark-poetry",
        "docs/benchmarking/refresh.md",
    }
)
PUBLICATION_ADAPTER = "pkg/hypothesis_helm/integrations/benchmark_publication.py"
PUBLISHED_JSON = frozenset(
    {
        "studies/backend-comparison/workload.json",
        "studies/backend-comparison/measurements.json",
        "studies/flamegraphs/resources/rankings.json",
    }
)


@frozen
class WorkflowRepository:
    """
    Identify the owning source repository returned by GitHub.

    Attributes:
        full_name (str): Repository owner and project path.
    """

    full_name: str


@frozen
class WorkflowRun:
    """
    Retain the provider fields governing reuse of a completed measurement run.

    Attributes:
        id (int): Immutable workflow run identifier.
        event (str): Trigger that selected the measured source.
        path (str): Workflow entrypoint.
        status (str): Execution lifecycle state.
        conclusion (str): Completed execution outcome.
        head_branch (str): Source branch selected at dispatch.
        head_sha (str): Immutable measured source revision.
        repository (WorkflowRepository): Owning workflow repository.
        head_repository (WorkflowRepository): Owning source repository.
    """

    id: int
    event: str
    path: str
    status: str
    conclusion: str
    head_branch: str
    head_sha: str
    repository: WorkflowRepository
    head_repository: WorkflowRepository


@frozen
class MeasurementProof:
    """
    Retain validated producer counts and publication path inventories.

    Attributes:
        verified_benchmark_artifacts (int): Verified generated study files.
        verified_cached_measurements (int): Verified retained raw measurements.
        measured_source_files_unchanged (int): Verified frozen source files.
        editorially_updated_readmes (dict[str, dict[str, str]]): Final editorial digest substitutions.
        superseded_profile_artifacts (list[str]): Prior profiles explicitly replaced by this run.
    """

    verified_benchmark_artifacts: int
    verified_cached_measurements: int
    measured_source_files_unchanged: int
    editorially_updated_readmes: dict[str, dict[str, str]]
    superseded_profile_artifacts: list[str]


CONVERTER = Converter(detailed_validation=False)


def mapping(value: object) -> dict[str, object]:
    """
    Require a string-keyed object at an artifact boundary.

    Args:
        value (object): Parsed JSON value.

    Returns:
        dict[str, object]: Independent mapping retaining validated keys.
    """
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ValueError("Expected an object with string keys")
    return {str(key): item for key, item in value.items()}


def load(path: Path) -> dict[str, object]:
    """
    Read bounded retained metadata without following a symlink.

    Args:
        path (Path): Caller-owned metadata file.

    Returns:
        dict[str, object]: Decoded metadata object.
    """
    if path.is_symlink() or path.stat().st_size > 5 * 1024 * 1024:
        raise ValueError("Metadata requires a regular file within five MiB")
    return mapping(json.loads(path.read_bytes()))


def git(checkout: Path, *arguments: str) -> str:
    """
    Read one bounded source observation in the owned checkout.

    Args:
        checkout (Path): Existing CI checkout.
        *arguments (str): Native Git arguments in order.

    Returns:
        str: Exact Git text output.
    """
    return subprocess.run(["git", "-C", str(checkout), *arguments], capture_output=True, text=True, check=True, timeout=30).stdout


def source(checkout: Path, record: Path, repository: str, branch: str, head: str, run_id: int) -> str:
    """
    Bind a completed same-repository refresh to an unchanged measured implementation.

    Args:
        checkout (Path): Fresh owned checkout at the publishing revision.
        record (Path): Authenticated GitHub workflow-run metadata.
        repository (str): Explicit owning repository.
        branch (str): Current publication branch.
        head (str): Immutable source used by the recovery workflow.
        run_id (int): Explicit retained workflow run.

    Returns:
        str: Original measured commit, retaining its distinct publication provenance.
    """
    run = load(record)
    # Validate wire primitives before conversion, which otherwise accepts numeric strings.
    if type(run.get("id")) is not int or any(
        not isinstance(run.get(name), str) for name in ("event", "path", "status", "conclusion", "head_branch", "head_sha")
    ):
        raise ValueError("Malformed workflow run identity")
    for field in ("repository", "head_repository"):
        if not isinstance(mapping(run.get(field)).get("full_name"), str):
            raise ValueError("Malformed workflow repository")
    identity = CONVERTER.structure(run, WorkflowRun)
    measured = identity.head_sha
    if (
        run_id < 1
        or identity.id != run_id
        or identity.event != "workflow_dispatch"
        or identity.path != ".github/workflows/ci.yml"
        or identity.status != "completed"
        or identity.conclusion not in ("failure", "success")
        or identity.head_branch != branch
        or identity.repository.full_name != repository
        or identity.head_repository.full_name != repository
        or re.fullmatch(r"[a-f0-9]{40}", measured) is None
    ):
        raise ValueError("Recovery requires a completed refresh on this repository and branch")
    if git(checkout, "rev-parse", "HEAD").strip() != head or git(checkout, "status", "--porcelain"):
        raise ValueError("Recovery requires a clean checkout at the declared publishing source")
    git(checkout, "merge-base", "--is-ancestor", measured, head)

    # Exact path exclusions cover this publication repair; measurement jobs and package inputs stay frozen.
    changed = git(checkout, "diff", "--no-renames", "--name-only", "-z", measured, head).split("\0")
    if any(name and name not in ALLOWED_CHANGES and not name.startswith(".github/review-evidence/") for name in changed):
        raise ValueError("Measured inputs changed; run a fresh benchmark instead")
    LOGGER.info("Validated retained refresh source and publication-only changes")
    return measured


def relative(name: str) -> Path:
    """
    Require a canonical repository-relative artifact path.

    Args:
        name (str): Retained path.

    Returns:
        Path: Safe lexical relative path.
    """
    path = PurePosixPath(name)
    if path.is_absolute() or str(path) != name or not path.parts or any(part in {"..", ".git"} for part in path.parts):
        raise ValueError("Retained path escapes its owned root")
    return Path(*path.parts)


def published(name: str) -> bool:
    """
    Match the generated file domain selected by the existing publication script.

    Args:
        name (str): Canonical relative path.

    Returns:
        bool: Whether this path belongs to the documentation and figure publication.
    """
    path = relative(name)
    root = name == "README.md" or path.parts[:2] == ("docs", "benchmarking") or path.parts[:1] == ("studies",)
    return root and (path.suffix in {".md", ".png", ".svg", ".pdf"} or name in PUBLISHED_JSON)


def contained(root: Path, name: str) -> Path:
    """
    Resolve a lexical path without following it outside an owned root.

    Args:
        root (Path): Owned source or artifact directory.
        name (str): Canonical relative path.

    Returns:
        Path: Contained path, including a future publication destination.
    """
    path = root / relative(name)
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Retained path resolves outside its owned root")
    return path


def digest(path: Path) -> str:
    """
    Hash a regular retained file with bounded streaming memory.

    Args:
        path (Path): Existing file owned by the caller.

    Returns:
        str: SHA-256 content digest.
    """
    if path.is_symlink() or not path.is_file():
        raise ValueError("Retained evidence requires regular files")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def restore(checkout: Path, artifacts: Path, evidence: Path) -> None:
    """
    Validate retained source and publication evidence before replacing generated outputs.

    Args:
        checkout (Path): Fresh isolated CI checkout.
        artifacts (Path): Authenticated benchmark-refresh archive extraction.
        evidence (Path): Authenticated refresh-resume-data archive extraction.

    Returns:
        None: Only publication files and explicitly superseded profiles change.
    """
    for root in (artifacts, evidence):
        if root.is_symlink() or any(path.is_symlink() for path in root.rglob("*")):
            raise ValueError("Recovery archives require regular files and directories")
    report = load(evidence / "publication-verification.json")
    hashes = load(evidence / "measured-source-hashes.json")
    counters = ("verified_benchmark_artifacts", "verified_cached_measurements", "measured_source_files_unchanged")
    if any(type(report.get(name)) is not int or int(str(report[name])) < 1 for name in counters):
        raise ValueError("Positive measurement verification counters are required")
    editorial = mapping(report.get("editorially_updated_readmes"))
    for update in editorial.values():
        fields = mapping(update)
        if any(not isinstance(value, str) for value in fields.values()):
            raise ValueError("Malformed editorial verification digests")
    deleted = report.get("superseded_profile_artifacts")
    if not isinstance(deleted, list) or not all(isinstance(name, str) and published(name) for name in deleted):
        raise ValueError("Malformed superseded publication inventory")
    proof = CONVERTER.structure(report, MeasurementProof)
    if not hashes or proof.measured_source_files_unchanged != len(hashes):
        raise ValueError("A complete successful measurement verification is required")
    for name, expected in hashes.items():
        if not name.startswith("pkg/") or not isinstance(expected, str):
            raise ValueError("Malformed measured-source digest")
        if digest(contained(evidence / "frozen-source", name)) != expected:
            raise ValueError("Measured source snapshot differs from its verified digest")
        if name != PUBLICATION_ADAPTER and digest(contained(checkout, name)) != expected:
            raise ValueError("Measured implementation differs from the retained snapshot")
        if name == PUBLICATION_ADAPTER:
            LOGGER.info("Retained measured publisher snapshot; current publication adapter has its own source revision")

    # Authenticate selected generated bytes against the producer's measured and editorial ledgers.
    checksums = load(evidence / "sha256.json")
    editorial = mapping(proof.editorially_updated_readmes)
    for name, expected in checksums.items():
        if published(name):
            update = editorial.get(name)
            if update is not None:
                expected = mapping(update)["published_sha256"]
            if digest(contained(artifacts, name)) != expected:
                raise ValueError("Generated output differs from its verified measurement")
    deleted = proof.superseded_profile_artifacts
    selected = sorted(path.relative_to(artifacts).as_posix() for path in artifacts.rglob("*") if path.is_file())
    # The recovery guide is maintained source introduced after the measured run.
    selected = [name for name in selected if published(name) and name not in ALLOWED_CHANGES]
    if "README.md" not in selected or not any(name.startswith("studies/") for name in selected):
        raise ValueError("Complete publication outputs are required")

    if len(set(deleted)) != len(deleted) or any(name in selected or name in ALLOWED_CHANGES for name in deleted):
        raise ValueError("Superseded paths must be unique and absent from the new publication")

    # Validate every destination before any change; a failed import remains an unpublished disposable workspace.
    targets = [contained(checkout, name) for name in selected]
    deletions = [contained(checkout, str(name)) for name in deleted]
    if any(target.exists() and not target.is_file() for target in [*targets, *deletions]):
        raise ValueError("Publication destinations require regular files")
    for target in deletions:
        target.unlink(missing_ok=True)
    for name, target in zip(selected, targets, strict=True):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((artifacts / name).read_bytes())
    LOGGER.info("Restored %s verified publication files and %s superseded paths", len(targets), len(deletions))


def main() -> int:
    """
    Validate or restore retained outputs for the existing publisher.

    Returns:
        int: Zero on success; one when source or retained evidence fails validation.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--debug", action="store_true", help="Enable bounded diagnostics on stderr")
    parser.add_argument("operation", choices=("validate", "restore"))
    parser.add_argument("--checkout", type=Path, default=Path.cwd())
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--artifacts", type=Path)
    parser.add_argument("--evidence", type=Path)
    options = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if options.debug else logging.INFO, format="%(levelname)s: %(message)s")
    LOGGER.info("Starting retained benchmark publication validation")
    try:
        measured = source(options.checkout, options.record, options.repository, options.branch, options.head, options.run_id)
        if options.operation == "restore":
            if options.artifacts is None or options.evidence is None:
                raise ValueError("Restore requires both authenticated artifact directories")
            restore(options.checkout, options.artifacts, options.evidence)
        else:
            print(measured)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        LOGGER.error("Recovery validation failed; preserve the retained artifacts and inspect source or evidence bindings")
        return 1
    LOGGER.info("Retained benchmark publication validation completed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
