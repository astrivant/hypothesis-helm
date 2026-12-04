# Flame graphs

<!-- toc:start -->
**Table of contents**

- [coordinator-2800-7068d7846b2a0d834147dfc135353c84](#coordinator-2800-7068d7846b2a0d834147dfc135353c84)
- [coordinator-2896-2726efb05757d1a9376074e17267b1a3](#coordinator-2896-2726efb05757d1a9376074e17267b1a3)
- [worker-2817-c943b261ee78ce08099ae973848b2408](#worker-2817-c943b261ee78ce08099ae973848b2408)
- [worker-2832-a747be92da6f56bf13c9d6adbcabce73](#worker-2832-a747be92da6f56bf13c9d6adbcabce73)
- [worker-2835-fbdb6edd04296b84ef487cefea4b6d6c](#worker-2835-fbdb6edd04296b84ef487cefea4b6d6c)
- [worker-2861-2ede26c74df8763292dfe268b92ff928](#worker-2861-2ede26c74df8763292dfe268b92ff928)
- [worker-2864-a61f98ca226a63b8ce860932725f6709](#worker-2864-a61f98ca226a63b8ce860932725f6709)
- [workers-combined](#workers-combined)
<!-- toc:end -->

[Benchmarking](../../docs/benchmarking/README.md#flame-graphs-across-worker-cores)

Fresh captures from separate scaling and six-field finite-planning runs, including the selected backend.
[Phase resource rankings](resources/README.md) show CPU, RAM, device and storage costs separately.
Profiling adds overhead, so these captures do not contribute to the uninstrumented timing studies.

Wider boxes mean more time in a function and its children; stacked boxes show who called whom.
Combined workers sum overlapping process time. Helm waits appear under Python callers; Helm internals are not profiled.

Captured 7 profiles across 5 worker processes.
Recording limits and incomplete captures are reported in the capture index (local run data).
Raw captures (local run data) retain the measured stacks for redrawing.

## coordinator-2800-7068d7846b2a0d834147dfc135353c84

![coordinator-2800-7068d7846b2a0d834147dfc135353c84](coordinator-2800-7068d7846b2a0d834147dfc135353c84.png)

[Open zoomable SVG](coordinator-2800-7068d7846b2a0d834147dfc135353c84.svg)

## coordinator-2896-2726efb05757d1a9376074e17267b1a3

![coordinator-2896-2726efb05757d1a9376074e17267b1a3](coordinator-2896-2726efb05757d1a9376074e17267b1a3.png)

[Open zoomable SVG](coordinator-2896-2726efb05757d1a9376074e17267b1a3.svg)

## worker-2817-c943b261ee78ce08099ae973848b2408

![worker-2817-c943b261ee78ce08099ae973848b2408](worker-2817-c943b261ee78ce08099ae973848b2408.png)

[Open zoomable SVG](worker-2817-c943b261ee78ce08099ae973848b2408.svg)

## worker-2832-a747be92da6f56bf13c9d6adbcabce73

![worker-2832-a747be92da6f56bf13c9d6adbcabce73](worker-2832-a747be92da6f56bf13c9d6adbcabce73.png)

[Open zoomable SVG](worker-2832-a747be92da6f56bf13c9d6adbcabce73.svg)

## worker-2835-fbdb6edd04296b84ef487cefea4b6d6c

![worker-2835-fbdb6edd04296b84ef487cefea4b6d6c](worker-2835-fbdb6edd04296b84ef487cefea4b6d6c.png)

[Open zoomable SVG](worker-2835-fbdb6edd04296b84ef487cefea4b6d6c.svg)

## worker-2861-2ede26c74df8763292dfe268b92ff928

![worker-2861-2ede26c74df8763292dfe268b92ff928](worker-2861-2ede26c74df8763292dfe268b92ff928.png)

[Open zoomable SVG](worker-2861-2ede26c74df8763292dfe268b92ff928.svg)

## worker-2864-a61f98ca226a63b8ce860932725f6709

![worker-2864-a61f98ca226a63b8ce860932725f6709](worker-2864-a61f98ca226a63b8ce860932725f6709.png)

[Open zoomable SVG](worker-2864-a61f98ca226a63b8ce860932725f6709.svg)

## workers-combined

![workers-combined](workers-combined.png)

[Open zoomable SVG](workers-combined.svg)
