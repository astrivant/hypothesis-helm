"""
Exercise benchmark publication against moving synthetic Git branches.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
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
    (binary / "poetry").symlink_to(project / "tests/integrations/fixtures/benchmark-poetry")
    (binary / "python3").symlink_to(sys.executable)
    # Match a workflow shell whose PATH excludes the project environment's console scripts.
    for command in ("bash", "git", "jq", "mktemp", "rm", "rmdir", "sleep"):
        executable = shutil.which(command)
        assert executable is not None, command
        (binary / command).symlink_to(executable)
    environment = {
        "PATH": str(binary),
        "BENCHMARK_PUBLICATION_PYTHON": sys.executable,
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
    adapter = checkout / "pkg/hypothesis_helm/integrations/benchmark_publication.py"
    adapter.parent.mkdir(parents=True)
    adapter.write_text("publisher = 1\n")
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


@pytest.fixture
def recovery_bundle(
    benchmark_repository: tuple[Path, Path, Path, str, dict[str, str]], tmp_path: Path
) -> tuple[Path, Path, Path, str, str, dict[str, str]]:
    """
    Retain a verified synthetic measurement followed by a publication-only source repair.

    Args:
        benchmark_repository (tuple[Path, Path, Path, str, dict[str, str]]): Independent synthetic Git owners.
        tmp_path (Path): Disposable retained artifact root.

    Returns:
        tuple[Path, Path, Path, str, str, dict[str, str]]: Checkout, publication, evidence, measured SHA, publisher SHA and environment.
    """
    checkout, _, _, measured, environment = benchmark_repository
    repair = checkout / ".github/pr-benchmarks.sh"
    repair.parent.mkdir()
    repair.write_text("# Publication-only repair\n")
    (checkout / "docs/benchmarking/refresh.md").write_text("# Current recovery guide\n")
    adapter_name = "pkg/hypothesis_helm/integrations/benchmark_publication.py"
    (checkout / adapter_name).write_text("publisher = 2\n")
    git(checkout, environment, "add", ".github/pr-benchmarks.sh", "docs/benchmarking/refresh.md", adapter_name)
    git(checkout, environment, "commit", "-m", "Repair publication")
    head = git(checkout, environment, "rev-parse", "HEAD")
    artifacts = tmp_path / "publication"
    evidence = tmp_path / "evidence"
    (artifacts / "studies").mkdir(parents=True)
    (artifacts / "README.md").write_text("# Verified introduction\n")
    (artifacts / "docs/benchmarking").mkdir(parents=True)
    (artifacts / "docs/benchmarking/refresh.md").write_text("# Earlier refresh guide\n")
    (artifacts / "studies/report.md").write_text("Verified measurements.\n")
    (artifacts / "studies/private.json").write_text('{"raw": true}\n')
    (artifacts / "pkg").mkdir()
    (artifacts / "pkg/component.py").write_text("unapproved = True\n")
    (evidence / "frozen-source/pkg").mkdir(parents=True)
    component = checkout / "pkg/component.py"
    (evidence / "frozen-source/pkg/component.py").write_bytes(component.read_bytes())
    original_adapter = subprocess.run(
        ["git", "show", f"{measured}:{adapter_name}"], cwd=checkout, env=environment, check=True, capture_output=True, timeout=30
    ).stdout
    frozen_adapter = evidence / "frozen-source" / adapter_name
    frozen_adapter.parent.mkdir(parents=True)
    frozen_adapter.write_bytes(original_adapter)
    (evidence / "measured-source-hashes.json").write_text(
        json.dumps(
            {
                "pkg/component.py": hashlib.sha256(component.read_bytes()).hexdigest(),
                adapter_name: hashlib.sha256(original_adapter).hexdigest(),
            }
        )
    )
    (evidence / "sha256.json").write_text(
        json.dumps({"studies/report.md": hashlib.sha256((artifacts / "studies/report.md").read_bytes()).hexdigest()})
    )
    (evidence / "publication-verification.json").write_text(
        json.dumps(
            {
                "verified_benchmark_artifacts": 1,
                "verified_cached_measurements": 1,
                "measured_source_files_unchanged": 2,
                "editorially_updated_readmes": {},
                "superseded_profile_artifacts": ["studies/obsolete.svg"],
            }
        )
    )
    (tmp_path / "run.json").write_text(
        json.dumps(
            {
                "id": 321,
                "event": "workflow_dispatch",
                "path": ".github/workflows/ci.yml",
                "status": "completed",
                "conclusion": "failure",
                "head_branch": "feature",
                "head_sha": measured,
                "repository": {"full_name": "example/example", "other_provider_field": 1},
                "head_repository": {"full_name": "example/example"},
                "other_provider_field": "preserved externally",
            }
        )
    )
    return checkout, artifacts, evidence, measured, head, environment


def recover(bundle: tuple[Path, Path, Path, str, str, dict[str, str]], operation: str = "restore") -> subprocess.CompletedProcess[str]:
    """
    Run the maintained recovery entrypoint with explicit isolated inputs.

    Args:
        bundle (tuple[Path, Path, Path, str, str, dict[str, str]]): Disposable source and retained artifacts.
        operation (str): Validation or restoration operation.

    Returns:
        subprocess.CompletedProcess[str]: Diagnostic streams and exit status.
    """
    checkout, artifacts, evidence, _, head, environment = bundle
    script = Path(__file__).resolve().parents[2] / "scripts/ci/recover_benchmarks.py"
    return subprocess.run(
        [
            sys.executable,
            str(script),
            operation,
            "--checkout",
            str(checkout),
            "--record",
            str(evidence.parent / "run.json"),
            "--repository",
            "example/example",
            "--branch",
            "feature",
            "--head",
            head,
            "--run-id",
            "321",
            "--artifacts",
            str(artifacts),
            "--evidence",
            str(evidence),
        ],
        cwd=checkout,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def test_retained_publication_keeps_original_source_and_limits_writes(
    recovery_bundle: tuple[Path, Path, Path, str, str, dict[str, str]],
) -> None:
    """
    Recover generated outputs while retaining the original measurement identity.

    Args:
        recovery_bundle (tuple[Path, Path, Path, str, str, dict[str, str]]): Completed synthetic refresh and publication repair.

    Returns:
        None: Source validation is read-only; restoration affects the declared publication domain.
    """
    checkout, _, _, measured, _, environment = recovery_bundle
    validated = recover(recovery_bundle, "validate")
    assert validated.returncode == 0, validated.stderr
    assert validated.stdout.strip() == measured
    assert git(checkout, environment, "status", "--porcelain") == ""
    restored = recover(recovery_bundle)
    assert restored.returncode == 0, restored.stderr
    assert (checkout / "README.md").read_text() == "# Verified introduction\n"
    assert (checkout / "docs/benchmarking/refresh.md").read_text() == "# Current recovery guide\n"
    assert (checkout / "studies/report.md").read_text() == "Verified measurements.\n"
    assert (checkout / "pkg/component.py").read_text() == "value = 1\n"
    assert (checkout / "pkg/hypothesis_helm/integrations/benchmark_publication.py").read_text() == "publisher = 2\n"
    assert not (checkout / "studies/obsolete.svg").exists()
    assert not (checkout / "studies/private.json").exists()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", True),
        ("id", "321"),
        ("id", 322),
        ("status", "in_progress"),
        ("conclusion", {}),
        ("event", "pull_request"),
        ("path", ".github/workflows/other.yml"),
        ("head_branch", "another"),
        ("head_sha", "invalid"),
        ("repository", {"full_name": "different/project"}),
        ("head_repository", {"full_name": "fork/project"}),
    ],
)
def test_recovery_rejects_wrong_run_identity_before_writes(
    recovery_bundle: tuple[Path, Path, Path, str, str, dict[str, str]],
    field: str,
    value: object,
) -> None:
    """
    Reject mismatched or malformed provider metadata before applying retained files.

    Args:
        recovery_bundle (tuple[Path, Path, Path, str, str, dict[str, str]]): Isolated recovery inputs.
        field (str): Provider field to mutate.
        value (object): Counterexample provider value.

    Returns:
        None: The source checkout remains clean after every rejected identity.
    """
    checkout, _, evidence, _, _, environment = recovery_bundle
    record = evidence.parent / "run.json"
    payload = json.loads(record.read_text())
    payload[field] = value
    record.write_text(json.dumps(payload))
    result = recover(recovery_bundle)
    assert result.returncode == 1
    assert git(checkout, environment, "status", "--porcelain") == ""


@pytest.mark.parametrize(
    "path", ["pkg/component.py", "pkg/hypothesis_helm/integrations/other.py", "poetry.lock", ".github/workflows/stage-measure.yml"]
)
def test_recovery_rejects_changes_to_measured_inputs(
    recovery_bundle: tuple[Path, Path, Path, str, str, dict[str, str]],
    path: str,
) -> None:
    """
    Require fresh measurement when the implementation, lock or original measurement workflow changes.

    Args:
        recovery_bundle (tuple[Path, Path, Path, str, str, dict[str, str]]): Isolated source history.
        path (str): Measurement-affecting source path.

    Returns:
        None: Rejected source history receives zero restored files.
    """
    checkout, artifacts, evidence, measured, _, environment = recovery_bundle
    target = checkout / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("Changed measured input.\n")
    git(checkout, environment, "add", path)
    git(checkout, environment, "commit", "-m", "Change measured input")
    head = git(checkout, environment, "rev-parse", "HEAD")
    result = recover((checkout, artifacts, evidence, measured, head, environment))
    assert result.returncode == 1
    assert "# Project" in (checkout / "README.md").read_text()
    assert git(checkout, environment, "status", "--porcelain") == ""


@pytest.mark.parametrize(
    "fault", ["checksum", "snapshot", "publisher-snapshot", "symlink", "escape", "duplicate", "overlap", "zero", "boolean", "directory"]
)
def test_recovery_rejects_incomplete_evidence_before_writes(
    recovery_bundle: tuple[Path, Path, Path, str, str, dict[str, str]],
    fault: str,
) -> None:
    """
    Keep every generated destination unchanged when retained proof or paths fail validation.

    Args:
        recovery_bundle (tuple[Path, Path, Path, str, str, dict[str, str]]): Disposable source and artifact inventories.
        fault (str): Retained evidence counterexample.

    Returns:
        None: Rejected evidence leaves the original publication and obsolete profile intact.
    """
    checkout, artifacts, evidence, _, _, environment = recovery_bundle
    report_path = evidence / "publication-verification.json"
    report = json.loads(report_path.read_text())
    if fault == "checksum":
        (artifacts / "studies/report.md").write_text("Changed after verification.\n")
    elif fault == "snapshot":
        (evidence / "frozen-source/pkg/component.py").write_text("value = 2\n")
    elif fault == "publisher-snapshot":
        (evidence / "frozen-source/pkg/hypothesis_helm/integrations/benchmark_publication.py").write_text("changed snapshot\n")
    elif fault == "symlink":
        (artifacts / "studies/link.md").symlink_to(checkout / "README.md")
    elif fault == "escape":
        report["superseded_profile_artifacts"].append("studies/../../README.md")
    elif fault == "duplicate":
        report["superseded_profile_artifacts"] *= 2
    elif fault == "overlap":
        report["superseded_profile_artifacts"].append("README.md")
    elif fault == "zero":
        report["verified_cached_measurements"] = 0
    elif fault == "boolean":
        report["measured_source_files_unchanged"] = True
    elif fault == "directory":
        (checkout / "docs/benchmarking/occupied.md").mkdir()
        (artifacts / "docs/benchmarking").mkdir(parents=True, exist_ok=True)
        (artifacts / "docs/benchmarking/occupied.md").write_text("Generated file.\n")
    report_path.write_text(json.dumps(report))
    result = recover(recovery_bundle)
    assert result.returncode == 1
    assert (checkout / "studies/report.md").read_text() == "Original report.\n"
    assert (checkout / "studies/obsolete.svg").is_file()
    assert (checkout / "README.md").read_text().startswith("# Project")
    assert git(checkout, environment, "diff", "--name-only") == ""


def test_recovery_workflow_reuses_authenticated_outputs_after_source_checks() -> None:
    """
    Keep recovery inside CI while excluding concurrent measurement and retaining artifact verification.

    Returns:
        None: The recovery stage verifies its source, both artifact digests, and the publication result.
    """
    project = Path(__file__).resolve().parents[2]
    ci = yaml.safe_load((project / ".github/workflows/ci.yml").read_text())
    recovery = ci["jobs"]["benchmark-publication-recovery"]
    assert recovery["needs"] == "verification"
    assert "needs.verification.result == 'success'" in recovery["if"]
    assert "inputs.publish-benchmark-run == ''" in ci["jobs"]["measure-stage"]["if"]
    assert "inputs.refresh || inputs.bitnami-scan || inputs.prometheus-scan" in recovery["with"]["conflicting-operation"]
    stage = yaml.safe_load((project / ".github/workflows/stage-benchmark-recovery.yml").read_text())
    assert "runner." not in str(stage["jobs"]["recover"].get("env", {}))
    steps = stage["jobs"]["recover"]["steps"]
    assert "$RUNNER_TEMP" in steps[0]["run"]
    assert "$GITHUB_ENV" in steps[0]["run"]
    checkout = next(step for step in steps if step.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"]["ref"] == "${{ inputs.source-sha }}"
    downloads = [step for step in steps if step.get("uses", "").startswith("actions/download-artifact@")]
    assert {step["with"]["name"] for step in downloads} == {"benchmark-refresh", "refresh-resume-data"}
    assert all(step["with"]["digest-mismatch"] == "error" for step in downloads)
    assert all(step["with"]["run-id"] == "${{ inputs.run-id }}" for step in downloads)
    publisher = next(step for step in steps if step.get("id") == "commit")
    assert "BENCHMARK_MEASURED_SHA" in publisher["env"]
    assert "recover_benchmarks.py restore" in publisher["run"]
    assert "pr-benchmarks.sh commit" in publisher["run"]
    assert "always()" in steps[-1]["if"]


def test_batched_utf8_publication_preserves_binary_modes_and_deletions(
    benchmark_repository: tuple[Path, Path, Path, str, dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Reconstruct an identical final Git tree across bounded text batches and a binary upload.

    Args:
        benchmark_repository (tuple[Path, Path, Path, str, dict[str, str]]): Synthetic independent Git object stores.
        monkeypatch (pytest.MonkeyPatch): Select explicit provider and deterministic pacing.

    Returns:
        None: Multiple tree batches retain exact bytes, executable modes and deletions with one binary POST.
    """
    from unittest.mock import Mock

    from hypothesis_helm.integrations import benchmark_publication as publisher

    checkout, _, remote, parent, environment = benchmark_repository
    content = ("q" * 250 + "\u03bb\r\n").encode()
    for index in range(5):
        (checkout / f"studies/text-{index}.md").write_bytes(content)
    (checkout / "studies/text-0.md").chmod(0o755)
    (checkout / "studies/pixels.png").write_bytes(bytes(range(256)))
    (checkout / "studies/obsolete.svg").unlink()
    git(checkout, environment, "add", "studies")
    git(checkout, environment, "commit", "-m", "Synthetic mixed publication")
    draft = git(checkout, environment, "rev-parse", "HEAD")
    monkeypatch.setattr(publisher, "env", environment)
    monkeypatch.setattr(publisher, "MAX_TREE_BYTES", 1024)
    pause = Mock()
    monkeypatch.setattr(publisher, "_pause", pause)
    # Merge hooks can export a foreign repository context; the selected package snapshot owns child Git reads.
    monkeypatch.setenv("GIT_DIR", str(remote / "missing-hook-context"))
    result = publisher.publish(checkout, "example/example", "feature", parent, draft)
    assert git(remote, environment, "rev-parse", "refs/heads/feature") == result
    assert git(remote, environment, "rev-parse", f"{result}^{{tree}}") == git(checkout, environment, "rev-parse", f"{draft}^{{tree}}")
    assert git(remote, environment, "ls-tree", result, "studies/text-0.md").startswith("100755 ")
    calls = [json.loads(line) for line in Path(environment["BENCHMARK_GH_CALLS"]).read_text().splitlines()]
    assert sum(call["route"] == "blobs" for call in calls) == 1
    assert sum(call["route"] == "trees" for call in calls) >= 2
    assert all(call.args == (1.0,) for call in pause.call_args_list)
