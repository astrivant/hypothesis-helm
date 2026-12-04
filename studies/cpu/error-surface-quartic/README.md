# Quadratic versus quartic

<!-- toc:start -->
**Table of contents**

- [Comparisons](#comparisons)
<!-- toc:end -->

Both models train on the same cells, excluding 25% of settings and the last repeat. Corners remain in training.
Outlined cells are held out in both setting and repeat. All observed panels show the reserved repeat.
Scores compare unmodified predictions: lower RMSE is better. A quartic is not assumed to improve prediction.
Timing reflects the host's load during collection; this small comparison does not establish a general model ranking.
A full quartic needs 15 identifiable coefficients and more than 15 training cells, including at least five settings per axis.
Unavailable fits remain blank. No extra measurements are inferred, and existing quadratic and symbolic results are unchanged.

Splits, coefficients and scores (local run data)

| Surface / method / response | Model | Held-out cells RMSE | Held-out repeat RMSE | Both held out RMSE |
| --- | --- | ---: | ---: | ---: |
| clustering / combined / total_seconds | quadratic | 0.01907 | 0.02727 | 0.03184 |
| clustering / combined / total_seconds | quartic | 0.02129 | 0.0278 | 0.03266 |
| clustering / combined / errors_missed | quadratic | 0.4792 | 1.034 | 0.907 |
| clustering / combined / errors_missed | quartic | 0.4493 | 0.9882 | 0.8811 |
| clustering / default / total_seconds | quadratic | 0.5702 | 0.793 | 1.009 |
| clustering / default / total_seconds | quartic | 0.6294 | 0.8069 | 1.043 |
| clustering / default / errors_missed | quadratic | 0 | 0 | 0 |
| clustering / default / errors_missed | quartic | 0 | 0 | 0 |
| clustering / exact-equivalence / total_seconds | quadratic | 0.08968 | 0.1305 | 0.1639 |
| clustering / exact-equivalence / total_seconds | quartic | 0.09975 | 0.1341 | 0.1685 |
| clustering / exact-equivalence / errors_missed | quadratic | 0 | 0 | 0 |
| clustering / exact-equivalence / errors_missed | quartic | 0 | 0 | 0 |
| clustering / filter / total_seconds | quadratic | 0.7914 | 1.668 | 1.515 |
| clustering / filter / total_seconds | quartic | 0.7662 | 1.712 | 1.639 |
| clustering / filter / errors_missed | quadratic | 6.111 | 9.39 | 8.98 |
| clustering / filter / errors_missed | quartic | 4.286 | 8.581 | 7.502 |
| clustering / filter-adaptive / total_seconds | quadratic | 0.8009 | 1.654 | 1.522 |
| clustering / filter-adaptive / total_seconds | quartic | 0.7735 | 1.7 | 1.63 |
| clustering / filter-adaptive / errors_missed | quadratic | 6.111 | 9.39 | 8.98 |
| clustering / filter-adaptive / errors_missed | quartic | 4.286 | 8.581 | 7.502 |
| clustering / random / total_seconds | quadratic | 0.04101 | 0.06205 | 0.0803 |
| clustering / random / total_seconds | quartic | 0.04788 | 0.06468 | 0.08357 |
| clustering / random / errors_missed | quadratic | 0.6055 | 1.685 | 1.679 |
| clustering / random / errors_missed | quartic | 0.563 | 1.718 | 1.759 |
| clustering / sample-random / total_seconds | quadratic | 0.4038 | 0.5591 | 0.7228 |
| clustering / sample-random / total_seconds | quartic | 0.4519 | 0.5665 | 0.7521 |
| clustering / sample-random / errors_missed | quadratic | 1.253 | 3.12 | 2.781 |
| clustering / sample-random / errors_missed | quartic | 1.039 | 3.29 | 3.129 |
| clustering / topology / total_seconds | quadratic | 0.04595 | 0.06397 | 0.0813 |
| clustering / topology / total_seconds | quartic | 0.05053 | 0.06485 | 0.08406 |
| clustering / topology / errors_missed | quadratic | 0.7333 | 1.439 | 1.278 |
| clustering / topology / errors_missed | quartic | 0.6799 | 1.38 | 1.224 |
| depth / combined / total_seconds | quadratic | 0.05977 | 0.06396 | 0.0728 |
| depth / combined / total_seconds | quartic | 0.06132 | 0.07005 | 0.06982 |
| depth / combined / errors_missed | quadratic | 1.075 | 1.341 | 1.73 |
| depth / combined / errors_missed | quartic | 0.9815 | 1.514 | 1.792 |
| depth / default / total_seconds | quadratic | 0.7111 | 0.8597 | 0.7848 |
| depth / default / total_seconds | quartic | 0.7235 | 0.9305 | 0.7638 |
| depth / default / errors_missed | quadratic | 0 | 0 | 0 |
| depth / default / errors_missed | quartic | 0 | 0 | 0 |
| depth / exact-equivalence / total_seconds | quadratic | 0.1454 | 0.1834 | 0.1761 |
| depth / exact-equivalence / total_seconds | quartic | 0.1535 | 0.1986 | 0.1732 |
| depth / exact-equivalence / errors_missed | quadratic | 0 | 0 | 0 |
| depth / exact-equivalence / errors_missed | quartic | 0 | 0 | 0 |
| depth / filter / total_seconds | quadratic | 0.8636 | 1.352 | 0.787 |
| depth / filter / total_seconds | quartic | 0.7321 | 1.332 | 0.7443 |
| depth / filter / errors_missed | quadratic | 7.455 | 15.71 | 12.2 |
| depth / filter / errors_missed | quartic | 4.148 | 14.46 | 12.61 |
| depth / filter-adaptive / total_seconds | quadratic | 0.8873 | 1.364 | 0.7909 |
| depth / filter-adaptive / total_seconds | quartic | 0.7526 | 1.343 | 0.7589 |
| depth / filter-adaptive / errors_missed | quadratic | 7.455 | 15.71 | 12.2 |
| depth / filter-adaptive / errors_missed | quartic | 4.148 | 14.46 | 12.61 |
| depth / random / total_seconds | quadratic | 0.05411 | 0.06536 | 0.06631 |
| depth / random / total_seconds | quartic | 0.05824 | 0.06853 | 0.06377 |
| depth / random / errors_missed | quadratic | 0.8064 | 1.332 | 1.551 |
| depth / random / errors_missed | quartic | 0.7278 | 1.542 | 1.893 |
| depth / sample-random / total_seconds | quadratic | 0.5072 | 0.6222 | 0.5885 |
| depth / sample-random / total_seconds | quartic | 0.514 | 0.6707 | 0.5661 |
| depth / sample-random / errors_missed | quadratic | 2.168 | 3.144 | 2.45 |
| depth / sample-random / errors_missed | quartic | 1.794 | 3.517 | 2.943 |
| depth / topology / total_seconds | quadratic | 0.08009 | 0.09017 | 0.0752 |
| depth / topology / total_seconds | quartic | 0.07504 | 0.09262 | 0.07772 |
| depth / topology / errors_missed | quadratic | 1.025 | 2.141 | 2.354 |
| depth / topology / errors_missed | quartic | 0.8299 | 2.196 | 2.164 |
| redundancy / combined / total_seconds | quadratic | 0.7614 | 0.6989 | 0.8529 |
| redundancy / combined / total_seconds | quartic | 0.306 | 0.3785 | 0.6248 |
| redundancy / combined / errors_missed | quadratic | 17.3 | 16.15 | 17.8 |
| redundancy / combined / errors_missed | quartic | 2.128 | 1.843 | 2.677 |
| redundancy / default / total_seconds | quadratic | 0.6325 | 0.8469 | 0.959 |
| redundancy / default / total_seconds | quartic | 0.6516 | 0.8609 | 0.975 |
| redundancy / default / errors_missed | quadratic | 0 | 0 | 0 |
| redundancy / default / errors_missed | quartic | 0 | 0 | 0 |
| redundancy / exact-equivalence / total_seconds | quadratic | 0.8092 | 0.7242 | 0.9373 |
| redundancy / exact-equivalence / total_seconds | quartic | 0.3688 | 0.4143 | 0.7258 |
| redundancy / exact-equivalence / errors_missed | quadratic | 0 | 0 | 0 |
| redundancy / exact-equivalence / errors_missed | quartic | 0 | 0 | 0 |
| redundancy / filter / total_seconds | quadratic | 1.39 | 1.381 | 1.301 |
| redundancy / filter / total_seconds | quartic | 0.8073 | 0.8981 | 1.186 |
| redundancy / filter / errors_missed | quadratic | 11.71 | 12.56 | 13.88 |
| redundancy / filter / errors_missed | quartic | 4.011 | 7.922 | 7.315 |
| redundancy / filter-adaptive / total_seconds | quadratic | 1.377 | 1.414 | 1.353 |
| redundancy / filter-adaptive / total_seconds | quartic | 0.8118 | 0.9334 | 1.256 |
| redundancy / filter-adaptive / errors_missed | quadratic | 11.71 | 12.56 | 13.88 |
| redundancy / filter-adaptive / errors_missed | quartic | 4.011 | 7.922 | 7.315 |
| redundancy / random / total_seconds | quadratic | 0.0448 | 0.06233 | 0.07423 |
| redundancy / random / total_seconds | quartic | 0.04716 | 0.06482 | 0.07628 |
| redundancy / random / errors_missed | quadratic | 0.7103 | 1.422 | 1.55 |
| redundancy / random / errors_missed | quartic | 0.5355 | 1.643 | 1.778 |
| redundancy / sample-random / total_seconds | quadratic | 0.4565 | 0.5697 | 0.7131 |
| redundancy / sample-random / total_seconds | quartic | 0.4706 | 0.5793 | 0.7209 |
| redundancy / sample-random / errors_missed | quadratic | 2.022 | 2.982 | 2.874 |
| redundancy / sample-random / errors_missed | quartic | 1.358 | 3.365 | 3.845 |
| redundancy / topology / total_seconds | quadratic | 0.7691 | 0.6849 | 0.8684 |
| redundancy / topology / total_seconds | quartic | 0.3051 | 0.3745 | 0.5998 |
| redundancy / topology / errors_missed | quadratic | 18.19 | 16.88 | 18.37 |
| redundancy / topology / errors_missed | quartic | 1.862 | 1.626 | 2.26 |

## Comparisons

![Held-out observations and model predictions](comparison-1.png)

![Held-out observations and model predictions](comparison-2.png)

![Held-out observations and model predictions](comparison-3.png)

![Held-out observations and model predictions](comparison-4.png)

![Held-out observations and model predictions](comparison-5.png)

![Held-out observations and model predictions](comparison-6.png)

![Held-out observations and model predictions](comparison-7.png)

![Held-out observations and model predictions](comparison-8.png)

![Held-out observations and model predictions](comparison-9.png)

![Held-out observations and model predictions](comparison-10.png)

![Held-out observations and model predictions](comparison-11.png)

![Held-out observations and model predictions](comparison-12.png)

![Held-out observations and model predictions](comparison-13.png)

![Held-out observations and model predictions](comparison-14.png)

![Held-out observations and model predictions](comparison-15.png)

![Held-out observations and model predictions](comparison-16.png)

![Held-out observations and model predictions](comparison-17.png)

![Held-out observations and model predictions](comparison-18.png)

![Held-out observations and model predictions](comparison-19.png)

![Held-out observations and model predictions](comparison-20.png)

![Held-out observations and model predictions](comparison-21.png)

![Held-out observations and model predictions](comparison-22.png)

![Held-out observations and model predictions](comparison-23.png)

![Held-out observations and model predictions](comparison-24.png)

![Held-out observations and model predictions](comparison-25.png)

![Held-out observations and model predictions](comparison-26.png)

![Held-out observations and model predictions](comparison-27.png)

![Held-out observations and model predictions](comparison-28.png)

![Held-out observations and model predictions](comparison-29.png)

![Held-out observations and model predictions](comparison-30.png)

![Held-out observations and model predictions](comparison-31.png)

![Held-out observations and model predictions](comparison-32.png)

![Held-out observations and model predictions](comparison-33.png)

![Held-out observations and model predictions](comparison-34.png)

![Held-out observations and model predictions](comparison-35.png)

![Held-out observations and model predictions](comparison-36.png)

![Held-out observations and model predictions](comparison-37.png)

![Held-out observations and model predictions](comparison-38.png)

![Held-out observations and model predictions](comparison-39.png)

![Held-out observations and model predictions](comparison-40.png)

![Held-out observations and model predictions](comparison-41.png)

![Held-out observations and model predictions](comparison-42.png)

![Held-out observations and model predictions](comparison-43.png)

![Held-out observations and model predictions](comparison-44.png)

![Held-out observations and model predictions](comparison-45.png)

![Held-out observations and model predictions](comparison-46.png)

![Held-out observations and model predictions](comparison-47.png)

![Held-out observations and model predictions](comparison-48.png)

