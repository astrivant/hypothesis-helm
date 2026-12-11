---
name: hypothesis-helm
description: Guide for maintaining Hypothesis Helm's compiler, test generation, chart scanning, reports, and CI.
---

# Hypothesis Helm

<!-- toc:start -->
**Table of contents**

- [Find the right guide](#find-the-right-guide)
- [Work and verify](#work-and-verify)
<!-- toc:end -->

Hypothesis Helm property-tests Helm charts with generated values and produces
reproducible failures. Start with the [README](README.md) and
[documentation index](docs/README.md); use the relevant guide rather than
reconstructing behavior from examples or old reports.

## Find the right guide

| Work | Start here |
| --- | --- |
| Local chart audit, generated tests, or replay | [Getting started](docs/getting-started/README.md), [testing behavior](docs/usage.md), [CLI reference](docs/cli/README.md) |
| Value schemas, compiler, and coverage | [Input domains](docs/input-domains/README.md), [compiler](docs/compiler/README.md), [exact-equivalence pruning](docs/safe-pruning.md), [coverage](docs/coverage.md) |
| Repository scans, sharding, and reports | [Scanning](docs/scanning/README.md), [execution](docs/execution/README.md), [benchmarking](docs/benchmarking/README.md) |
| Contributor setup, CI, dependencies, and releases | [Development](docs/development.md), [dependency maintenance](docs/dependencies.md), [CI integration](docs/ci.md), [verified releases](docs/releases.md) |

## Work and verify

- Use the project's locked Python/Poetry environment and documented Helm version.
  Run installed commands through `bash scripts/project-run.sh COMMAND`. Keep
  implementation under `pkg/`, with tests in the matching domain; follow
  [the contributor checks](docs/development.md#checks), including
  `bash scripts/check.sh`. Regenerate the CLI reference when arguments change.
- Keep exact-equivalence pruning distinct from sampling. If equivalence is
  unproven, render. Report skipped, blocked, or incomplete cases separately;
  do not turn missing evidence into a passing result.
- **If scan sharding changes, update the workflow, aggregation/publication
  fixtures, and documentation together.** Run the publication contract
  checks with local synthetic fixtures; report publication requires receipts
  from every expected shard. A green unit test alone does not establish that
  a hosted scan ran or its PDFs were updated.
- Preserve committed raw evidence and the report's source revision. Use bounded
  local fixtures by default; hosted scans, benchmark refreshes, and release
  publication are separate operations, not part of routine validation.
