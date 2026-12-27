# Reproducing the current results

[Results and figures](README.md) · [Baseline implementation](../README.md) · [Checksums](SHA256SUMS)

All commands start at the repository root. A ZIP snapshot works without Git metadata or submodules. Keep the directory structure intact.

## 1. Inspect and check the stored data

Open `experiments/index.html` offline or browse [the results](README.md). The site reads its images from the archive and makes no external requests.

```bash
python3 -B experiments/verify.py
```

Python 3.8 or newer is sufficient. The checker verifies the baseline source manifest, experiment file checksums and data relationships. It reconstructs serial timing means, counts independent validation successes, pairs the two rehashing conditions by trial and recomputes synchronization costs including retries. It compares the six method curves with [the stored series](../results/optimized/plotted-series.json) by method and difference size. Text checksums allow Windows line endings.

## 2. Redraw the summary plots

```bash
python3 -B experiments/plot.py results/runs/redrawn
```

Choose a new destination each time. This writes seven SVG charts using only the standard library. They summarize the CSVs and use layouts designed for a browser. The [original PDF panels](panels/) retain the axes and layout used in the paper. No benchmark is needed to redraw the charts.

## 3. Collect new measurements

The following commands are separate, potentially expensive experiments. Use an x86-64 Linux machine with PCLMUL, GCC with C++17, OpenSSL development headers, Python 3.8+, and taskset. The complete six-method comparison also uses NTL, GMP, and Go 1.21+. Typical Debian or Ubuntu packages include `build-essential libssl-dev libntl-dev libgmp-dev python3 util-linux` plus a compatible Go installation. For the original structural simulations and plotting scripts, install [the additional packages](../scripts/requirements.txt) in a Python 3.8–3.11 virtual environment. Third-party source code and notices are included under [algorithms](../algorithms/).

For source hashes, use an archive extracted on Linux or `git -c core.autocrlf=false clone <repository-URL>`. The original runner checks raw file bytes. Build products and input caches are stored under `results/`. Use a fresh path for each `--out`. Allow tens of GB for full synthetic campaigns. Large generated inputs and RouteViews RIB files are excluded from the archive. The recorded times use a Core i9-10980XE, GCC 9.4.0 and Go 1.21.13. Expect different times on other machines.

```bash
# Compile the additional C++ drivers without running a campaign.
python3 -B experiments/replay/build_review.py
# Check the baseline inputs and run one small functional example.
python3 -B scripts/reproduce.py verify
python3 -B scripts/reproduce.py optimized-comparison --d 100 --method xyz --smoke
```

### Figure 4 and Table 2

```bash
python3 -B scripts/reproduce.py optimized-sharp --workers 1
python3 -B experiments/replay/measure.py --out results/runs/capacity
python3 -B experiments/replay/parameter_check.py --workers 1 --out results/runs/capacity-check
python3 -B experiments/replay/ablation.py --workers 1 --out results/runs/placement
```

Figure 4a uses the [original threshold sweep](../results/sharp/summary.json). Figures 4c and 4d use [the revised engine](replay/xyz/src/xyz_gf230_engine.cpp) with specialized routines through capacity 10. The program uses the original parameter jobs and checks each result against the archived wire and recovery identities. It measures one job at a time on a single CPU. The independent validation pass covers 100 inputs per (k, ℓ). The older `optimized-parameters` command in the root guide exercises the earlier implementation.

Table 2 uses a separate size search on archived grids at d = 10,000 and 100,000. Each placement uses the smallest tested payload whose Wilson lower endpoint is at least 90%. For timing, each configuration is measured three times on each of the first five jointly successful input pairs. The record files include the selection flag and the failed attempts. Update nanoseconds divide the CPU time for both insert streams by 20 million. Divide `decode_ms` by d and multiply by 1,000 to obtain microseconds per differing item. Timing intervals bootstrap the five pair means.

### Figures 4b and 8, Tables 4 and 5

```bash
python3 -B scripts/reproduce.py paper-heatmaps
python3 -B scripts/reproduce.py threshold-tables
python3 -B scripts/reproduce.py heuristic-calibration
```

The [peeling grid](data/peeling.csv) contains the five displayed subsets of [the simulation archive](../results/reference/heatmaps.csv). The theoretical threshold and space ratios use [these reference roots](../results/threshold-tables/expected.json).

### Figure 5, Figure 6a and Table 6

```bash
python3 -B scripts/reproduce.py main-comparison --dry-run
python3 -B scripts/reproduce.py main-comparison --workers 1
```

This replays the original [six-method jobs](../scripts/jobs/main-comparison.jsonl). Both fixed-table IBLT variants use a scan decoder with compressed counters. XYZ uses a peeling queue. The Rateless IBLT update timer measures ingestion and its decode timer includes on-demand coded symbols. The main comparison times successful pairs. It does not estimate the cost of retries. Empty interval columns in `comparison.csv` indicate that the source reported a point without an interval.

Each Figure 6a bar divides the sum of [the measured fields](../results/figures/communication-breakdown.json) by 30d. Table 6 uses [fixed synthetic profiles](data/profiles.csv) and a separate [independent recovery check](records/profile-validation.csv). This check cancels common keys before evaluating recovery. The 90% target applies to calibration. The original fixed profiles include XYZ at 64 cells and IBLT+SC at 462 cells for d = 300.

### Figure 6b

```bash
# One complete pair at one scale, across all 27 widths and both verification rules.
python3 -B experiments/replay/rehashing.py --d 100000 --pairs 1 --out results/runs/one-pair
# The full paired sweep retains about 17 GB of generated input files.
python3 -B experiments/replay/rehashing.py --out results/runs/paired
```

The runner regenerates full inputs from [the seed manifest](../scripts/inputs.json) and verifies SHA-256 digests. Both scans test the same counters, checksums and serialized inputs. Only the location check changes. The recorded sweep used archived no-check observations and a paired replay. The supplied runner executes both settings and compares outcomes with [the 10,800 recorded results](records/rehashing.csv). It counts exact directed recovery. Limits of 10d peel operations and 100M inspections, where M is the cell count, are enforced in both conditions. Results at neighboring widths reuse inputs. The separate supplementary IBLT+SC width comparison is available as [records](records/sc-checksums.csv) and [means](data/sc-checksums.csv).

### Figure 7 and Table 7

```bash
# Network access is needed to fetch the 26 public snapshots if absent.
python3 -B experiments/replay/snapshots.py --workers 1
python3 -B experiments/replay/routeviews.py --limit 1 --out results/runs/one-window
python3 -B experiments/replay/routeviews.py --out results/runs/routes
```

The [snapshot manifest](replay/snapshots.json) pins the RouteViews telxatl RIBs and key hashes. With a precomputed cache, skip the download and use `--keys path/to/keys`. The runner uses the baseline GF(2³⁰) and compact-count scan engines from Figure 5. It requires Linux with `memfd_create` and procfs. The [schedule](replay/route-jobs.json) pairs each January 1–5 midnight UTC snapshot with observations 2, 6, 12, 24 and 168 hours later. Historical seeds remain fixed.

For the largest reference scale s at most the estimate b, retain its parameters and scale its resource budget by 1.05 b/s, rounding up. The [routing profiles](replay/route-profiles.json) use 65 and 470 cells at s = 300 for XYZ and IBLT+SC. The standard IBLT resource is an expected key count and its constructor expands it to a multiple of four cells. Each retry doubles the budget, rebuilds both tables and adds one request byte. The exact side message for prefixes longer than 28 bits is charged only once. Each [attempt record](records/routeviews.csv) includes table bytes, retry bytes and side-message bytes separately.

The known-size and fixed-500 cases each have three repetitions per pair. Half and double estimates have one each. Sum attempts within a run and average repetitions for each snapshot pair. Table 7 weights the 25 pairs equally. Figure 7 groups the known-size results by interval and reports the range of five pair means. The runner checks the observed outcomes and payload sizes before writing new timings.

## Scope of the archive

The baseline suite preserves the original jobs. The supplemental code under [replay](replay/) includes the revised capacity engine, the paired verification drivers and the routing workload. The independent Table 6 recovery check and the supplemental IBLT+SC width study include per-trial records for offline recomputation. The archive does not include standalone input generators for these last two validation cohorts. Project code uses [MIT](../LICENSE). The original IBLT and MiniSketch notices accompany their respective implementations.
