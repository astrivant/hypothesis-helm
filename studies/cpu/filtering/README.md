# Filtering load test

<!-- toc:start -->
**Table of contents**

- [Filtering load test](#filtering-load-test)
<!-- toc:end -->

[Theory and conditions](<../../../docs/adaptive-filtering/README.md#computational-cost>)

A gate is a template `if` condition. Depth counts nested conditions required to reach the innermost branch.

![Total runtime](filtering-runtime.png)

![Planning runtime](filtering-planning.png)

![Completed work](filtering-completed.png)

![Phase costs](filtering-phases.png)

2 paired repeats per chart and method; execution ceiling 540.0 seconds per run.
Dark bands show mean ±1 sample SD; light bands show ±2 SD, describing variation across paired repeats. Method order is seeded and shuffled for each repeat.
Input count is the full Boolean domain (2^fields); interaction strength stays at two.
The small finite domains are fully enumerated before filtering.
Gate depth changes branch rarity, fan-in and equivalent-output regions.

The engine runs real Helm checks with no shared outcome cache. Each invocation creates its own render-hash cache.
OS and Helm executable caches can remain warm. Chart generation, CLI startup and dependency preparation are excluded.
Planning and analysis are included in total engine time. The execution ceiling does not cap planning.

`sample-random` retains 70% subject to its normal 128-case floor. `filter` uses topology depth two and failure expansion.
`filter-adaptive` adds its measured floors; unmatched charts keep ordinary filtering. All methods use the same traversal seed.
The chart's injected markers change topology but are not asserted as lint failures in this successful-render load test.
Failure expansion is enabled for both filter presets; workloads with actual failing properties may expand toward the full plan.

| Fields | Depth | Repeat | Method | Selected | Completed | Total s | Planning s | Complexity s | Execution s | Status |
| ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 6 | 1 | 0 | baseline | 64 | 64 | 3.073 | 0.051 | 0.000 | 2.932 | passed |
| 6 | 1 | 0 | sample-random | 64 | 64 | 3.009 | 0.051 | 0.000 | 2.949 | passed |
| 6 | 1 | 0 | filter-adaptive | 5 | 5 | 0.392 | 0.151 | 0.041 | 0.232 | passed |
| 6 | 1 | 0 | filter | 5 | 5 | 0.340 | 0.104 | 0.000 | 0.227 | passed |
| 6 | 1 | 1 | baseline | 64 | 64 | 3.022 | 0.049 | 0.000 | 2.963 | passed |
| 6 | 1 | 1 | sample-random | 64 | 64 | 3.071 | 0.089 | 0.000 | 2.973 | passed |
| 6 | 1 | 1 | filter | 5 | 5 | 0.359 | 0.114 | 0.000 | 0.232 | passed |
| 6 | 1 | 1 | filter-adaptive | 5 | 5 | 0.398 | 0.156 | 0.039 | 0.231 | passed |
| 6 | 3 | 0 | baseline | 64 | 64 | 3.027 | 0.050 | 0.000 | 2.953 | passed |
| 6 | 3 | 0 | filter | 17 | 17 | 0.913 | 0.112 | 0.000 | 0.790 | passed |
| 6 | 3 | 0 | filter-adaptive | 17 | 17 | 0.988 | 0.198 | 0.081 | 0.780 | passed |
| 6 | 3 | 0 | sample-random | 64 | 64 | 3.013 | 0.052 | 0.000 | 2.952 | passed |
| 6 | 3 | 1 | filter-adaptive | 17 | 17 | 0.992 | 0.199 | 0.081 | 0.783 | passed |
| 6 | 3 | 1 | baseline | 64 | 64 | 3.024 | 0.050 | 0.000 | 2.964 | passed |
| 6 | 3 | 1 | sample-random | 64 | 64 | 2.994 | 0.051 | 0.000 | 2.934 | passed |
| 6 | 3 | 1 | filter | 17 | 17 | 0.900 | 0.110 | 0.000 | 0.779 | passed |
| 6 | 5 | 0 | filter | 29 | 29 | 1.473 | 0.116 | 0.000 | 1.327 | passed |
| 6 | 5 | 0 | sample-random | 64 | 64 | 3.003 | 0.051 | 0.000 | 2.942 | passed |
| 6 | 5 | 0 | filter-adaptive | 29 | 29 | 1.612 | 0.261 | 0.134 | 1.340 | passed |
| 6 | 5 | 0 | baseline | 64 | 64 | 3.013 | 0.052 | 0.000 | 2.952 | passed |
| 6 | 5 | 1 | filter | 29 | 29 | 1.459 | 0.118 | 0.000 | 1.331 | passed |
| 6 | 5 | 1 | filter-adaptive | 29 | 29 | 1.619 | 0.259 | 0.135 | 1.349 | passed |
| 6 | 5 | 1 | sample-random | 64 | 64 | 3.023 | 0.052 | 0.000 | 2.961 | passed |
| 6 | 5 | 1 | baseline | 64 | 64 | 3.005 | 0.053 | 0.000 | 2.942 | passed |
| 7 | 1 | 0 | filter | 9 | 9 | 0.639 | 0.195 | 0.000 | 0.421 | passed |
| 7 | 1 | 0 | filter-adaptive | 7 | 7 | 0.568 | 0.235 | 0.037 | 0.322 | passed |
| 7 | 1 | 0 | sample-random | 128 | 128 | 5.966 | 0.096 | 0.000 | 5.860 | passed |
| 7 | 1 | 0 | baseline | 128 | 128 | 5.993 | 0.096 | 0.000 | 5.886 | passed |
| 7 | 1 | 1 | filter-adaptive | 7 | 7 | 0.568 | 0.234 | 0.037 | 0.324 | passed |
| 7 | 1 | 1 | sample-random | 128 | 128 | 5.979 | 0.098 | 0.000 | 5.872 | passed |
| 7 | 1 | 1 | filter | 9 | 9 | 0.615 | 0.191 | 0.000 | 0.413 | passed |
| 7 | 1 | 1 | baseline | 128 | 128 | 6.005 | 0.097 | 0.000 | 5.899 | passed |
| 7 | 3 | 0 | filter-adaptive | 20 | 20 | 1.306 | 0.345 | 0.133 | 0.934 | passed |
| 7 | 3 | 0 | filter | 21 | 21 | 1.186 | 0.203 | 0.000 | 0.972 | passed |
| 7 | 3 | 0 | baseline | 128 | 128 | 6.004 | 0.097 | 0.000 | 5.897 | passed |
| 7 | 3 | 0 | sample-random | 128 | 128 | 6.065 | 0.099 | 0.000 | 5.956 | passed |
| 7 | 3 | 1 | baseline | 128 | 128 | 5.991 | 0.100 | 0.000 | 5.882 | passed |
| 7 | 3 | 1 | filter | 21 | 21 | 1.193 | 0.203 | 0.000 | 0.980 | passed |
| 7 | 3 | 1 | filter-adaptive | 20 | 20 | 1.272 | 0.348 | 0.136 | 0.914 | passed |
| 7 | 3 | 1 | sample-random | 128 | 128 | 6.011 | 0.099 | 0.000 | 5.902 | passed |
| 7 | 5 | 0 | filter-adaptive | 36 | 36 | 2.172 | 0.460 | 0.236 | 1.681 | passed |
| 7 | 5 | 0 | baseline | 128 | 128 | 6.022 | 0.101 | 0.000 | 5.912 | passed |
| 7 | 5 | 0 | filter | 37 | 37 | 1.938 | 0.210 | 0.000 | 1.717 | passed |
| 7 | 5 | 0 | sample-random | 128 | 128 | 5.996 | 0.100 | 0.000 | 5.886 | passed |
| 7 | 5 | 1 | sample-random | 128 | 128 | 5.969 | 0.100 | 0.000 | 5.859 | passed |
| 7 | 5 | 1 | filter | 37 | 37 | 1.937 | 0.209 | 0.000 | 1.717 | passed |
| 7 | 5 | 1 | filter-adaptive | 36 | 36 | 2.135 | 0.461 | 0.235 | 1.663 | passed |
| 7 | 5 | 1 | baseline | 128 | 128 | 6.007 | 0.099 | 0.000 | 5.898 | passed |
| 8 | 1 | 0 | sample-random | 180 | 180 | 8.494 | 0.193 | 0.000 | 8.277 | passed |
| 8 | 1 | 0 | filter-adaptive | 13 | 13 | 1.100 | 0.487 | 0.046 | 0.602 | passed |
| 8 | 1 | 0 | filter | 17 | 17 | 1.181 | 0.384 | 0.000 | 0.786 | passed |
| 8 | 1 | 0 | baseline | 256 | 256 | 12.030 | 0.200 | 0.000 | 11.820 | passed |
| 8 | 1 | 1 | sample-random | 180 | 180 | 8.495 | 0.193 | 0.000 | 8.292 | passed |
| 8 | 1 | 1 | filter | 17 | 17 | 1.184 | 0.385 | 0.000 | 0.789 | passed |
| 8 | 1 | 1 | baseline | 256 | 256 | 11.991 | 0.199 | 0.000 | 11.782 | passed |
| 8 | 1 | 1 | filter-adaptive | 13 | 13 | 1.053 | 0.437 | 0.046 | 0.606 | passed |
| 8 | 3 | 0 | baseline | 256 | 256 | 12.035 | 0.200 | 0.000 | 11.808 | passed |
| 8 | 3 | 0 | filter-adaptive | 34 | 34 | 2.170 | 0.566 | 0.144 | 1.593 | passed |
| 8 | 3 | 0 | sample-random | 180 | 180 | 8.513 | 0.195 | 0.000 | 8.308 | passed |
| 8 | 3 | 0 | filter | 35 | 35 | 2.050 | 0.409 | 0.000 | 1.630 | passed |
| 8 | 3 | 1 | filter | 35 | 35 | 2.044 | 0.403 | 0.000 | 1.629 | passed |
| 8 | 3 | 1 | filter-adaptive | 34 | 34 | 2.149 | 0.561 | 0.145 | 1.577 | passed |
| 8 | 3 | 1 | sample-random | 180 | 180 | 8.542 | 0.195 | 0.000 | 8.337 | passed |
| 8 | 3 | 1 | baseline | 256 | 256 | 12.013 | 0.202 | 0.000 | 11.801 | passed |
| 8 | 5 | 0 | sample-random | 180 | 180 | 8.540 | 0.197 | 0.000 | 8.311 | passed |
| 8 | 5 | 0 | filter | 58 | 58 | 3.141 | 0.459 | 0.000 | 2.670 | passed |
| 8 | 5 | 0 | baseline | 256 | 256 | 12.037 | 0.201 | 0.000 | 11.826 | passed |
| 8 | 5 | 0 | filter-adaptive | 58 | 58 | 3.598 | 0.914 | 0.486 | 2.672 | passed |
| 8 | 5 | 1 | filter-adaptive | 58 | 58 | 3.599 | 0.909 | 0.479 | 2.677 | passed |
| 8 | 5 | 1 | sample-random | 180 | 180 | 8.549 | 0.199 | 0.000 | 8.340 | passed |
| 8 | 5 | 1 | filter | 58 | 58 | 3.114 | 0.414 | 0.000 | 2.689 | passed |
| 8 | 5 | 1 | baseline | 256 | 256 | 12.044 | 0.202 | 0.000 | 11.831 | passed |
| 9 | 1 | 0 | baseline | 512 | 512 | 24.002 | 0.413 | 0.000 | 23.563 | passed |
| 9 | 1 | 0 | filter | 33 | 33 | 2.314 | 0.782 | 0.000 | 1.521 | passed |
| 9 | 1 | 0 | sample-random | 359 | 359 | 16.964 | 0.402 | 0.000 | 16.552 | passed |
| 9 | 1 | 0 | filter-adaptive | 33 | 33 | 2.401 | 0.870 | 0.048 | 1.521 | passed |
| 9 | 1 | 1 | baseline | 512 | 512 | 24.030 | 0.413 | 0.000 | 23.607 | passed |
| 9 | 1 | 1 | sample-random | 359 | 359 | 16.945 | 0.398 | 0.000 | 16.536 | passed |
| 9 | 1 | 1 | filter | 33 | 33 | 2.326 | 0.774 | 0.000 | 1.541 | passed |
| 9 | 1 | 1 | filter-adaptive | 33 | 33 | 2.389 | 0.848 | 0.048 | 1.530 | passed |
| 9 | 3 | 0 | sample-random | 359 | 359 | 17.046 | 0.407 | 0.000 | 16.610 | passed |
| 9 | 3 | 0 | filter | 75 | 75 | 4.333 | 0.832 | 0.000 | 3.490 | passed |
| 9 | 3 | 0 | baseline | 512 | 512 | 24.147 | 0.415 | 0.000 | 23.721 | passed |
| 9 | 3 | 0 | filter-adaptive | 75 | 75 | 4.790 | 1.312 | 0.482 | 3.466 | passed |
| 9 | 3 | 1 | baseline | 512 | 512 | 24.138 | 0.416 | 0.000 | 23.712 | passed |
| 9 | 3 | 1 | filter | 75 | 75 | 4.295 | 0.817 | 0.000 | 3.466 | passed |
| 9 | 3 | 1 | filter-adaptive | 75 | 75 | 4.802 | 1.319 | 0.481 | 3.472 | passed |
| 9 | 3 | 1 | sample-random | 359 | 359 | 17.000 | 0.407 | 0.000 | 16.582 | passed |
| 9 | 5 | 0 | filter | 127 | 127 | 6.752 | 0.838 | 0.000 | 5.879 | passed |
| 9 | 5 | 0 | sample-random | 359 | 359 | 17.092 | 0.437 | 0.000 | 16.644 | passed |
| 9 | 5 | 0 | baseline | 512 | 512 | 24.162 | 0.418 | 0.000 | 23.734 | passed |
| 9 | 5 | 0 | filter-adaptive | 127 | 127 | 7.690 | 1.798 | 0.927 | 5.880 | passed |
| 9 | 5 | 1 | filter-adaptive | 127 | 127 | 7.734 | 1.850 | 0.978 | 5.872 | passed |
| 9 | 5 | 1 | baseline | 512 | 512 | 24.109 | 0.416 | 0.000 | 23.683 | passed |
| 9 | 5 | 1 | sample-random | 359 | 359 | 17.058 | 0.406 | 0.000 | 16.640 | passed |
| 9 | 5 | 1 | filter | 127 | 127 | 6.750 | 0.835 | 0.000 | 5.903 | passed |

Raw timings and fallback decisions (local run data) · Full measurements (local run data) · Chart recipes (local run data)
