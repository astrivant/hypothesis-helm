# Repository refresh helpers

<!-- toc:start -->
**Table of contents**

- [Recovering an interrupted refresh](#recovering-an-interrupted-refresh)
- [Parallel refresh on GitHub Actions](#parallel-refresh-on-github-actions)
- [Verified generated-output publication](#verified-generated-output-publication)
- [Recovering completed GitHub measurements](#recovering-completed-github-measurements)
<!-- toc:end -->

[Full refresh command](README.md#reproduce-the-full-project-run) · [Benchmark results](<../../studies/README.md>)

These scripts prepare charts, run measurements, generate plots and publish reports.
The operation inventory lives in `pkg/hypothesis_helm_benchmarking/refresh/plan.py`.

Fresh runs first rebuild and verify the pinned compiler inventory and Kubernetes input catalog, run the Go extractor tests,
build the optional renderer, and regenerate reference documentation. Project checks then exercise those prepared dependencies
before initialization freezes the measured source. See [dependency preparation](../dependencies.md#repository-refresh-integration)
for the individual operations, pins and caches. Go is required for a full refresh; upstream version upgrades remain explicit.

Refresh workspaces and internal records live under `.cache/refresh/refresh-<epoch>/`.
That includes logs, timestamps, process journals, verification results, source snapshots and checksum inventories.
Fresh checkouts create these records on demand.

The terminal shows each operation's stdout and stderr as it runs, prefixed with its name, such as `[checks]` or `[performance]`.
The complete, unprefixed output is also saved in `logs/<operation>.log`. Repository scans forward chart diagnostics while keeping
their JSON results in separate files. CI uses the same live output without progress bars.

Final chart scan reports are published under `docs/reports/`; benchmark studies and plots live in top-level `studies/`.
Backend-dependent publications use `studies/cpu/<study>/` or `studies/gpu/<study>/`;
shared studies keep `studies/<study>/`. The [backend guide](backends.md) describes
the complete inventory, execution boundary and receipt checks. Select a backend
with `hypothesis-helm-refresh --execution-backend cpu-vector` or `gpu` after
installing the matching locked extra. The default is `reference`. Saved operations
retain the selected controls across recovery. GPU refresh requires a physical
CUDA or Metal device; publication rejects fallback or mixed-backend measurements.
Raw measurements, generated charts, logs, profiles and verification records stay inside the refresh workspace under `.cache/refresh/`.
Repository workers also use that workspace, under `repositories/`; they never write into the published report directory.
Reusable chart definitions remain in the benchmarking package's `assets/fixture/`.
Every fresh refresh runs Bitnami, then Prometheus, after the synthetic studies and diagrams finish.
Both scans use `--filter --disable-codes HH2006 --jobs 6 --chart-timeout 5m --max-examples 10 --seed 0 --no-cache --shard none`.
Charts run sequentially, with six path workers per chart; these scans own their scheduling independently of CI shard variables.
Successful report verification updates both Markdown/PDF reports and the root README's counts and links.
`HH2006` suppression hides opaque-object warnings while leaving their inputs testable and all other findings enabled.
Saved runs retain their recorded policy when resumed.
Each study validates its measurements and required plots before the next study starts. A final verification checks the
complete set before publication, so an invalid study cannot silently contribute to the published results.

## Recovering an interrupted refresh

Refresh keeps completed measurements in its workspace after a failure. Keep that directory, including its
`operations.json`, logs, frozen source and checksum records. To continue the latest attempt:

```sh
bash scripts/project-run.sh hypothesis-helm-refresh --resume --dry-run
bash scripts/project-run.sh hypothesis-helm-refresh --resume
```

You can also select a particular journal:

```sh
hypothesis-helm-refresh --resume .cache/refresh/refresh-<epoch>/operations.json --dry-run
hypothesis-helm-refresh --resume .cache/refresh/refresh-<epoch>/operations.json
```

Completed operations are preserved. Failed and unstarted operations run again in dependency order, under the refresh lock.
Each continuation writes a new `resumed-<timestamp>/operations.json` and logs. Bare `--resume` selects the latest continuation;
when supplying a path explicitly, use **that continuation's** journal on the next attempt.
Recovery verifies the frozen source hashes and resumes at a study boundary. An unfinished study or profiling
stage starts again with a fresh output directory. Its previous output is retained under the continuation's `prior-attempts/`;
completed studies retain their results and locations. Topology inventory rebuilding avoids duplicate chart jobs.
Fix the cause of the failure before resuming. Starting a fresh refresh still refuses an unfinished workspace.

If checks fail before initialization, resume uses the current checkout so your fixes take effect. Continuation journals live
under `logs/resumed-<timestamp>/` until initialization creates the measured source snapshot. Once initialization has started,
recovery requires that snapshot and verifies its hashes before continuing.

The refresh workspace owns all files needed for recovery, including repository scans under `repositories/`.
Published reports are replaceable outputs; keep the workspace if you want to resume or redraw a run.
During the repository cleanup, historical raw data was moved into `.cache/benchmarks/` and `.cache/repository-scans/`.
The local `.cache/publication-relocations.json` records its former and current locations. Historical recipes retain their
original paths; use the latest completed journal when inspecting those archived runs.

## Parallel refresh on GitHub Actions

The maintained benchmark executor is GitHub Actions. The former `terraform/`
worker fleet and `ansible/` executor are retired. Workflow checkouts and same-run
artifacts replace source snapshots copied over SSH; matrices replace VM replicas;
aggregation and publication jobs replace operator collection. This repository no
longer requires a GCP project, Terraform or Ansible to run benchmarks.

Historical configuration, ignored state and previously provisioned resources remain
under their original ownership. Retiring an older fleet requires its original state
and a separately reviewed teardown.


Open the [CI pipeline](https://github.com/astrivant/hypothesis-helm/actions/workflows/ci.yml), select **Run workflow**,
select `main`, enable **refresh**, and leave **pull-request** empty to commit verified publications back to `main`.
Configure the protected-branch [publication token](../development.md#github-ci) first. The run is rejected if the branch
changes during measurement. For a PR, select the open PR's head branch and enter its **pull-request** number instead.
The expandable [Benchmark / refresh / scan stage](../../.github/workflows/stage-measure.yml) contains the study matrices.
Test and Build run concurrently; once both pass, preparation rebuilds the pinned dependencies and generated
references once. Eight verification jobs restore that generated snapshot, run project checks and partition the Python
suite using `--suite-shard 1/8` through `8/8`. Each shard retains its JUnit report, including on failure.
The final preparation job waits for all eight, then snapshots the verified sources and publishes the shared study inputs.
GitHub runs studies using the same source snapshot and parameters. Error surface uses eight shards;
stress and structural sparsity each use six. Each sharded study has a separate aggregation job that verifies all shards
and generates its combined plots before publication. Structural sparsity keeps each case/repeat's strategy comparisons together.
The remaining studies each use one runner, with their matrix drawn from the Python study inventory.
That matrix has no `max-parallel` setting: GitHub schedules as many jobs as the account's capacity and runner availability permit.
See [GitHub's matrix concurrency documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idstrategymax-parallel).

Each study owns its output directory, status file and process journal. A failed study retains diagnostics without cancelling
other studies. The final job requires every study to succeed, verifies the merged measurements, and publishes pages and plots
under `studies/`, then commits final plots and summaries to the selected branch. The `refresh` option runs the studies; the separate Bitnami and Prometheus scan options admit new repository scans. Studies and the separate `refresh-resume-data` artifact
are retained for 30 days.
Select **benchmark-backend** in the manual workflow to run dependent studies with
`reference`, `cpu-vector` or `gpu`. GPU studies use the configured `HH_GPU_RUNNER`;
shared studies, merges and publication keep their CPU runners. Provision and authorize runner capacity before dispatch.
Native environments are cached separately by backend and install the matching
locked dependencies. Every shard and merge uses the same backend settings.
Individual measurements run serially, or with at most four local workers in the scaling study; each runner retains this local parallelism when the CI shard count increases. Preparation verification uses eight `ubuntu-latest` runners, with one pytest worker per
available CPU on each runner. Local preparation still runs the complete suite on one machine.
The quick Bitnami demo uses 20 standard `ubuntu-latest` CPU runners with the
reference backend; Prometheus remains on 80. Bitnami enables topology and seeded
random filtering at level 2, caps per-property examples at three, and does not
expand failed groups. Per-chart testing is capped at 45 seconds and each scan
shard has a 12-minute scan budget (dependency preparation is separate). The
inventory is the public upstream chart tree; reported checks are samples, not
exhaustive coverage. Unsupported dependencies and timed-out or untested cases
are not passes. No Kubernetes cluster or hosted GPU is needed for the demo.
Each runner owns a separate values partition; publication requires all shard receipts.
Each scan commits its Markdown, PDF, report figures and linked audit attachments under `docs/reports/bitnami/` or `docs/reports/prometheus/`
to the branch selected with `--ref`, even without `refresh=true`. Raw scan data remains in Actions artifacts.
Scans on the default branch require the same `BENCHMARK_PUBLISH_TOKEN` as refresh; this is checked before starting the scan.
Bitnami uses the latest upstream commit by default. Set the repository Actions variable `BITNAMI_REMOTE_REF` to pin a commit, branch or tag;
all shards use one resolved SHA, recorded in the reports and refreshed README case study. See [repeatable repository scans](../development.md#manual-repository-scans).
When combined with refresh, report publication waits for the refresh commit. Bitnami publishes before Prometheus when both are requested.
Publication uses ordinary fast-forward pushes and starts CI on the resulting report commit.
Standard Linux runners provide 4 CPUs and 16 GB RAM for public repositories, where their execution is free.
See [GitHub's standard runner specifications](https://docs.github.com/en/actions/reference/runners/github-hosted-runners#standard-github-hosted-runners-for-public-repositories).
With all shards active, Bitnami uses 80 vCPUs and Prometheus 320. Both scans together request 100 runners; GitHub's organization-wide concurrency limit
can queue some shards alongside other CI jobs. GitHub Team defaults to 60 simultaneous standard-runner jobs.
See [GitHub's concurrency limits](https://docs.github.com/en/actions/reference/limits#job-concurrency-limits-for-github-hosted-runners).
Helm downloads, Python environments and native-build caches distinguish x64 from ARM64.

After pushing the workflow changes, launch it with:

```sh
gh workflow run ci.yml --repo astrivant/hypothesis-helm --ref main \
    -f refresh=true -f benchmark-backend=reference
gh workflow run ci.yml --repo astrivant/hypothesis-helm \
    --ref revert-16-revert-15-feat/compiled-backends \
    -f refresh=true -f benchmark-backend=gpu -f pull-request=17
gh workflow run ci.yml --repo astrivant/hypothesis-helm --ref main -f bitnami-scan=true
gh workflow run ci.yml --repo astrivant/hypothesis-helm \
    --ref revert-16-revert-15-feat/compiled-backends -f bitnami-scan=true -f pull-request=17
```

Local `bash scripts/project-run.sh hypothesis-helm-refresh` still runs timing studies sequentially on one machine to avoid CPU contention affecting
measurements, followed by both repository scans. Its `--workers` option controls independent operations within that machine; the GitHub matrix supplies separate
machines for concurrent studies. Each GitHub study job has a six-hour execution limit.

The manual PR run is required before merge. Its status applies only to the measured commit and the graph-only commit it produces.
A later source commit requires another manual run. The workflow rejects changed PR heads or bases before pushing,
never force-pushes, and starts regular CI on its graph commit. See [the merge gate and repository settings](../development.md#github-ci).

Sensitivity measures 48 input changes and all 1,128 pairs on the shared benchmark chart, with 64 structural components and a nine-minute budget.
It retains the chart sources and mutation inputs, before publication and repository scans.
Publication updates `studies/sensitivity/`; raw sensitivity runs remain under `.cache/benchmarks/sensitivity/`.
The standalone `hypothesis-helm-benchmark sensitivity` command also updates that study automatically after a successful run.
Supplying `--output` keeps its results separate; refresh uses this option and publishes after verification.


## Verified generated-output publication

PR refreshes use the workflow's `GITHUB_TOKEN`. The packaged
`hypothesis-helm-benchmark-publish` command uploads changed Git blobs, checks the
reconstructed tree against the local generated draft, and asks the GitHub App to
create its own commit. It requires a valid provider signature result before a
forward-only branch update. Generated files retain their exact bytes and regular
file modes; concurrent branch advances require a fresh generated-only merge.

The workflow bot creates and signs commits for both destinations. The existing
default-branch `BENCHMARK_PUBLISH_TOKEN` supplies only the protected reference
update and its recovery read; its configured branch permissions remain in force.
Signature and API failures stop publication;
workflow artifacts preserve the completed measurements. A lost update acknowledgement
is reconciled through a read before another write can be considered. Human signing
keys remain outside the runner.

```sh
hypothesis-helm-benchmark-publish --help
```

The command writes its published object ID to stdout and INFO diagnostics to
stderr. `--debug` adds bounded operation diagnostics while keeping credentials,
file contents and API payloads out of logs. The integration uses the authenticated
GitHub CLI and the [Git Database API](https://docs.github.com/en/rest/git/commits#create-a-commit).


## Recovering completed GitHub measurements

A completed refresh can retain verified measurements and plots while its final publication fails.
Use publication recovery after fixing the publisher on the same branch. This operation reuses
`benchmark-refresh` and `refresh-resume-data` from the completed workflow run and preserves its
original measured source in `docs/benchmarking/benchmark-source.md`.

From an authenticated checkout, select the source branch, completed run and open PR explicitly:

```sh
gh workflow run ci.yml --repo astrivant/hypothesis-helm \
  --ref fix/pytest-9-security \
  -f publish-benchmark-run=47135386714 -f pull-request=19
```

Leave `refresh`, `bitnami-scan` and `prometheus-scan` disabled. The ordinary source checks run first.
The recovery stage then binds the completed run to the same repository and branch, verifies the
original commit is an ancestor, and restricts intervening edits to the publication repair, its tests,
the publisher adapter, this guide and root review assets. Changes to compiler or benchmark implementation, dependency locks or the original
measurement workflow require a fresh measurement run.

The pinned download action rejects archive digest mismatches. The recovery helper verifies frozen
implementation hashes and generated-output checksums before copying the publication files. Explicitly
superseded profiles are removed from that disposable checkout. The existing verified bot-commit and
branch-update guards publish the result, then dispatch ordinary validation on the generated commit.
A failed binding preserves the retained artifacts for diagnosis; use the run's existing retention window.


The measured publisher snapshot remains checked against its retained digest. The repaired current
publication adapter is tracked separately so publication repairs can reuse the completed scientific
run. Every other frozen package file must match the current checkout.

The publisher sends UTF-8 file contents in bounded tree batches and uses verified blob uploads for
binary or large entries. It verifies the final combined tree, parent and bot signature before advancing
the branch. Mutating calls are paced; rate-limit and transient data-object failures use bounded,
header-aware backoff. Diagnostics report the HTTP status, operation and failure category while
keeping tokens and response payloads out of logs. See GitHub's
[tree request contract](https://docs.github.com/en/rest/git/trees#create-a-tree) and
[API guidance](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api).
