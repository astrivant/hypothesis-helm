"""
Exercise benchmark publication against moving synthetic Git branches.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml
from hypothesis_helm.reporting.documentation.contents import with_contents


def git(root: Path, environment: dict[str, str], *arguments: str) -> str:
    """
    Run one Git operation in an isolated synthetic repository.

    Args:
        root (Path): Temporary repository or directory.
        environment (dict[str, str]): Isolated test-only environment.
        *arguments (str): Git arguments in command order.

    Returns:
        str: Stripped command output.
    """
    result = subprocess.run(["git", *arguments], cwd=root, env=environment, capture_output=True, text=True, check=True, timeout=30)
    return result.stdout.strip()


@pytest.fixture
def benchmark_repository(tmp_path: Path) -> tuple[Path, Path, Path, str, dict[str, str]]:
    """
    Prepare an immutable source checkout and a separate writer for its remote branch.

    Args:
        tmp_path (Path): Disposable fixture directory.

    Returns:
        tuple[Path, Path, Path, str, dict[str, str]]: Measured checkout, writer, bare remote, source SHA, and environment.
    """
    project = Path(__file__).resolve().parents[2]
    binary = tmp_path / "bin"
    binary.mkdir()
    (binary / "gh").symlink_to(project / "tests/integrations/fixtures/benchmark-gh")
    environment = {
        "PATH": f"{binary}:{os.environ['PATH']}",
        "HOME": str(tmp_path),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Fixture Author",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture Author",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "GIT_TERMINAL_PROMPT": "0",
        "GITHUB_REPOSITORY": "example/example",
        "GITHUB_REF": "refs/heads/feature",
        "GITHUB_RUN_ID": "123",
        "GITHUB_SERVER_URL": "https://example.invalid",
        "GITHUB_OUTPUT": str(tmp_path / "outputs"),
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
        "BENCHMARK_GH_METADATA": str(tmp_path / "metadata.json"),
        "PR_NUMBER": "15",
        "DEFAULT_BRANCH": "main",
    }
    remote = tmp_path / "remote.git"
    checkout = tmp_path / "measured"
    writer = tmp_path / "writer"
    checkout.mkdir()
    git(tmp_path, environment, "init", "--bare", str(remote))
    git(checkout, environment, "init", "-b", "main")
    (checkout / "pkg").mkdir()
    (checkout / "pkg/component.py").write_text("value = 1\n")
    (checkout / "docs/benchmarking").mkdir(parents=True)
    (checkout / "README.md").write_text("# Project\n\nOriginal introduction.\n")
    (checkout / "studies").mkdir()
    (checkout / "studies/report.md").write_text("Original report.\n")
    (checkout / "studies/obsolete.svg").write_text("<svg/>\n")
    git(checkout, environment, "add", ".")
    git(checkout, environment, "commit", "-m", "Synthetic source")
    source = git(checkout, environment, "rev-parse", "HEAD")
    environment["BENCHMARK_GH_REMOTE"] = str(remote)
    environment["BENCHMARK_GH_CALLS"] = str(tmp_path / "api-calls.jsonl")
    git(checkout, environment, "branch", "feature")
    git(checkout, environment, "remote", "add", "origin", str(remote))
    git(checkout, environment, "push", "origin", "main", "feature")
    git(tmp_path, environment, "clone", "--quiet", "--branch", "feature", str(remote), str(writer))
    git(checkout, environment, "checkout", "--detach", source)
    environment["GITHUB_SHA"] = source
    return checkout, writer, remote, source, environment


def publication(
    checkout: Path, writer: Path, environment: dict[str, str], changed_path: str, changed_text: str
) -> subprocess.CompletedProcess[str]:
    """
    Advance a synthetic PR branch and run the current benchmark publication script.

    Args:
        checkout (Path): Original measured checkout.
        writer (Path): Independent branch writer.
        environment (dict[str, str]): Synthetic provider and Git environment.
        changed_path (str): Branch file to change after measurement.
        changed_text (str): New complete file content.

    Returns:
        subprocess.CompletedProcess[str]: Bounded process output and exit status.
    """
    project = Path(__file__).resolve().parents[2]
    (writer / changed_path).write_text(changed_text)
    git(writer, environment, "add", changed_path)
    git(writer, environment, "commit", "-m", "Advance the branch")
    git(writer, environment, "push", "origin", "feature")
    advanced = git(writer, environment, "rev-parse", "HEAD")
    metadata = {
        "state": "open",
        "draft": False,
        "head": {"sha": advanced, "ref": "feature", "repo": {"full_name": "example/example"}},
        "base": {"sha": "0" * 40, "ref": "main", "repo": {"full_name": "example/example"}},
    }
    Path(environment["BENCHMARK_GH_METADATA"]).write_text(json.dumps(metadata))
    (checkout / "studies/report.md").write_text("Measured report.\n")
    return subprocess.run(
        ["bash", str(project / ".github/pr-benchmarks.sh"), "commit"],
        cwd=checkout,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def test_documentation_only_advance_preserves_newer_work(
    benchmark_repository: tuple[Path, Path, Path, str, dict[str, str]],
) -> None:
    """
    Publish original measurements on a later branch without discarding its independent documentation.

    Args:
        benchmark_repository (tuple[Path, Path, Path, str, dict[str, str]]): Isolated Git and provider fixture.

    Returns:
        None: The pushed commit retains both changes and identifies the measured source.
    """
    checkout, writer, remote, source, environment = benchmark_repository
    result = publication(checkout, writer, environment, "README.md", "# Project\n\nNewer introduction.\n")
    assert result.returncode == 0, result.stdout + result.stderr
    output = Path(environment["GITHUB_OUTPUT"]).read_text()
    assert "publication=branch\n" in output
    pushed = git(remote, environment, "rev-parse", "refs/heads/feature")
    assert f"sha={pushed}\n" in output
    assert git(remote, environment, "show", f"{pushed}:README.md") == "# Project\n\nNewer introduction."
    assert git(remote, environment, "show", f"{pushed}:studies/report.md") == "Measured report."
    provenance = git(remote, environment, "show", f"{pushed}:docs/benchmarking/benchmark-source.md") + "\n"
    assert source in provenance
    assert provenance == with_contents(provenance)
    assert provenance.count("<!-- toc:start -->") == 1
    git(remote, environment, "merge-base", "--is-ancestor", git(writer, environment, "rev-parse", "HEAD"), pushed)


@pytest.mark.parametrize(
    ("changed_path", "changed_text", "reason"),
    [
        ("pkg/component.py", "value = 2\n", "Measured inputs changed"),
        ("studies/report.md", "Concurrent report.\n", "Generated outputs conflict"),
    ],
)
def test_incompatible_advance_retains_measured_artifacts(
    benchmark_repository: tuple[Path, Path, Path, str, dict[str, str]], changed_path: str, changed_text: str, reason: str
) -> None:
    """
    Preserve the newer branch and report the original source when safe publication is impossible.

    Args:
        benchmark_repository (tuple[Path, Path, Path, str, dict[str, str]]): Isolated Git and provider fixture.
        changed_path (str): Concurrently changed file.
        changed_text (str): New branch content.
        reason (str): Expected bounded fallback diagnostic.

    Returns:
        None: The branch is unchanged and the measured output remains in the runner checkout.
    """
    checkout, writer, remote, source, environment = benchmark_repository
    result = publication(checkout, writer, environment, changed_path, changed_text)
    assert result.returncode == 0, result.stdout + result.stderr
    assert reason in result.stdout
    assert f"sha={source}\npublication=artifacts\n" in Path(environment["GITHUB_OUTPUT"]).read_text()
    assert git(remote, environment, "rev-parse", "refs/heads/feature") == git(writer, environment, "rev-parse", "HEAD")
    assert (checkout / "studies/report.md").read_text() == "Measured report.\n"


def test_every_refresh_checkout_uses_the_immutable_event_commit() -> None:
    """
    Bind every benchmark job to the same event commit without changing the dependency graph.

    Returns:
        None: All refresh checkouts select the event SHA and publication has complete Git history.
    """
    project = Path(__file__).resolve().parents[2]
    workflow = yaml.safe_load((project / ".github/workflows/stage-measure.yml").read_text())
    jobs = workflow["jobs"]
    refresh = [job for name, job in jobs.items() if name.startswith("refresh-")]
    checkouts = [step for job in refresh for step in job.get("steps", []) if step.get("uses", "").startswith("actions/checkout@")]
    assert len(checkouts) == 12
    assert all(step["with"]["ref"] == "${{ github.sha }}" for step in checkouts)
    finish = jobs["refresh-finish"]
    checkout = next(step for step in finish["steps"] if step.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"]["fetch-depth"] == 0


def test_publication_retains_only_allowlisted_comparison_data(
    benchmark_repository: tuple[Path, Path, Path, str, dict[str, str]],
) -> None:
    """
    Publish compact matched measurements with plots without widening general JSON publication.

    Args:
        benchmark_repository (tuple[Path, Path, Path, str, dict[str, str]]): Isolated source and synthetic remote.

    Returns:
        None: The exact comparison and resource data paths publish; unrelated raw JSON remains local.
    """
    checkout, writer, remote, _, environment = benchmark_repository
    comparison = checkout / "studies/backend-comparison"
    comparison.mkdir()
    for name in ("workload.json", "measurements.json", "unreviewed.json"):
        (comparison / name).write_text('{"synthetic": true}\n')
    (comparison / "README.md").write_text("# Synthetic comparison\n")
    (comparison / "comparison.svg").write_text("<svg />\n")
    resources = checkout / "studies/flamegraphs/resources"
    resources.mkdir(parents=True)
    (resources / "rankings.json").write_text('{"synthetic": true}\n')
    (resources / "unreviewed.json").write_text("{}\n")
    result = publication(checkout, writer, environment, "README.md", "# Project\n\nUpdated introduction.\n")
    assert result.returncode == 0, result.stdout + result.stderr
    published = git(remote, environment, "ls-tree", "-r", "--name-only", "refs/heads/feature")
    assert "studies/backend-comparison/workload.json" in published
    assert "studies/backend-comparison/measurements.json" in published
    assert "studies/backend-comparison/comparison.svg" in published
    assert "studies/flamegraphs/resources/rankings.json" in published
    assert "unreviewed.json" not in published


def test_verified_publication_preserves_binary_deletions_and_modes(
    benchmark_repository: tuple[Path, Path, Path, str, dict[str, str]],
) -> None:
    """
    Preserve exact generated bytes and regular-file metadata through the API.

    Args:
        benchmark_repository (tuple[Path, Path, Path, str, dict[str, str]]): Synthetic Git provider and independent writer.

    Returns:
        None: Binary data, deletion and executable mode survive a verified publication.
    """
    checkout, writer, remote, _, environment = benchmark_repository
    binary = bytes(range(256))
    (checkout / "studies/pixels.png").write_bytes(binary)
    (checkout / "studies/obsolete.svg").unlink()
    executable = checkout / "studies/executable.md"
    executable.write_text("Generated text.\n")
    executable.chmod(0o755)
    result = publication(checkout, writer, environment, "README.md", "# Project\n\nNewer text.\n")
    assert result.returncode == 0, result.stdout + result.stderr
    pushed = git(remote, environment, "rev-parse", "refs/heads/feature")
    blob = subprocess.run(
        ["git", "show", f"{pushed}:studies/pixels.png"], cwd=remote, env=environment, check=True, capture_output=True, timeout=30
    ).stdout
    assert blob == binary
    assert git(remote, environment, "ls-tree", pushed, "studies/executable.md").startswith("100755 ")
    assert git(remote, environment, "ls-tree", pushed, "studies/obsolete.svg") == ""
    calls = [json.loads(line) for line in Path(environment["BENCHMARK_GH_CALLS"]).read_text().splitlines()]
    commit = next(call for call in calls if call["route"] == "commits")
    assert commit["fields"] == ["message", "parents", "tree"]
    assert sum(call["method"] == "PATCH" for call in calls) == 1


def test_unverified_commit_leaves_the_branch_unchanged(
    benchmark_repository: tuple[Path, Path, Path, str, dict[str, str]],
) -> None:
    """
    Stop an unverified provider result before changing any branch reference.

    Args:
        benchmark_repository (tuple[Path, Path, Path, str, dict[str, str]]): Synthetic Git provider and independent writer.

    Returns:
        None: The independent writer remains the branch head and the API receives zero ref updates.
    """
    checkout, writer, remote, _, environment = benchmark_repository
    environment["BENCHMARK_GH_UNVERIFIED"] = "1"
    result = publication(checkout, writer, environment, "README.md", "# Project\n\nNewer text.\n")
    assert result.returncode == 1
    assert "commit verification is required" in result.stderr
    assert git(remote, environment, "rev-parse", "refs/heads/feature") == git(writer, environment, "rev-parse", "HEAD")
    assert git(remote, environment, "show", "refs/heads/feature:studies/report.md") == "Original report."
    calls = [json.loads(line) for line in Path(environment["BENCHMARK_GH_CALLS"]).read_text().splitlines()]
    assert all(call["method"] != "PATCH" for call in calls)


def test_lost_acknowledgement_reconciles_one_native_write(
    benchmark_repository: tuple[Path, Path, Path, str, dict[str, str]],
) -> None:
    """
    Accept a completed ref update after its acknowledgement is lost.

    Args:
        benchmark_repository (tuple[Path, Path, Path, str, dict[str, str]]): Synthetic Git provider and independent writer.

    Returns:
        None: Publication succeeds after a read proves the write, with exactly one PATCH request.
    """
    checkout, writer, remote, _, environment = benchmark_repository
    environment["BENCHMARK_GH_LOST_ACK"] = "1"
    result = publication(checkout, writer, environment, "README.md", "# Project\n\nNewer text.\n")
    assert result.returncode == 0, result.stdout + result.stderr
    assert git(remote, environment, "show", "refs/heads/feature:studies/report.md") == "Measured report."
    calls = [json.loads(line) for line in Path(environment["BENCHMARK_GH_CALLS"]).read_text().splitlines()]
    assert sum(call["method"] == "PATCH" for call in calls) == 1
