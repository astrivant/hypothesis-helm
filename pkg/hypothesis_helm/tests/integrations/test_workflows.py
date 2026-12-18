"""
Verify the unified CI graph, setup contexts and release artifact handoff.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from graphlib import TopologicalSorter
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from hypothesis_helm.schemas.contracts import mapping, sequence
from hypothesis_helm.tests import PROJECT_ROOT

ROOT = PROJECT_ROOT
STUDY_RUNNER = "${{ inputs.benchmark-backend == 'gpu' && vars.HH_GPU_RUNNER || 'ubuntu-24.04' }}"
MATRIX_RUNNER = "${{ matrix.backend == 'gpu' && vars.HH_GPU_RUNNER || 'ubuntu-24.04' }}"
NATIVE_STUDIES = {"refresh-error-surface", "refresh-stress", "refresh-structural-sparsity"}


def workflows() -> dict[str, dict[str, object]]:
    """
    Read the maintained workflow definitions without interpreting YAML booleans as keys.

    Returns:
        dict[str, dict[str, object]]: Workflow filenames mapped to their definitions.
    """
    return {path.name: mapping(YAML(typ="safe").load(path.read_text())) for path in (ROOT / ".github/workflows").glob("*.yml")}


def all_jobs() -> dict[str, dict[str, object]]:
    """
    Collect jobs across the caller and reusable stages for focused behavior checks.

    Returns:
        dict[str, dict[str, object]]: Uniquely named jobs from every maintained workflow.
    """
    jobs: dict[str, dict[str, object]] = {}
    for document in workflows().values():
        for name, job in mapping(document["jobs"]).items():
            assert name not in jobs, name
            jobs[name] = mapping(job)
    return jobs


def test_ci_limits_paid_capacity_to_explicit_gpu_jobs() -> None:
    """
    Keep ordinary checks on standard runners and bound the explicitly approved GPU routes.

    Returns:
        None: Only the declared GPU checks and optional downstream GPU choice select paid capacity.
    """
    documents = workflows()
    documents["ci/github.yml"] = mapping(YAML(typ="safe").load((ROOT / "ci/github.yml").read_text()))
    for filename, document in documents.items():
        for name, raw in mapping(document["jobs"]).items():
            job = mapping(raw)
            # Reusable workflow calls inherit the runner settings checked in their target file.
            if "uses" not in job:
                if filename == "stage-backends.yml" and name == "gpu":
                    assert job["runs-on"] == "${{ vars.HH_GPU_RUNNER }}"
                    assert job["timeout-minutes"] == 15
                    assert "head.repo.full_name == github.repository" in str(job["if"])
                elif filename == "ci/github.yml" and name == "chart":
                    assert job["runs-on"] == "${{ inputs.execution-backend == 'gpu' && vars.HH_GPU_RUNNER || 'ubuntu-24.04' }}"
                elif filename == "stage-measure.yml" and name in NATIVE_STUDIES | {"refresh-study"}:
                    assert job["runs-on"] == (MATRIX_RUNNER if name == "refresh-study" else STUDY_RUNNER)
                    assert job["timeout-minutes"] == 360
                    assert job["needs"] == "refresh-prepare"
                elif filename == "stage-backend-comparison.yml" and name == "measure":
                    assert job["runs-on"] == MATRIX_RUNNER
                    assert job["timeout-minutes"] == 20
                    assert job["needs"] == "prepare"
                    strategy = mapping(job["strategy"])
                    assert strategy["fail-fast"] is False
                    assert {str(mapping(lane)["backend"]) for lane in sequence(mapping(strategy["matrix"])["include"])} == {
                        "reference",
                        "cpu-vector",
                        "gpu",
                    }
                else:
                    assert job["runs-on"] in {"ubuntu-latest", "ubuntu-24.04"}, (filename, name)


@pytest.mark.parametrize(
    ("backend", "runner", "exit_code"),
    [("reference", "", 0), ("cpu-vector", "", 0), ("gpu", "", 1), ("gpu", "synthetic-gpu", 0), ("unknown", "", 1)],
)
def test_refresh_backend_preflight(backend: str, runner: str, exit_code: int) -> None:
    """
    Reject unavailable GPU capacity or unknown backends before starting study jobs.

    Args:
        backend (str): Synthetic manual backend selection.
        runner (str): Synthetic configured runner label, or missing configuration.
        exit_code (int): Expected preflight outcome.

    Returns:
        None: The actual workflow guard accepts CPU routes and only configured GPU requests.
    """
    steps = [mapping(step) for step in sequence(all_jobs()["refresh-request"]["steps"])]
    preflight = next(step for step in steps if "GPU_RUNNER" in mapping(step.get("env", {})))
    result = subprocess.run(
        ["bash", "-e", "-c", str(preflight["run"])],
        env={"EXECUTION_BACKEND": backend, "GPU_RUNNER": runner},
        capture_output=True,
        text=True,
    )
    assert result.returncode == exit_code, result.stderr


def test_workflow_references_and_dependencies() -> None:
    """
    Keep one workflow entry point with valid local actions and acyclic job dependencies.

    Returns:
        None: All jobs appear in one run and their prerequisites resolve.
    """
    documents = workflows()
    assert set(documents) == {
        "ci.yml",
        "stage-test.yml",
        "stage-build.yml",
        "stage-measure.yml",
        "stage-deploy.yml",
        "stage-backends.yml",
        "stage-backend-comparison.yml",
        "stage-benchmark-recovery.yml",
    }
    workflow_dependencies: dict[str, set[str]] = {name: set() for name in documents}
    for filename, document in documents.items():
        if filename != "ci.yml":
            assert set(mapping(document["on"])) == {"workflow_call"}
            assert "concurrency" not in document  # Only the caller owns cancellation for the run.
        jobs = mapping(document["jobs"])
        dependencies: dict[str, set[str]] = {}
        for job_id, raw in jobs.items():
            job = mapping(raw)
            assert job.get("name"), (filename, job_id)
            needs = job.get("needs", [])
            dependencies[job_id] = {needs} if isinstance(needs, str) else {str(item) for item in sequence(needs)}
            assert dependencies[job_id] <= jobs.keys(), (filename, job_id, dependencies[job_id])
            if "uses" in job:
                called = Path(str(job["uses"]))
                assert called.parent.as_posix() == ".github/workflows"
                workflow_dependencies[filename].add(called.name)
                assert called.name in documents and (ROOT / called).is_file()
                declared = mapping(mapping(mapping(documents[called.name]["on"])["workflow_call"]).get("inputs", {}))
                assert set(mapping(job.get("with", {}))) <= declared.keys()
            for raw_step in sequence(job.get("steps", [])):
                action = str(mapping(raw_step).get("uses", ""))
                if action.startswith("./"):
                    assert (ROOT / action / "action.yml").is_file(), action
        assert set(TopologicalSorter(dependencies).static_order()) == jobs.keys()
    assert set(TopologicalSorter(workflow_dependencies).static_order()) == documents.keys()
    reachable, pending = set(), {"ci.yml"}
    while pending:
        name = pending.pop()
        reachable.add(name)
        pending.update(workflow_dependencies[name] - reachable)
    assert reachable == documents.keys()


def test_release_requires_all_verification_and_matching_artifacts() -> None:
    """
    Keep tag-only publishing behind every verification job and its exact built distributions.

    Returns:
        None: Release gates cannot be bypassed and the builder's artifact matches the publisher's download.
    """
    documents = workflows()
    release = documents["ci.yml"]
    triggers = mapping(release["on"])
    assert triggers["push"] == {"branches": ["main"], "tags": ["v[0-9]*"]}
    assert "pull_request" in triggers
    jobs = all_jobs()
    publish = jobs["publish"]
    assert "needs" not in publish
    assert jobs["deploy-stage"]["needs"] == "verification"
    assert jobs["deploy-stage"]["secrets"] == "inherit"
    # No status override: GitHub's implicit success() still rejects failed or skipped prerequisites.
    assert publish["if"] == "${{ github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v') }}"
    assert publish["environment"] == "pypi"
    build = jobs["build"]
    build_steps = [mapping(step) for step in sequence(build["steps"])]
    publish_steps = [mapping(step) for step in sequence(publish["steps"])]
    upload = next(step for step in build_steps if str(step.get("uses", "")).startswith("actions/upload-artifact@"))
    download = next(step for step in publish_steps if str(step.get("uses", "")).startswith("actions/download-artifact@"))
    assert mapping(upload["with"])["name"] == mapping(download["with"])["name"]
    assert "package-version.outputs.version" in str(mapping(upload["with"])["name"])
    for steps in (build_steps, publish_steps):
        version = next(step for step in steps if step.get("id") == "package-version")
        assert "--tag" in str(version["run"])
        stamp = next(step for step in steps if step.get("run") == 'poetry version "$PACKAGE_VERSION"')
        assert mapping(stamp["env"])["PACKAGE_VERSION"] == "${{ steps.package-version.outputs.version }}"
        distribution = next(
            step for step in steps if str(step.get("run", "")).startswith("poetry build") or "poetry publish" in str(step.get("run", ""))
        )
        assert steps.index(version) < steps.index(stamp) < steps.index(distribution)
    catalog = next(step for step in build_steps if "hypothesis-helm-catalog --check" in str(step.get("run", "")))
    assert catalog["if"] == "startsWith(github.ref, 'refs/tags/')"


def test_refresh_is_optional_and_retains_matrix_barriers() -> None:
    """
    Reserve full measurements for manual requests without skipping release verification.

    Returns:
        None: Ordinary CI remains parallel; refresh waits for verification and every study before publication.
    """
    document = workflows()["ci.yml"]
    inputs = mapping(mapping(mapping(document["on"])["workflow_dispatch"])["inputs"])
    assert inputs["refresh"] == {
        "description": "Run benchmarks on main or a PR branch and commit updated graphs after verification",
        "type": "boolean",
        "default": False,
    }
    jobs = all_jobs()
    for name in ("go", "checks", "python-tests", "sharded-chart", "build", "smoke"):
        assert "needs" not in jobs[name] and "if" not in jobs[name]
    for name, job in jobs.items():
        if name == "refresh-comparison":
            assert job["uses"] == "./.github/workflows/stage-backend-comparison.yml"
            assert job["needs"] == "refresh-request"
            assert job["if"] == "${{ github.event_name == 'workflow_dispatch' && inputs.refresh && inputs.benchmark-backend == 'gpu' }}"
        elif name.startswith("refresh-") or name == "smoke":
            expected = MATRIX_RUNNER if name == "refresh-study" else STUDY_RUNNER if name in NATIVE_STUDIES else "ubuntu-latest"
            assert job["runs-on"] == expected, name
    inputs_job = jobs["refresh-prepare-inputs"]
    assert inputs_job["if"] == "${{ github.event_name == 'workflow_dispatch' && inputs.refresh }}"
    assert inputs_job["needs"] == "refresh-request"
    assert set(sequence(jobs["refresh-prepare"]["needs"])) == {"refresh-prepare-inputs", "refresh-prepare-checks"}
    assert jobs["measure-stage"]["needs"] == "verification"
    study = jobs["refresh-study"]
    assert study["needs"] == "refresh-prepare"
    assert mapping(study["strategy"])["fail-fast"] is False
    assert "max-parallel" not in mapping(study["strategy"])
    assert set(sequence(jobs["refresh-finish"]["needs"])) == {
        "refresh-request",
        "refresh-prepare",
        "refresh-study",
        "refresh-error-surface-merge",
        "refresh-stress-merge",
        "refresh-structural-sparsity-merge",
        "refresh-comparison",
    }
    # Optional jobs cannot block the tag-only publisher.
    assert jobs["deploy-stage"]["needs"] == "verification"
    assert mapping(document["concurrency"])["cancel-in-progress"] == "${{ github.event_name == 'pull_request' }}"


def test_preparation_shards_verify_the_rebuilt_snapshot_before_studies() -> None:
    """
    Test generated inputs on eight runners before publishing the shared study workspace.

    Returns:
        None: All shards restore one snapshot, build native coverage and gate every study.
    """
    jobs = all_jobs()
    inputs = jobs["refresh-prepare-inputs"]
    checks = jobs["refresh-prepare-checks"]
    prepared = jobs["refresh-prepare"]
    strategy = mapping(checks["strategy"])
    assert mapping(strategy["matrix"])["shard"] == list(range(1, 9))
    assert strategy["fail-fast"] is False
    assert checks["needs"] == "refresh-prepare-inputs"
    assert set(sequence(prepared["needs"])) == {"refresh-prepare-inputs", "refresh-prepare-checks"}
    for job in (checks, prepared):
        assert "if" not in job and "continue-on-error" not in job
        steps = [mapping(step) for step in sequence(job["steps"])]
        assert all("continue-on-error" not in step for step in steps)
        download = next(step for step in steps if str(step.get("uses", "")).startswith("actions/download-artifact@"))
        assert mapping(download["with"])["name"] == "refresh-inputs"
    input_steps = [mapping(step) for step in sequence(inputs["steps"])]
    assert any("--ci-phase prepare-inputs" in str(step.get("run", "")) for step in input_steps)
    upload = next(step for step in input_steps if str(step.get("uses", "")).startswith("actions/upload-artifact@"))
    assert mapping(upload["with"])["name"] == "refresh-inputs"
    steps = [mapping(step) for step in sequence(checks["steps"])]
    restore = next(step for step in steps if "tar -xzf" in str(step.get("run", "")))
    renderer = next(step for step in steps if "hypothesis-helm-renderer --build" in str(step.get("run", "")))
    run = next(step for step in steps if "operations.sh checks" in str(step.get("run", "")))
    assert steps.index(restore) < steps.index(renderer) < steps.index(run)
    assert mapping(run["env"])["SUITE_SHARD"] == "${{ matrix.shard }}/8"
    assert '-p hypothesis_helm.tests.sharding --suite-shard "$SUITE_SHARD"' in str(run["run"])
    assert "--ignore=tests/release" in str(run["run"])
    release_steps = [mapping(step) for step in sequence(jobs["release-tools"]["steps"])]
    assert any("pytest tests/release" in str(step.get("run", "")) for step in release_steps)
    assert jobs["measure-stage"]["needs"] == "verification"
    assert "--junitxml=" in str(run["run"])
    results = next(step for step in steps if str(step.get("uses", "")).startswith("actions/upload-artifact@"))
    assert results["if"] == "${{ always() }}"
    assert mapping(results["with"])["name"] == "refresh-prepare-tests-${{ matrix.shard }}"
    final_steps = [mapping(step) for step in sequence(prepared["steps"])]
    assert any('--ci-phase prepare-finalize --root "$ROOT"' in str(step.get("run", "")) for step in final_steps)
    for name in ("refresh-study", "refresh-error-surface", "refresh-stress", "refresh-structural-sparsity"):
        assert jobs[name]["needs"] == "refresh-prepare"


def test_pr_benchmarks_are_a_required_commit_bound_manual_gate() -> None:
    """
    Require an explicit PR benchmark status and fresh CI on the resulting graph commit.

    Returns:
        None: Skipped manual jobs cannot unlock merges and publication cannot bypass the benchmark matrix.
    """
    jobs = all_jobs()
    verification = mapping(jobs["verification"])
    assert verification["if"] == "${{ always() }}"
    assert set(sequence(verification["needs"])) == {"test-stage", "build-stage", "backend-stage"}
    request = mapping(jobs["refresh-request"])
    assert request["if"] == "${{ github.event_name == 'workflow_dispatch' && inputs.refresh }}"
    finish = mapping(jobs["refresh-finish"])
    steps = [mapping(step) for step in sequence(finish["steps"])]
    assert any('--ci-phase graphs --root "$ROOT"' in str(step.get("run", "")) for step in steps)
    assert not any("--ci-phase finish" in str(step.get("run", "")) for step in steps)
    commit = next(step for step in steps if step.get("id") == "commit")
    assert "EXPECTED_BASE_SHA" not in mapping(commit["env"])
    checkout = next(step for step in steps if str(step.get("uses", "")).startswith("actions/checkout@"))
    assert mapping(checkout["with"])["ref"] == "${{ github.sha }}"
    assert mapping(checkout["with"])["fetch-depth"] == 0
    result = mapping(jobs["pr-benchmark-result"])
    assert "always()" in str(result["if"]) and "workflow_dispatch" in str(result["if"])
    assert "inputs.pull-request != ''" in str(result["if"])
    assert set(sequence(result["needs"])) == {"refresh-request", "refresh-finish"}
    settings = mapping(YAML(typ="safe").load((ROOT / ".github/settings.yml").read_text()))
    branch = mapping(sequence(settings["branches"])[0])
    checks = mapping(mapping(branch["protection"])["required_status_checks"])
    assert checks["strict"] is True
    assert set(sequence(checks["contexts"])) == {"CI verification", "PR benchmark results"}
    # Never reuse the custom status name for a conditionally skipped Actions job.
    assert all(mapping(job)["name"] != "PR benchmark results" for job in jobs.values())


@pytest.mark.parametrize("available", [False, True])
def test_main_refresh_requires_publication_credentials_before_measurement(available: bool) -> None:
    """
    Fail before costly studies when protected main cannot accept their publication.

    Args:
        available (bool): Whether the dedicated publication secret has been configured.

    Returns:
        None: Main requires its dedicated credential while PR publishing retains the normal Actions token.
    """
    documents = workflows()
    jobs = all_jobs()
    caller_secrets = mapping(jobs["measure-stage"]["secrets"])
    assert caller_secrets == {"BENCHMARK_PUBLISH_TOKEN": "${{ secrets.BENCHMARK_PUBLISH_TOKEN }}"}
    declared = mapping(mapping(mapping(documents["stage-measure.yml"]["on"])["workflow_call"])["secrets"])
    assert mapping(declared["BENCHMARK_PUBLISH_TOKEN"])["required"] is False
    steps = [mapping(step) for step in sequence(jobs["refresh-request"]["steps"])]
    preflight = next(step for step in steps if "PUBLISH_TOKEN_AVAILABLE" in mapping(step.get("env", {})))
    assert preflight["if"] == (
        "${{ inputs.pull-request == '' && github.ref == format('refs/heads/{0}', github.event.repository.default_branch) }}"
    )
    result = subprocess.run(
        ["bash", "-e", "-c", str(preflight["run"])],
        env={"PUBLISH_TOKEN_AVAILABLE": str(available).lower()},
        capture_output=True,
        text=True,
    )
    assert result.returncode == (0 if available else 1), result.stderr
    if not available:
        assert "BENCHMARK_PUBLISH_TOKEN" in result.stdout
    finish = [mapping(step) for step in sequence(jobs["refresh-finish"]["steps"])]
    checkout = next(step for step in finish if str(step.get("uses", "")).startswith("actions/checkout@"))
    assert mapping(checkout["with"])["token"] == "${{ inputs.pull-request == '' && secrets.BENCHMARK_PUBLISH_TOKEN || github.token }}"
    commit = next(step for step in finish if step.get("id") == "commit")
    assert mapping(commit["env"])["GH_TOKEN"] == "${{ github.token }}"
    assert mapping(commit["env"])["BENCHMARK_PUBLISH_TOKEN"] == (
        "${{ inputs.pull-request == '' && secrets.BENCHMARK_PUBLISH_TOKEN || '' }}"
    )


def test_setup_receives_workflow_resolved_cache_policy() -> None:
    """
    Resolve repository variables before entering the composite action's restricted context.

    Returns:
        None: Every setup call honors manual and repository cache switches without invalid vars expressions.
    """
    assert mapping(workflows()["stage-test.yml"]["env"])["HH_BINARY_CACHE"] == (
        "${{ vars.HH_BINARY_CACHE != 'false' && (github.event_name != 'workflow_dispatch' || inputs.binary-cache) }}"
    )
    setup_text = (ROOT / ".github/actions/setup-project/action.yml").read_text()
    assert "vars." not in setup_text
    assert "inputs.binary-cache == 'true'" in setup_text
    for raw_job in all_jobs().values():
        job = mapping(raw_job)
        assert "ubuntu-latest-8-cores" not in str(job.get("runs-on", ""))
        for raw_step in sequence(job.get("steps", [])):
            step = mapping(raw_step)
            if step.get("uses") in {"./.github/actions/setup-project", "./"}:
                assert mapping(step["with"])["binary-cache"] == "${{ env.HH_BINARY_CACHE }}"


def test_go_jobs_test_every_module_without_python_setup() -> None:
    """
    Start native tests independently of Python dependency resolution and use each module's Go version.

    Returns:
        None: Every Go module has an isolated test job with its own dependency cache.
    """
    job = all_jobs()["go"]
    matrix = mapping(mapping(job["strategy"])["matrix"])
    modules = {str(mapping(item)["module"]) for item in sequence(matrix["include"])}
    assert modules == {str(path.parent.relative_to(ROOT)) for path in ROOT.glob("pkg/**/go.mod")}
    steps = [mapping(step) for step in sequence(job["steps"])]
    assert {str(step["uses"]).split("@")[0] for step in steps if "uses" in step} == {"actions/checkout", "actions/setup-go"}
    setup = next(step for step in steps if str(step.get("uses", "")).startswith("actions/setup-go@"))
    assert mapping(setup["with"])["go-version-file"] == "${{ matrix.module }}/go.mod"
    assert mapping(setup["with"])["cache-dependency-path"] == "${{ matrix.module }}/go.sum"
    test = next(step for step in steps if "run" in step)
    assert mapping(test["env"])["GO_MODULE"] == "${{ matrix.module }}"
    assert test["run"] == 'go -C "$GO_MODULE" test -v -timeout 10m ./...'


def test_python_setup_reuses_locked_environment_without_resolving() -> None:
    """
    Cache the exact Python environment while always installing the current checkout's editable packages.

    Returns:
        None: Setup bounds installation, shows progress and invalidates caches when either package changes.
    """
    action = mapping(YAML(typ="safe").load((ROOT / ".github/actions/setup-project/action.yml").read_text()))
    steps = [mapping(step) for step in sequence(mapping(action["runs"])["steps"])]
    restore = next(step for step in steps if step.get("id") == "python-cache")
    cache = mapping(restore["with"])
    for coordinate in ("runner.os", "runner.arch", "steps.python.outputs.python-version", "poetry-2.1.3", "inputs.execution-backend"):
        assert coordinate in str(cache["key"])
    for path in (
        "poetry.lock",
        "pyproject.toml",
        "pkg/hypothesis_helm_benchmarking/pyproject.toml",
        ".github/actions/setup-project/action.yml",
    ):
        assert f"'{path}'" in str(cache["key"])
    install = next(step for step in steps if "poetry install" in str(step.get("run", "")))
    assert "if" not in install  # A cache hit must still refresh the editable project installs.
    environment = mapping(install["env"])
    assert environment["POETRY_KEYRING_ENABLED"] == environment["POETRY_INSTALLER_RE_RESOLVE"] == "false"
    command = str(install["run"])
    assert "poetry check --lock" in command
    assert "timeout --signal=TERM --kill-after=30s 10m poetry install" in command
    assert "extras=(--extras benchmarking)" in command
    assert '"${extras[@]}" --with dev --no-interaction --no-ansi -v' in command
    assert "cpu-vector) extras+=(--extras cpu)" in command
    assert "gpu) extras+=(--extras gpu)" in command
    assert environment["EXECUTION_BACKEND"] == "${{ inputs.execution-backend }}"
    save = next(step for step in steps if "python-cache.outputs.cache-hit" in str(step.get("if", "")))
    assert mapping(save["with"])["path"] == cache["path"]
    assert mapping(save["with"])["key"] == "${{ steps.python-cache.outputs.cache-primary-key }}"
    assert steps.index(restore) < steps.index(install) < steps.index(save)
    setup_go = next(step for step in steps if str(step.get("uses", "")).startswith("actions/setup-go@"))
    assert mapping(setup_go["with"])["go-version-file"] == "pkg/hypothesis_helm/compiler/assets/renderer/go.mod"


def test_python_matrix_partitions_tests_and_artifacts() -> None:
    """
    Keep lint independent while every Python shard uses its runner's available CPUs.

    Returns:
        None: All shards run, retain distinct reports and participate in the release gate.
    """
    jobs = all_jobs()
    job = mapping(jobs["python-tests"])
    strategy = mapping(job["strategy"])
    assert strategy["fail-fast"] is False
    assert mapping(strategy["matrix"])["shard"] == list(range(1, 9))
    assert job["name"] == "Python tests (${{ matrix.shard }}/8)"
    steps = [mapping(step) for step in sequence(job["steps"])]
    test = next(step for step in steps if "--suite-shard" in str(step.get("run", "")))
    assert mapping(test["env"])["SUITE_SHARD"] == "${{ matrix.shard }}/8"
    assert "bash scripts/run-pr-tests.sh" in str(test["run"])
    assert "-p hypothesis_helm.tests.sharding" in str(test["run"])
    assert "-n auto --dist worksteal" in str(test["run"])
    upload = next(step for step in steps if str(step.get("uses", "")).startswith("actions/upload-artifact@"))
    assert "matrix.shard" in str(mapping(upload["with"])["name"])
    assert "always()" in str(upload["if"])
    assert all("pre-commit" not in str(step.get("run", "")) for step in steps)


def test_coverage_combines_every_shard_before_publishing() -> None:
    """
    Merge worker measurements instead of averaging percentages or publishing a single shard.

    Returns:
        None: All shard databases are required and coverage reports remain available on PRs.
    """
    document = workflows()["ci.yml"]
    jobs = all_jobs()
    test_steps = [mapping(step) for step in sequence(mapping(jobs["python-tests"])["steps"])]
    test = next(step for step in test_steps if "--suite-shard" in str(step.get("run", "")))
    assert mapping(test["env"])["COVERAGE_FILE"] == ".cache/tests/.coverage.${{ matrix.shard }}"
    assert "--cov --cov-config=pyproject.toml --cov-report=" in str(test["run"])
    job = mapping(jobs["coverage"])
    assert job["needs"] == "python-tests" and "if" not in job
    steps = [mapping(step) for step in sequence(job["steps"])]
    download = next(step for step in steps if str(step.get("uses", "")).startswith("actions/download-artifact@"))
    assert mapping(download["with"])["pattern"] == "python-test-results-*"
    assert "merge-multiple" not in mapping(download["with"])
    combine = next(str(step["run"]) for step in steps if "coverage combine" in str(step.get("run", "")))
    assert "for shard in 1 2 3 4 5 6 7 8; do" in combine and "test -s " in combine
    assert "coverage combine .cache/coverage-shards/python-test-results-*/.coverage.*" in combine
    assert "coverage json -o coverage.json" in combine
    assert mapping(document["permissions"]) == {"contents": "read"}


def test_coverage_badge_only_writes_on_successful_default_branch_pushes() -> None:
    """
    Keep badge updates out of PRs and releases, with one writer and a reviewed action revision.

    Returns:
        None: Only the badge job can publish its merged result and unchanged badges are skipped.
    """
    jobs = all_jobs()
    job = mapping(jobs["coverage-badge"])
    assert job["needs"] == "coverage"
    assert (
        job["if"] == "${{ github.event_name == 'push' && github.ref == format('refs/heads/{0}', github.event.repository.default_branch) }}"
    )
    assert mapping(job["permissions"]) == {"contents": "write"}
    assert mapping(job["concurrency"])["group"] == "coverage-badge"
    steps = [mapping(step) for step in sequence(job["steps"])]
    # The nested v3 checkout only removes direct headers, not newer includeIf credentials.
    checkout = next(step for step in steps if str(step.get("uses", "")).startswith("actions/checkout@"))
    assert checkout["uses"] == "actions/checkout@v5"
    action = next(step for step in steps if str(step.get("uses", "")).startswith("we-cli/coverage-badge-action@"))
    assert action["uses"] == "we-cli/coverage-badge-action@8a0b6ee05f6dd0f294089cbe7a848452a2b43eef"
    assert action["if"] == "steps.badge.outputs.changed == 'true'"
    assert jobs["deploy-stage"]["needs"] == "verification"


def test_chart_workflow_restores_shard_caches_and_comparison_history() -> None:
    """
    Keep incremental CI, fresh security validation and tag release coverage wired together.

    Returns:
        None: Independent caches persist complete evidence and tags force new property tests.
    """
    job = all_jobs()["sharded-chart"]
    assert job["runs-on"] == "ubuntu-latest"
    matrix = mapping(mapping(job["strategy"])["matrix"])
    assert matrix["include"] == [{"shard": index, "number": index + 1} for index in range(3)]
    assert "shard ${{ matrix.number }}/3" in str(job["name"])
    steps = [mapping(step) for step in sequence(job["steps"])]
    checkout = next(step for step in steps if str(step.get("uses", "")).startswith("actions/checkout@"))
    assert mapping(checkout["with"])["fetch-depth"] == 0
    restore = next(step for step in steps if step.get("id") == "outcomes")
    settings = mapping(restore["with"])
    for coordinate in ("matrix.kubernetes", "matrix.shard", "runner.os", "runner.arch"):
        assert coordinate in str(settings["key"])
        assert coordinate in str(settings["restore-keys"])
    test = next(step for step in steps if step.get("id") == "hypothesis")
    options = mapping(test["with"])
    assert options["incremental"] == options["kubesec"] == "true"
    assert options["cache-dir"] == settings["path"]
    assert "refs/tags/" in str(options["rerun"]) and "'all'" in str(options["rerun"])
    save = next(step for step in steps if str(step.get("uses", "")).startswith("actions/cache/save@"))
    assert "always()" in str(save["if"])
    assert mapping(save["with"])["path"] == settings["path"]


def test_error_surface_has_eight_isolated_shards() -> None:
    """
    Partition the costly surface on its selected backend and join before publishing.

    Returns:
        None: The study cannot publish until all eight shards have been verified.
    """
    jobs = all_jobs()
    shard = mapping(jobs["refresh-error-surface"])
    assert shard["runs-on"] == STUDY_RUNNER
    strategy = mapping(shard["strategy"])
    assert mapping(strategy["matrix"])["shard"] == list(range(8))
    assert mapping(strategy["matrix"])["include"] == [{"shard": index, "number": index + 1} for index in range(8)]
    assert "matrix.number" in str(shard["name"])
    assert mapping(shard["env"])["SHARD"] == "${{ matrix.shard }}"
    assert strategy["max-parallel"] == 8
    assert strategy["fail-fast"] is False
    merge = mapping(jobs["refresh-error-surface-merge"])
    assert set(sequence(merge["needs"])) == {"refresh-prepare", "refresh-error-surface"}
    merge_step = next(
        mapping(step) for step in sequence(merge["steps"]) if mapping(step).get("name") == "Merge verified measurements and generate plots"
    )
    command = str(merge_step["run"])
    assert command.index("--merge-shards") < command.index("polynomial-surface") < command.index("--study error-surface-quartic")
    assert '--execution-backend "$EXECUTION_BACKEND" polynomial-surface' in command
    assert '"$ROOT/outputs/error-surface-quartic"' in command
    assert '"$ROOT/statuses/error-surface-quartic.tsv"' in command
    assert "refresh-error-surface-merge" in sequence(mapping(jobs["refresh-finish"])["needs"])


@pytest.mark.parametrize("study", ["stress", "structural-sparsity"])
def test_study_has_six_isolated_shards(study: str) -> None:
    """
    Keep paired comparisons on six runners of the selected backend before publication.

    Args:
        study (str): Study distributed over six independent jobs.

    Returns:
        None: Every shard is required and can finish independently of failed peers.
    """
    jobs = all_jobs()
    shard = mapping(jobs[f"refresh-{study}"])
    assert shard["runs-on"] == STUDY_RUNNER
    strategy = mapping(shard["strategy"])
    assert mapping(strategy["matrix"])["shard"] == list(range(6))
    assert mapping(strategy["matrix"])["include"] == [{"shard": index, "number": index + 1} for index in range(6)]
    assert "matrix.number" in str(shard["name"])
    assert mapping(shard["env"])["SHARD"] == "${{ matrix.shard }}"
    assert strategy["max-parallel"] == 6
    assert strategy["fail-fast"] is False
    steps = [mapping(step) for step in sequence(shard["steps"])]
    measure = next(str(step["run"]) for step in steps if "--shard-index" in str(step.get("run", "")))
    assert f'hypothesis-helm-benchmark --execution-backend "$EXECUTION_BACKEND" {study}' in measure
    assert '--shard-index "$SHARD" --shard-count 6' in measure
    merge = mapping(jobs[f"refresh-{study}-merge"])
    assert set(sequence(merge["needs"])) == {"refresh-prepare", f"refresh-{study}"}
    assert f"refresh-{study}-merge" in sequence(mapping(jobs["refresh-finish"])["needs"])


def test_sharded_study_verifiers_use_poetry_environment() -> None:
    """
    Run dependency-bearing verifiers in the same environment as the measured studies.

    Returns:
        None: Merge jobs use the installed project dependencies instead of system Python.
    """
    jobs = all_jobs()
    for study in ("stress", "error-surface", "structural-sparsity"):
        steps = [mapping(step) for step in sequence(mapping(jobs[f"refresh-{study}-merge"])["steps"])]
        verification = next(str(step["run"]) for step in steps if "verify-measurements.py" in str(step.get("run", "")))
        assert f'poetry run python "$ROOT/verify-measurements.py" "$ROOT" --study {study}' in verification
        assert not any(line.lstrip().startswith("python ") for line in verification.splitlines())


@pytest.mark.parametrize(("repository", "shards"), [("bitnami", 20), ("prometheus", 80)])
def test_repository_scan_is_manual_with_matching_shards(repository: str, shards: int) -> None:
    """
    Allow manually requested branch scans without starting them on ordinary pushes or PR events.

    Args:
        repository (str): Manually selected chart source.
        shards (int): Expected number of values partitions for that repository.

    Returns:
        None: The matrix, labels and CLI agree on the partition count before verified publication.
    """
    jobs = all_jobs()
    scan = mapping(jobs[f"{repository}-scan"])
    assert "workflow_dispatch" in str(scan["if"]) and "refs/heads/main" not in str(scan["if"])
    assert scan["runs-on"] == "ubuntu-latest"
    assert mapping(mapping(scan["strategy"])["matrix"])["shard"] == list(range(1, shards + 1))
    assert mapping(scan["strategy"])["max-parallel"] == shards
    assert f"${{{{ matrix.shard }}}}/{shards}" in str(scan["name"])
    steps = [mapping(step) for step in sequence(scan["steps"])]
    action = next(step for step in steps if step.get("uses") == "./")
    settings = mapping(action["with"])
    capacity = next(step for step in steps if step.get("id") == "capacity")
    assert 'echo "jobs=$(nproc)" >>"$GITHUB_OUTPUT"' == capacity["run"]
    assert settings["jobs"] == "${{ steps.capacity.outputs.jobs }}"
    assert settings["shard"] == f"${{{{ matrix.shard }}}}/{shards}"
    directory = "bitnami-charts" if repository == "bitnami" else "prometheus-community-helm-charts"
    assert settings["chart"] == f"third_party/{directory}"
    if repository == "bitnami":
        assert scan["timeout-minutes"] == 24
        assert settings["max-depth"] == "2"
        assert settings["execution-backend"] == "reference"
        assert "filter" not in settings and "expand-failures" not in settings
        assert settings["filter-topology"] == settings["filter-random"] == "2"
        assert settings["max-examples"] == "3"
        assert settings["chart-timeout"] == "45s" and settings["scan-timeout"] == "12m"
        report_script = (ROOT / ".github/repository-report.sh").read_text()
        assert "title=Bitnami\n        shards=20" in report_script
        assert "!inputs.cpu-only" in str(mapping(jobs["gpu"])["if"])
    else:
        assert settings["filter"] == "true"
    assert settings["run-id"] == f"{repository}-${{{{ github.run_id }}}}-${{{{ github.run_attempt }}}}"
    evidence = next(step for step in steps if str(step.get("uses", "")).startswith("actions/upload-artifact@"))
    assert evidence["if"] == "${{ always() && steps.scan.outputs.report-dir != '' }}"
    upload = mapping(evidence["with"])
    assert upload["name"] == f"{repository}-aggregation-${{{{ matrix.shard }}}}-of-{shards}"
    assert upload["path"] == "${{ steps.scan.outputs.report-dir }}/aggregation.json"
    assert upload["include-hidden-files"] is True
    assert upload["if-no-files-found"] == "error"
    if repository == "prometheus":
        restore = next(str(step["run"]) for step in steps if "submodule update" in str(step.get("run", "")))
        assert "https://github.com/prometheus-community/helm-charts.git" in restore
    publish = mapping(jobs[f"{repository}-publish"])
    assert "workflow_dispatch" in str(publish["if"]) and "refs/heads/main" not in str(publish["if"])
    assert mapping(publish["permissions"]) == {"contents": "write", "actions": "write"}
    dependencies = {f"{repository}-request", f"{repository}-scan", "refresh-finish"}
    if repository == "prometheus":
        dependencies.add("bitnami-publish")
    assert set(sequence(publish["needs"])) == dependencies
    assert "always()" in str(publish["if"])
    publish_steps = [mapping(step) for step in sequence(publish["steps"])]
    download = next(step for step in publish_steps if str(step.get("uses", "")).startswith("actions/download-artifact@"))
    assert mapping(download["with"])["pattern"] == f"{repository}-aggregation-*-of-{shards}"
    assert mapping(download["with"])["path"] == f".cache/{repository}-shards"
    assert mapping(download["with"]).get("merge-multiple", False) is False
    publication = next(step for step in publish_steps if step.get("run") == f"bash .github/repository-report.sh {repository}")
    assert mapping(publication["env"])["DEFAULT_BRANCH"] == "${{ github.event.repository.default_branch }}"
    assert mapping(publication["env"])["GH_TOKEN"] == "${{ github.token }}"
    checkout = next(step for step in publish_steps if str(step.get("uses", "")).startswith("actions/checkout@"))
    assert mapping(checkout["with"])["ref"] == "${{ github.ref_name }}"
    request = mapping(jobs[f"{repository}-request"])
    request_steps = [mapping(step) for step in sequence(request["steps"])]
    guard = str(request_steps[0]["run"])
    assert "refs/heads/*" in guard and "REFRESH_REQUESTED" not in guard
    assert f"inputs.{repository}-scan" in str(request["if"])
    inputs = mapping(mapping(mapping(workflows()["ci.yml"]["on"])["workflow_dispatch"])["inputs"])
    assert mapping(inputs[f"{repository}-scan"])["default"] is False
    assert jobs["deploy-stage"]["needs"] == "verification"


@pytest.mark.parametrize("repository", ["bitnami", "prometheus"])
@pytest.mark.parametrize("available", [False, True])
def test_scan_requires_publication_credentials_before_measurement(repository: str, available: bool) -> None:
    """
    Check protected-branch credentials before scheduling a repository scan.

    Args:
        repository (str): Requested chart repository.
        available (bool): Whether the dedicated publication secret has been configured.

    Returns:
        None: The default branch requires its publication token; other branches use the Actions token.
    """
    jobs = all_jobs()
    steps = [mapping(step) for step in sequence(jobs[f"{repository}-request"]["steps"])]
    preflight = steps[1]
    condition = "github.ref == format('refs/heads/{0}', github.event.repository.default_branch)"
    assert preflight["if"] == "${{ " + condition + " }}"
    assert mapping(preflight["env"])["PUBLISH_TOKEN_AVAILABLE"] == "${{ secrets.BENCHMARK_PUBLISH_TOKEN != '' }}"
    result = subprocess.run(
        ["bash", "-e", "-c", str(preflight["run"])],
        env={"PUBLISH_TOKEN_AVAILABLE": str(available).lower()},
        capture_output=True,
        text=True,
    )
    assert result.returncode == (0 if available else 1), result.stderr
    if not available:
        assert "BENCHMARK_PUBLISH_TOKEN" in result.stdout
    publish = [mapping(step) for step in sequence(jobs[f"{repository}-publish"]["steps"])]
    checkout = next(step for step in publish if str(step.get("uses", "")).startswith("actions/checkout@"))
    assert mapping(checkout["with"])["token"] == "${{ " + condition + " && secrets.BENCHMARK_PUBLISH_TOKEN || github.token }}"


@pytest.mark.parametrize(
    ("ref", "response", "status"),
    [("HEAD", "a" * 40, 0), ("tags/chart/1.2.3", "b" * 40, 0), ("c" * 40, "c" * 40, 0), ("missing", "", 1), ("HEAD", "null", 0)],
)
def test_bitnami_resolves_one_remote_commit(tmp_path: Path, ref: str, response: str, status: int) -> None:
    """
    Resolve upstream HEAD or a configured ref before handing one immutable commit to every scan shard.

    Args:
        tmp_path (Path): Isolated GitHub CLI stub and job output files.
        ref (str): Configured remote reference.
        response (str): Commit SHA returned by GitHub, or a malformed response.
        status (int): GitHub API exit status.

    Returns:
        None: Valid refs produce one shared SHA; missing refs and malformed responses stop the request job.
    """
    document = workflows()["stage-measure.yml"]
    assert mapping(document["env"])["BITNAMI_REMOTE_REF"] == "${{ vars.BITNAMI_REMOTE_REF || 'HEAD' }}"
    jobs = all_jobs()
    request = jobs["bitnami-request"]
    assert mapping(request["outputs"])["sha"] == "${{ steps.source.outputs.sha }}"
    steps = [mapping(step) for step in sequence(request["steps"])]
    resolver = next(step for step in steps if step.get("id") == "source")
    gh = tmp_path / "gh"
    gh.write_text(
        f"#!{sys.executable}\nimport json, sys\nfrom pathlib import Path\n"
        "Path('calls.json').write_text(json.dumps(sys.argv[1:]))\n"
        f"print({response!r})\nsys.exit({status})\n"
    )
    gh.chmod(0o755)
    output = tmp_path / "output"
    summary = tmp_path / "summary"
    result = subprocess.run(
        ["bash", "-eo", "pipefail", "-c", str(resolver["run"])],
        cwd=tmp_path,
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "BITNAMI_REMOTE_REF": ref,
            "GITHUB_OUTPUT": str(output),
            "GITHUB_STEP_SUMMARY": str(summary),
        },
        capture_output=True,
        text=True,
    )
    if status or response == "null":
        assert result.returncode != 0 and not output.exists(), result.stderr
    else:
        assert result.returncode == 0, result.stderr
        assert output.read_text() == f"sha={response}\n"
        assert ref in summary.read_text() and response in summary.read_text()
    endpoint = "commits?per_page=1" if ref == "HEAD" else "commits/" + ref.replace("/", "%2F")
    assert json.loads((tmp_path / "calls.json").read_text()) == [
        "api",
        f"repos/bitnami/charts/{endpoint}",
        "--jq",
        ".[0].sha" if ref == "HEAD" else ".sha",
    ]
    scan_steps = [mapping(step) for step in sequence(jobs["bitnami-scan"]["steps"])]
    checkout = next(step for step in scan_steps if mapping(step.get("with", {})).get("repository") == "bitnami/charts")
    assert mapping(checkout["with"])["ref"] == "${{ needs.bitnami-request.outputs.sha }}"
    assert mapping(checkout["with"])["path"] == "third_party/bitnami-charts"
    publish_steps = [mapping(step) for step in sequence(jobs["bitnami-publish"]["steps"])]
    publish = next(step for step in publish_steps if step.get("run") == "bash .github/repository-report.sh bitnami")
    assert mapping(publish["env"])["SCAN_SOURCE_SHA"] == "${{ needs.bitnami-request.outputs.sha }}"


def test_stage_grouping_keeps_independent_work_parallel() -> None:
    """
    Collapse the graph without inserting waits between independent tests or builds.

    Returns:
        None: Stage gates preserve parallel matrices and optional work cannot gate a release.
    """
    documents = workflows()
    stages = mapping(documents["ci.yml"]["jobs"])
    assert set(stages) == {
        "test-stage",
        "build-stage",
        "backend-stage",
        "verification",
        "measure-stage",
        "benchmark-publication-recovery",
        "deploy-stage",
        "release-verification",
    }
    for stage in ("test", "build"):
        job = mapping(stages[f"{stage}-stage"])
        assert "needs" not in job and "if" not in job
        assert job["uses"] == f"./.github/workflows/stage-{stage}.yml"
    backends = mapping(stages["backend-stage"])
    assert set(backends) == {"name", "uses", "with"}
    assert backends["name"] == "Compiled backends"
    assert backends["uses"] == "./.github/workflows/stage-backends.yml"
    assert mapping(backends["with"])["cpu-only"] == (
        "${{ github.event_name == 'workflow_dispatch' && inputs.bitnami-scan && inputs.benchmark-backend != 'gpu' }}"
    )
    tests = mapping(documents["stage-test.yml"]["jobs"])
    assert set(tests) == {
        "go",
        "checks",
        "python-tests",
        "coverage",
        "coverage-badge",
        "sharded-chart",
        "aggregate",
        "smoke",
        "release-tools",
    }
    for job_id in ("go", "checks", "python-tests", "sharded-chart", "smoke", "release-tools"):
        assert "needs" not in mapping(tests[job_id])
    assert mapping(stages["benchmark-publication-recovery"])["needs"] == "verification"
    for stage in ("measure", "deploy"):
        assert mapping(stages[f"{stage}-stage"])["needs"] == "verification"
    measurement = mapping(stages["measure-stage"])
    assert "workflow_dispatch" in str(measurement["if"])
    for option in ("refresh", "bitnami-scan", "prometheus-scan", "pull-request", "binary-cache"):
        assert mapping(measurement["with"])[option] == f"${{{{ inputs.{option} }}}}"
    verification = mapping(stages["verification"])
    assert set(sequence(verification["needs"])) == {"test-stage", "build-stage", "backend-stage"}
    assert verification["name"] == "CI verification" and verification["if"] == "${{ always() }}"
    steps = [mapping(step) for step in sequence(verification["steps"])]
    assert '.result == "success"' in str(steps[0]["run"])
