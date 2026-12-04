# Phase resource rankings

<!-- toc:start -->
**Table of contents**

- [Coordinator processes](#coordinator-processes)
  - [Wall time](#wall-time)
  - [Process CPU time](#process-cpu-time)
  - [Reaped child CPU time](#reaped-child-cpu-time)
  - [Observed process RAM peak](#observed-process-ram-peak)
  - [CUDA stream elapsed time](#cuda-stream-elapsed-time)
  - [CUDA allocator peak](#cuda-allocator-peak)
  - [Storage bytes read (with reaped children)](#storage-bytes-read-with-reaped-children)
  - [Storage bytes dirtied (with reaped children)](#storage-bytes-dirtied-with-reaped-children)
- [Worker processes](#worker-processes)
  - [Wall time](#wall-time-1)
  - [Process CPU time](#process-cpu-time-1)
  - [Reaped child CPU time](#reaped-child-cpu-time-1)
  - [Observed process RAM peak](#observed-process-ram-peak-1)
  - [CUDA stream elapsed time](#cuda-stream-elapsed-time-1)
  - [CUDA allocator peak](#cuda-allocator-peak-1)
  - [Storage bytes read (with reaped children)](#storage-bytes-read-with-reaped-children-1)
  - [Storage bytes dirtied (with reaped children)](#storage-bytes-dirtied-with-reaped-children-1)
<!-- toc:end -->

Which execution phases consume the most of each resource?

Rankings are independent for each resource and process role. CPU is user plus system process CPU time; wall time includes waits.
Values include profiling overhead. Worker wall times can overlap and are summed process time, not pipeline duration.
Reaped child CPU and storage can overlap captured workers; do not add parent and worker counters across process roles.
RAM is sampled process RSS, not allocation growth or an exact peak. Aggregated RAM is the largest individual process observation, not concurrent tree RAM.
Storage counters are Linux procfs read_bytes/write_bytes, including waited-for children. Writes count dirtied bytes, not necessarily flushed bytes or disk footprint.
CUDA time measures synchronized current-stream event intervals, including possible idle gaps; it is not kernel-active time or SM utilization.
CUDA memory is PyTorch's allocated-memory high-water mark during isolated predicate evaluation, including retained buffers; driver and external allocations are excluded.
GPU setup peaks, Metal metrics, unprofiled subprocess RAM, unreaped child I/O, network bytes and disk footprint are unavailable.
Missing metrics remain unavailable. Partial captures are unranked; peaks have no additive percentage share. Zero means an observed zero.

## Coordinator processes

![Resource rankings](coordinator.png)

### Wall time

| Rank | Phase | Amount (s) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| 1 | Reporting | 24.7671 | 48.91% | 2/2 |
| 2 | YAML parsing and serialization | 11.3979 | 22.51% | 2/2 |
| 3 | Helm rendering | 5.45063 | 10.76% | 1/1 |
| 4 | Other and orchestration | 2.74632 | 5.42% | 2/2 |
| 5 | Candidate generation | 2.06666 | 4.08% | 2/2 |
| 6 | Schema validation | 1.99397 | 3.94% | 2/2 |
| 7 | Manifest validation | 1.57658 | 3.11% | 1/1 |
| 8 | Exact-equivalence analysis | 0.49323 | 0.97% | 1/1 |
| 9 | Topology filtering | 0.149281 | 0.29% | 1/1 |
| 10 | Backend preparation and IPC | 0.000304658 | 0.00% | 1/1 |

### Process CPU time

| Rank | Phase | Amount (CPU s) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| 1 | Reporting | 12.068 | 36.86% | 2/2 |
| 2 | YAML parsing and serialization | 11.4717 | 35.04% | 2/2 |
| 3 | Other and orchestration | 2.35319 | 7.19% | 2/2 |
| 4 | Candidate generation | 2.05925 | 6.29% | 2/2 |
| 5 | Schema validation | 1.96086 | 5.99% | 2/2 |
| 6 | Manifest validation | 1.58033 | 4.83% | 1/1 |
| 7 | Helm rendering | 0.601246 | 1.84% | 1/1 |
| 8 | Exact-equivalence analysis | 0.491122 | 1.50% | 1/1 |
| 9 | Topology filtering | 0.151877 | 0.46% | 1/1 |
| 10 | Backend preparation and IPC | 0.000331 | 0.00% | 1/1 |

### Reaped child CPU time

| Rank | Phase | Amount (CPU s) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| 1 | Other and orchestration | 22.7919 | 77.75% | 2/2 |
| 2 | Helm rendering | 6.52356 | 22.25% | 1/1 |
| 3 | Backend preparation and IPC | 0 | 0.00% | 1/1 |
| 4 | Candidate generation | 0 | 0.00% | 2/2 |
| 5 | Exact-equivalence analysis | 0 | 0.00% | 1/1 |
| 6 | Manifest validation | 0 | 0.00% | 1/1 |
| 7 | Reporting | 0 | 0.00% | 2/2 |
| 8 | Schema validation | 0 | 0.00% | 2/2 |
| 9 | Topology filtering | 0 | 0.00% | 1/1 |
| 10 | YAML parsing and serialization | 0 | 0.00% | 2/2 |

### Observed process RAM peak

| Rank | Phase | Amount (bytes) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| 1 | Other and orchestration | 1.77218e+08 | n/a | 2/2 |
| 2 | Reporting | 1.72691e+08 | n/a | 2/2 |
| 3 | Candidate generation | 1.44712e+08 | n/a | 2/2 |
| 4 | Helm rendering | 1.44712e+08 | n/a | 1/1 |
| 5 | Manifest validation | 1.44712e+08 | n/a | 1/1 |
| 6 | Schema validation | 1.44712e+08 | n/a | 2/2 |
| 7 | YAML parsing and serialization | 1.44712e+08 | n/a | 2/2 |
| 8 | Exact-equivalence analysis | 1.44703e+08 | n/a | 1/1 |
| 9 | Topology filtering | 1.44703e+08 | n/a | 1/1 |
| 10 | Backend preparation and IPC | 1.44695e+08 | n/a | 1/1 |

### CUDA stream elapsed time

| Rank | Phase | Amount (s) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| - | Backend preparation and IPC | Unavailable | n/a | 0/1 |
| - | Candidate generation | Unavailable | n/a | 0/2 |
| - | Exact-equivalence analysis | Unavailable | n/a | 0/1 |
| - | Helm rendering | Unavailable | n/a | 0/1 |
| - | Manifest validation | Unavailable | n/a | 0/1 |
| - | Other and orchestration | Unavailable | n/a | 0/2 |
| - | Reporting | Unavailable | n/a | 0/2 |
| - | Schema validation | Unavailable | n/a | 0/2 |
| - | Topology filtering | Unavailable | n/a | 0/1 |
| - | YAML parsing and serialization | Unavailable | n/a | 0/2 |

### CUDA allocator peak

| Rank | Phase | Amount (bytes) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| - | Backend preparation and IPC | Unavailable | n/a | 0/1 |
| - | Candidate generation | Unavailable | n/a | 0/2 |
| - | Exact-equivalence analysis | Unavailable | n/a | 0/1 |
| - | Helm rendering | Unavailable | n/a | 0/1 |
| - | Manifest validation | Unavailable | n/a | 0/1 |
| - | Other and orchestration | Unavailable | n/a | 0/2 |
| - | Reporting | Unavailable | n/a | 0/2 |
| - | Schema validation | Unavailable | n/a | 0/2 |
| - | Topology filtering | Unavailable | n/a | 0/1 |
| - | YAML parsing and serialization | Unavailable | n/a | 0/2 |

### Storage bytes read (with reaped children)

| Rank | Phase | Amount (bytes) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| 1 | Other and orchestration | 389120 | 100.00% | 2/2 |
| 2 | Backend preparation and IPC | 0 | 0.00% | 1/1 |
| 3 | Candidate generation | 0 | 0.00% | 2/2 |
| 4 | Exact-equivalence analysis | 0 | 0.00% | 1/1 |
| 5 | Helm rendering | 0 | 0.00% | 1/1 |
| 6 | Manifest validation | 0 | 0.00% | 1/1 |
| 7 | Reporting | 0 | 0.00% | 2/2 |
| 8 | Schema validation | 0 | 0.00% | 2/2 |
| 9 | Topology filtering | 0 | 0.00% | 1/1 |
| 10 | YAML parsing and serialization | 0 | 0.00% | 2/2 |

### Storage bytes dirtied (with reaped children)

| Rank | Phase | Amount (bytes) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| 1 | Other and orchestration | 2.45064e+07 | 91.09% | 2/2 |
| 2 | Reporting | 1.56877e+06 | 5.83% | 2/2 |
| 3 | Helm rendering | 565248 | 2.10% | 1/1 |
| 4 | Candidate generation | 262144 | 0.97% | 2/2 |
| 5 | Backend preparation and IPC | 0 | 0.00% | 1/1 |
| 6 | Exact-equivalence analysis | 0 | 0.00% | 1/1 |
| 7 | Manifest validation | 0 | 0.00% | 1/1 |
| 8 | Schema validation | 0 | 0.00% | 2/2 |
| 9 | Topology filtering | 0 | 0.00% | 1/1 |
| 10 | YAML parsing and serialization | 0 | 0.00% | 2/2 |

## Worker processes

![Resource rankings](worker.png)

### Wall time

| Rank | Phase | Amount (s) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| 1 | YAML parsing and serialization | 8.51043 | 44.43% | 5/5 |
| 2 | Exact-equivalence analysis | 6.5587 | 34.24% | 5/5 |
| 3 | Schema validation | 2.4316 | 12.70% | 5/5 |
| 4 | Other and orchestration | 0.582383 | 3.04% | 5/5 |
| 5 | Helm rendering | 0.57803 | 3.02% | 5/5 |
| 6 | Manifest validation | 0.482754 | 2.52% | 5/5 |
| 7 | Reporting | 0.00900999 | 0.05% | 5/5 |

### Process CPU time

| Rank | Phase | Amount (CPU s) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| 1 | YAML parsing and serialization | 8.55019 | 44.99% | 5/5 |
| 2 | Exact-equivalence analysis | 6.58109 | 34.63% | 5/5 |
| 3 | Schema validation | 2.41899 | 12.73% | 5/5 |
| 4 | Other and orchestration | 0.572508 | 3.01% | 5/5 |
| 5 | Manifest validation | 0.488219 | 2.57% | 5/5 |
| 6 | Helm rendering | 0.384319 | 2.02% | 5/5 |
| 7 | Reporting | 0.008815 | 0.05% | 5/5 |

### Reaped child CPU time

| Rank | Phase | Amount (CPU s) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| 1 | Helm rendering | 0.253359 | 100.00% | 5/5 |
| 2 | Exact-equivalence analysis | 0 | 0.00% | 5/5 |
| 3 | Manifest validation | 0 | 0.00% | 5/5 |
| 4 | Other and orchestration | 0 | 0.00% | 5/5 |
| 5 | Reporting | 0 | 0.00% | 5/5 |
| 6 | Schema validation | 0 | 0.00% | 5/5 |
| 7 | YAML parsing and serialization | 0 | 0.00% | 5/5 |

### Observed process RAM peak

| Rank | Phase | Amount (bytes) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| 1 | Other and orchestration | 1.12837e+08 | n/a | 5/5 |
| 2 | Exact-equivalence analysis | 1.0922e+08 | n/a | 5/5 |
| 3 | Reporting | 1.0922e+08 | n/a | 5/5 |
| 4 | YAML parsing and serialization | 1.0922e+08 | n/a | 5/5 |
| 5 | Schema validation | 1.09179e+08 | n/a | 5/5 |
| 6 | Manifest validation | 1.08659e+08 | n/a | 5/5 |
| 7 | Helm rendering | 9.5404e+07 | n/a | 5/5 |

### CUDA stream elapsed time

| Rank | Phase | Amount (s) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| - | Exact-equivalence analysis | Unavailable | n/a | 0/5 |
| - | Helm rendering | Unavailable | n/a | 0/5 |
| - | Manifest validation | Unavailable | n/a | 0/5 |
| - | Other and orchestration | Unavailable | n/a | 0/5 |
| - | Reporting | Unavailable | n/a | 0/5 |
| - | Schema validation | Unavailable | n/a | 0/5 |
| - | YAML parsing and serialization | Unavailable | n/a | 0/5 |

### CUDA allocator peak

| Rank | Phase | Amount (bytes) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| - | Exact-equivalence analysis | Unavailable | n/a | 0/5 |
| - | Helm rendering | Unavailable | n/a | 0/5 |
| - | Manifest validation | Unavailable | n/a | 0/5 |
| - | Other and orchestration | Unavailable | n/a | 0/5 |
| - | Reporting | Unavailable | n/a | 0/5 |
| - | Schema validation | Unavailable | n/a | 0/5 |
| - | YAML parsing and serialization | Unavailable | n/a | 0/5 |

### Storage bytes read (with reaped children)

| Rank | Phase | Amount (bytes) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| 1 | Other and orchestration | 262144 | 100.00% | 5/5 |
| 2 | Exact-equivalence analysis | 0 | 0.00% | 5/5 |
| 3 | Helm rendering | 0 | 0.00% | 5/5 |
| 4 | Manifest validation | 0 | 0.00% | 5/5 |
| 5 | Reporting | 0 | 0.00% | 5/5 |
| 6 | Schema validation | 0 | 0.00% | 5/5 |
| 7 | YAML parsing and serialization | 0 | 0.00% | 5/5 |

### Storage bytes dirtied (with reaped children)

| Rank | Phase | Amount (bytes) | Share | Captures |
| ---: | --- | ---: | ---: | ---: |
| 1 | Helm rendering | 20480 | 50.00% | 5/5 |
| 2 | Manifest validation | 20480 | 50.00% | 5/5 |
| 3 | Exact-equivalence analysis | 0 | 0.00% | 5/5 |
| 4 | Other and orchestration | 0 | 0.00% | 5/5 |
| 5 | Reporting | 0 | 0.00% | 5/5 |
| 6 | Schema validation | 0 | 0.00% | 5/5 |
| 7 | YAML parsing and serialization | 0 | 0.00% | 5/5 |
