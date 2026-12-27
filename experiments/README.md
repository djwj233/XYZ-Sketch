# XYZ-Sketch experiments

[Offline gallery](index.html) · [Reproduce the results](REPRODUCE.md) · [CSV tables](data/) · [Trial records](records/) · [Original vector panels](panels/)

Two replicas compare sets by sending a compact sketch. These experiments measure how many bits they send and how long it takes to build and decode a sketch. **XYZ** uses two hash locations and cells of capacity six unless a panel varies those parameters. **SC** means spatial coupling.

To explore the figures offline, open `experiments/index.html` from the extracted repository. Run `python3 -B experiments/verify.py` at the repository root to cross-check the data with no additional packages.

## Figure 5 · End-to-end comparison

![Communication, update time and decoding time against difference size](charts/comparison.svg)

Each replica has 10 million elements. The communication ratio **R** divides all transmitted bits by the number of differing items **d** times 30 bits. Update time is measured per input item. Decoding time includes serialization, transfer in memory and recovery, and is reported per differing item. Lower values are better.

| Method | R at d = 100,000 | Update, ns/item | Decode, µs/difference |
|---|---:|---:|---:|
| XYZ | 1.104 | 35.9 | 0.936 |
| IBLT | 3.014 | 146.2 | 1.062 |
| IBLT+SC | 2.590 | 200.2 | 2.620 |
| Rateless IBLT | 4.707 | 51.2 | 1,464.810 |

MiniSketch and CPISync have no completed run at this scale. Their lines end at the last completed measurement. Timing points average three runs on each of five successful pairs. Methods need not use the same successful pairs. The chart shows means. The CSV includes the recorded intervals. Standard IBLT and IBLT+SC use a scan-based decoder in Figures 5 and 7. XYZ uses a queue.

[Six-method comparison](data/comparison.csv) · [Figure 5a](panels/5a-communication.pdf) · [5b](panels/5b-update.pdf) · [5c](panels/5c-decode.pdf) · [Legend](panels/5-legend.pdf)

**Table 6.** The 90% recovery target guides calibration. Independent checks can fall below it. At d = 300, XYZ with 64 cells recovered 4,315 of 5,000 instances (86.3%). All counts are retained in [profiles.csv](data/profiles.csv) and [20,050 validation pairs](records/profile-validation.csv).

## Figure 7 · IPv4 prefix synchronization

![Bytes, build time and decoding time by interval on RouteViews snapshots](charts/routes.svg)

We compare 25 snapshot pairs from the RouteViews telxatl collector in January 2025, five per interval. The x-axis lists the five tested intervals as categories. Each point averages three runs per pair, then averages the five pairs. Bars span the smallest and largest pair means. With **d** known, all three methods recovered every pair on the first attempt.

| Method | Mean bytes | Build both sketches, ms | Decode, ms |
|---|---:|---:|---:|
| XYZ | 13,416 | 54.78 | 1.95 |
| IBLT | 32,811 | 251.27 | 1.85 |
| IBLT+SC | 33,133 | 247.41 | 2.26 |

[Original Figure 7](panels/7-routeviews.pdf) · [Interval means and ranges](data/routeviews.csv) · [Pair means](data/pairs.csv) · [1,056 attempts](records/routeviews.csv)

**Table 7.** [Initial estimates and retry costs](data/sizing.csv) cover known d, half d rounded up, twice d, and a fixed guess of 500. Each retry requests another sketch and doubles the budget. [The routing profiles](replay/route-profiles.json) use a 5% margin after scaling. At the reference scale 300, their starting sizes for XYZ and IBLT+SC are 65 and 470 cells. Table 6 uses 64 and 462 for its separate fixed-size synthetic comparison.

## Figure 4 · Thresholds and parameter choices

![Comparison of three placement rules](charts/threshold.svg)

At d = 10,000, we vary the number of cells and plot recovery against the resulting communication ratio. Each point counts 100 trials. The transition occurs at a smaller communication ratio for circular SC.

[Threshold data](data/threshold.csv) · [Figure 4a](panels/4a-threshold.pdf) · [4b](panels/4b-peeling.pdf)

![Capacity sweep for k equal to two and three](charts/capacity.svg)

At d = 100,000 the sweep varies the number of hash locations **k** and the cell capacity **ℓ**. The measurements use the serial implementation with specialized routines through ℓ = 10. The original panels plot the trade-off against R. The compact chart above plots the three metrics against ℓ.

[Capacity data](data/parameters.csv) · [Trials](records/parameters.csv) · [Validation](records/parameter-validation.csv) · [Figure 4c](panels/4c-decode.pdf) · [4d](panels/4d-update.pdf) · [Legend](panels/4-legend.pdf)

**Table 2.** [Placement ablation](data/placement.csv) compares uniform, standard SC and circular SC. Each placement has its own size calibration. At d = 100,000 the circular table has 17,968 cells, or 413,264 bytes, while Figure 5 uses 18,000 cells, or 414,000 bytes. See the [timings](records/placement.csv) and [independent checks](records/placement-validation.csv).

## Figure 6 · Sources of communication savings

![Contribution of payload, metadata and checksum fields](charts/breakdown.svg)

At d = 100,000, the ratio for XYZ consists of 1.080 in polynomial coefficients and 0.024 in counters. IBLT+SC contributes 1.120 in keys and another 1.195 in checksums alone.

[Component totals](data/breakdown.csv) · [Figure 6a](panels/6a-breakdown.pdf)

![Standard IBLT success rate with and without checking the candidate location](charts/checksums.svg)

Rehashing checks that the recovered key maps back to the current cell. Without this check, the first tested widths reaching 90% recovery are 20 and 23 bits. With the check, both scales first reach 90% at 5 bits and reach 99% at 8 bits. The paired sweep reuses the same 100 inputs per scale across widths.

[Figure 6b](panels/6b-rehashing.pdf) · [Rates and failure modes](data/rehashing.csv) · [Paired outcomes](data/paired.csv) · [10,800 outcomes](records/rehashing.csv)

The [separate IBLT+SC sweep](data/sc-checksums.csv) uses 500 validation inputs for recovery and 30 full input pairs for average bytes. Each of the 12-, 16- and 32-bit settings recovers 491 of 500 cases. The 8-bit setting recovers 481 and still sends more bytes than XYZ. [Trial records](records/sc-checksums.csv)

## Figure 8 · Peeling simulations

![Five heatmaps with highlighted heuristic settings](charts/heatmaps.svg)

Each grid point simulates ideal peeling over 100 trials with k = 2 and ℓ = 6. Recovery depends only on the placement. No false positives are simulated. The grid at d = 10,000 and M = 1,948 corresponds to Figure 4b.

[Heatmap data](data/peeling.csv) · [Figure 4b](panels/4b-peeling.pdf) · [Figure 8 at d = 3,000](panels/8a-heatmaps.pdf) · [Figure 8 at d = 100,000](panels/8b-heatmaps.pdf)

**Tables 4 and 5.** [Numerical thresholds and implied space ratios](data/thresholds.csv) list all 48 combinations. The peeling ratio is infinite for k = 2 and ℓ = 1.
