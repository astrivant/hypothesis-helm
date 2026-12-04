"""
Exercise manual benchmark validation and graph commits against isolated Git repositories.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from hypothesis_helm.tests import PROJECT_ROOT

SCRIPT = PROJECT_ROOT / ".github/pr-benchmarks.sh"


def git(directory: Path, *arguments: str) -> str:
    """
    Run Git without inheriting signing, hooks or repository-specific user configuration.

    Args:
        directory (Path): Isolated checkout or bare repository.
        *arguments (str): Git operation and explicit arguments.

    Returns:
        str: Standard output from a successful Git operation.
    """
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *arguments],
        cwd=directory,
        env={
            **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        },
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


@pytest.fixture
def checkout(tmp_path: Path, request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, dict[str, str]]:
    """
    Create a measured branch checkout and stub only GitHub's network calls.

    Args:
        tmp_path (Path): Isolated repository, remote, metadata and executable directory.
        request (pytest.FixtureRequest): Optional branch name, defaulting to an open PR's feature branch.
        monkeypatch (pytest.MonkeyPatch): Simulate the source-index environment inherited by Git hooks.

    Returns:
        tuple[Path, Path, dict[str, str]]: Checkout, bare remote and script environment.
    """
    # A hook-owned relative index belongs to its source checkout, while each synthetic repository owns its own index.
    monkeypatch.setenv("GIT_INDEX_FILE", ".git/index")
    branch = str(getattr(request, "param", "feature"))
    work, remote, binary = (tmp_path / name for name in ("work", "remote.git", "bin"))
    for path in (work, remote, binary):
        path.mkdir()
    git(remote, "init", "--bare")
    git(work, "init", "-b", branch)
    (work / "studies/demo").mkdir(parents=True)
    (work / "docs/benchmarking").mkdir(parents=True)
    (work / "docs/benchmarking/README.md").write_text("Benchmark documentation\n")
    (work / "README.md").write_text("Original summary\n")
    (work / "studies/demo/plot.png").write_bytes(b"old graph")
    (work / "studies/demo/data.json").write_text("{}")
    git(work, "add", ".")
    git(work, "commit", "-m", "Initial source")
    git(work, "remote", "add", "origin", str(remote))
    git(work, "push", "origin", branch)
    sha = git(work, "rev-parse", "HEAD")
    git(work, "checkout", "--detach", sha)
    metadata = {
        "state": "open",
        "draft": False,
        "head": {"repo": {"full_name": "owner/project"}, "sha": sha, "ref": "feature"},
        "base": {"repo": {"full_name": "owner/project"}, "sha": "b" * 40, "ref": "main"},
    }
    (work / "pr.json").write_text(json.dumps(metadata))
    # Share the real Git-object API fixture with the generated-tree publication tests.
    (binary / "gh").symlink_to(PROJECT_ROOT / "tests/integrations/fixtures/benchmark-gh")
    (binary / "poetry").symlink_to(PROJECT_ROOT / "tests/integrations/fixtures/benchmark-poetry")
    environment = {
        **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        "PATH": f"{binary}{os.pathsep}{os.environ['PATH']}",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Fixture Author",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "Fixture Author",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        "BENCHMARK_PUBLICATION_PYTHON": sys.executable,
        "BENCHMARK_GH_METADATA": str(work / "pr.json"),
        "BENCHMARK_GH_REMOTE": str(remote),
        "BENCHMARK_GH_CALLS": str(work / "api-calls.jsonl"),
        "BENCHMARK_GH_COMMANDS": str(work / "gh-calls.jsonl"),
        "GITHUB_REPOSITORY": "owner/project",
        "GITHUB_SHA": sha,
        "GITHUB_REF": f"refs/heads/{branch}",
        "GITHUB_SERVER_URL": "https://github.com",
        "GITHUB_RUN_ID": "42",
        "GITHUB_OUTPUT": str(work / "outputs"),
        "PR_NUMBER": "" if branch == "main" else "123",
        "DEFAULT_BRANCH": "main",
    }
    return work, remote, environment


@pytest.mark.parametrize("damage", [None, "head", "fork", "closed", "draft", "main", "number"])
def test_request_rejects_stale_or_ineligible_prs(checkout: tuple[Path, Path, dict[str, str]], damage: str | None) -> None:
    """
    Bind permission to an open PR's exact head at the start of a run.

    Args:
        checkout (tuple[Path, Path, dict[str, str]]): Isolated Git and GitHub fixtures.
        damage (str | None): Ineligible request variant, or None for a valid manual run.

    Returns:
        None: Invalid requests cannot emit a pending benchmark status or usable outputs.
    """
    work, _, environment = checkout
    metadata = json.loads((work / "pr.json").read_text())
    if damage == "head":
        metadata["head"]["sha"] = "c" * 40
    elif damage == "fork":
        metadata["head"]["repo"]["full_name"] = "other/fork"
    elif damage == "closed":
        metadata["state"] = "closed"
    elif damage == "draft":
        metadata["draft"] = True
    elif damage == "main":
        environment["GITHUB_REF"] = "refs/heads/main"
    elif damage == "number":
        environment["PR_NUMBER"] = ""
    (work / "pr.json").write_text(json.dumps(metadata))
    result = subprocess.run(["bash", str(SCRIPT), "validate"], cwd=work, env=environment, capture_output=True, text=True)
    if damage:
        assert result.returncode != 0
        assert not (work / "outputs").exists()
        if (work / "gh-calls.jsonl").exists():
            assert "statuses/" not in (work / "gh-calls.jsonl").read_text()
    else:
        assert result.returncode == 0, result.stderr
        assert f"sha={environment['GITHUB_SHA']}" in (work / "outputs").read_text()
        assert "state=pending" in (work / "gh-calls.jsonl").read_text()


@pytest.mark.parametrize("checkout", ["feature", "main"], indirect=True)
@pytest.mark.parametrize("changed", [False, True])
def test_publication_commits_only_final_outputs_and_rechecks_ci(checkout: tuple[Path, Path, dict[str, str]], changed: bool) -> None:
    """
    Keep raw data and unrelated files local while committing graphs to the measured branch.

    Args:
        checkout (tuple[Path, Path, dict[str, str]]): Isolated Git and GitHub fixtures.
        changed (bool): Whether the benchmark produced different final publications.

    Returns:
        None: PR graphs start CI, main uses push CI, and provenance records the measured source.
    """
    work, remote, environment = checkout
    if changed:
        (work / "studies/demo/plot.png").unlink()
        (work / "studies/demo/new.svg").write_text("<svg />")
        (work / "README.md").write_text("Updated measured summary\n")
    (work / "studies/demo/data.json").write_text('{"fresh": true}')
    (work / "unrelated.txt").write_text("Do not publish")
    result = subprocess.run(["bash", str(SCRIPT), "commit"], cwd=work, env=environment, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    sha = git(remote, "rev-parse", environment["GITHUB_REF"])
    assert sha != environment["GITHUB_SHA"]
    assert (work / "outputs").read_text() == f"sha={sha}\npublication=branch\n"
    assert environment["GITHUB_SHA"] in git(remote, "show", f"{sha}:docs/benchmarking/benchmark-source.md")
    calls = (work / "gh-calls.jsonl").read_text() if (work / "gh-calls.jsonl").exists() else ""
    dispatch_ci = bool(environment["PR_NUMBER"])
    assert ('"workflow", "run", "ci.yml"' in calls) is dispatch_ci
    assert git(remote, "show", f"{sha}:studies/demo/data.json") == "{}"
    if dispatch_ci:
        assert json.loads(calls.splitlines()[-1]) == [
            "workflow",
            "run",
            "ci.yml",
            "--repo",
            "owner/project",
            "--ref",
            environment["GITHUB_REF"].removeprefix("refs/heads/"),
        ]
    expected = {"docs/benchmarking/benchmark-source.md"}
    if changed:
        expected.update({"README.md", "studies/demo/new.svg", "studies/demo/plot.png"})
    assert set(git(remote, "diff-tree", "--no-commit-id", "--name-only", "-r", sha).splitlines()) == expected


@pytest.mark.parametrize("checkout", ["feature", "main"], indirect=True)
def test_graph_push_preserves_a_concurrent_commit(checkout: tuple[Path, Path, dict[str, str]]) -> None:
    """
    Publish on a descendant when a concurrent commit leaves measured inputs unchanged.

    Args:
        checkout (tuple[Path, Path, dict[str, str]]): Isolated Git and GitHub fixtures.

    Returns:
        None: The newer remote commit survives and the published graph retains its measured source.
    """
    work, remote, environment = checkout
    git(work, "commit", "--allow-empty", "-m", "Concurrent edit")
    newer = git(work, "rev-parse", "HEAD")
    git(work, "push", "origin", f"HEAD:{environment['GITHUB_REF']}")
    git(work, "reset", "--hard", environment["GITHUB_SHA"])
    (work / "studies/demo/plot.png").write_bytes(b"new graph")
    result = subprocess.run(["bash", str(SCRIPT), "commit"], cwd=work, env=environment, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    published = git(remote, "rev-parse", environment["GITHUB_REF"])
    git(remote, "merge-base", "--is-ancestor", newer, published)
    assert (work / "outputs").read_text() == f"sha={published}\npublication=branch\n"
    assert environment["GITHUB_SHA"] in git(remote, "show", f"{published}:docs/benchmarking/benchmark-source.md")


@pytest.mark.parametrize("checkout", ["main"], indirect=True)
@pytest.mark.parametrize("damage", [None, "head", "branch", "tag", "number"])
def test_default_branch_request_needs_no_pr(checkout: tuple[Path, Path, dict[str, str]], damage: str | None) -> None:
    """
    Accept only the current default branch when no PR is requested, without emitting a PR status.

    Args:
        checkout (tuple[Path, Path, dict[str, str]]): Isolated default branch and script environment.
        damage (str | None): Invalid dispatch variant, or None for a valid main refresh.

    Returns:
        None: Valid main requests expose their measured source; other requests fail before publication.
    """
    work, _, environment = checkout
    if damage == "head":
        environment["GITHUB_SHA"] = "c" * 40
    elif damage == "branch":
        environment["GITHUB_REF"] = "refs/heads/feature"
    elif damage == "tag":
        environment["GITHUB_REF"] = "refs/tags/main"
    elif damage == "number":
        environment["PR_NUMBER"] = "123"
    result = subprocess.run(["bash", str(SCRIPT), "validate"], cwd=work, env=environment, capture_output=True, text=True)
    if damage:
        assert result.returncode != 0
        assert not (work / "outputs").exists()
    else:
        assert result.returncode == 0, result.stderr
        assert (work / "outputs").read_text() == f"sha={environment['GITHUB_SHA']}\nbranch=main\nbase_sha=\n"
    if (work / "gh-calls.jsonl").exists():
        assert "statuses/" not in (work / "gh-calls.jsonl").read_text()


def test_publication_preserves_nul_delimited_filenames(checkout: tuple[Path, Path, dict[str, str]]) -> None:
    """
    Preserve whitespace and newlines in filenames when reading publication paths with mapfile.

    Args:
        checkout (tuple[Path, Path, dict[str, str]]): Isolated Git and GitHub fixtures.

    Returns:
        None: The remote contains the exact original filename and content.
    """
    work, remote, environment = checkout
    name = "studies/demo/space and\nnewline.svg"
    (work / name).write_text("<svg />")
    result = subprocess.run(["bash", str(SCRIPT), "commit"], cwd=work, env=environment, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert git(remote, "show", f"refs/heads/feature:{name}") == "<svg />"


@pytest.mark.parametrize("raw_data", [False, True])
def test_lfs_snapshot_reads_attribute_triples(checkout: tuple[Path, Path, dict[str, str]], raw_data: bool) -> None:
    """
    Check empty indexes and NUL-separated attribute records without splitting filenames.

    Args:
        checkout (tuple[Path, Path, dict[str, str]]): Isolated Git and GitHub fixtures.
        raw_data (bool): Stage an LFS-protected filename containing a newline.

    Returns:
        None: Empty indexes pass and a raw-data update is rejected with the original path intact.
    """
    work, _, environment = checkout
    name = "studies/demo/raw space\nand newline.json"
    if raw_data:
        (work / ".gitattributes").write_text("studies/**/*.json filter=lfs\n")
        (work / name).write_text("{}")
        git(work, "add", ".gitattributes", name)
    result = subprocess.run(
        ["bash", str(PROJECT_ROOT / "scripts/check-lfs-snapshot.sh")], cwd=work, env=environment, capture_output=True, text=True
    )
    assert result.returncode == int(raw_data), result.stderr
    if raw_data:
        assert f"Paused LFS update: {name}" in result.stderr
