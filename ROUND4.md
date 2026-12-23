# Reproducing the matched comparison

The [current results](results/fourth/summary/) use the [matched driver](algorithms/matched/runner.cpp).
This branch contains the experimental code and recorded measurements. The data rebuild runs independently of LaTeX and the paper source.

## Offline rebuild

Use a Linux environment with Python, GNU coreutils and Poppler (`pdftoppm`).
The recorded build used Python 3.8.10, NumPy 1.24.4 and Matplotlib 3.7.5.
Library versions and installed fonts can affect rendering.

~~~bash
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r scripts/requirements.txt
python3 -B scripts/reproduce.py round4
~~~

After dependency installation, the command works offline without the large input files. It checks the source and raw observation manifests, regenerates 33 CSVs across the four experiment revisions, compares the tables byte for byte and checks four rendered figures. The output directory is printed at the end. Its `fourth/` subdirectory contains the current results.

## Run the new measurements

Use x86-64 Linux with GCC, PCLMUL support, libcrypto development headers, taskset, readable sysfs CPU topology and procfs. Use two or more physical cores. The run here used an i9-10980XE and GCC 9.4.0. The input caches use about 21 GiB per synthetic cohort and additional space for RouteViews. The snapshot command downloads missing RouteViews files and checks their digests. The two full-input batches and all controls run sequentially. Reserve a quiet measurement period. Report the processor, host load, compiler and worker counts when comparing machines.

~~~bash
python3 -B scripts/revision/snapshots.py --workers 2
WORKERS=12 CPU=10 PYTHON=python3 bash scripts/fourth/measure.sh results/runs/new-round4
~~~

Use a new output path. CPU names one allowed logical CPU for serial runs. WORKERS should be at most the number of available physical cores. The route study uses two workers. The optional XYZ_DATA_ROOT sets the synthetic input cache. The RouteViews cache is results/inputs/revision/telxatl. The script contains the individual commands in execution order. Missing synthetic inputs are regenerated from seeds. The data and prepare stages verify complete files before timing.

The original 30-pair sample at each size and the new 30-pair sample have separate protocols and seeds. If a timing run stops, repeat its campaign.py or routes.py command with the original arguments. A complete pair or window is committed atomically. The driver checks the saved measurement protocol and binary identity. The summary also checks the expected set and order of attempts, timestamps, affinity, work bounds, directed outputs, stages and byte accounting. Never merge timing samples across different builds into a single cohort. The supplement and control commands take new output directories.

For the earlier third-round sweep only, scripts/third/resume_sweep.py FOLDER verifies both progress files against the recorded sweep and requires the same executable and grid. It replays a block if necessary and only replaces the primary CSV after validating the complete result. It rejects malformed prefixes without overwriting either file. This is a deterministic replay tool.

## What the files measure

* algorithms/matched/runner.cpp contains the common measurement function. The fixed queue, compact IBLT format, integer placement and fixed-size cell layout are in key_table.hpp. The control uses the earlier compact implementation with a single templated peeling loop for both output types.
* results/fourth/summary/timing.csv reports each batch, scale and method. Update divides total insertion time by 20 million. Decode includes packing, memory copy, parsing, subtraction, peeling and normalization. total_ms includes all rebuilds. with_setup_ms adds table setup on every attempt. The two busy fields average observed first-attempt utilization fractions. Conditional means are blank when no sample qualified.
* contrast.csv uses the ratio of paired sample means, with XYZ in the numerator. The saving is one minus this ratio. The joint group restricts to successes for all three methods on the first attempt. The main estimates use all pairs. The 10,000 resamples provide pointwise intervals. control.csv distinguishes the two supplied diagnostic runs and our balanced same-table control.
* validation.csv uses the independent difference-only sample. recovery.csv in the raw directory replays the earlier validation cohort. independent.csv uses seeds derived in recovery.py. Neither measures update time. The 30 full pairs at each scale provide the timing and retry observations. overlap.csv checks sample reuse by full file digest.
* routeviews.csv averages repetitions within a window before averaging five windows at each interval. Windows overlap. The long-prefix message is sent once. Its partition and decoding CPU are charged. Requests add one byte per retry. Wire costs omit transport headers, propagation and network delay.
* equal.csv, equal-paired.csv and width.csv cover the 414,000-byte cap and the checksum widths. The short checksum tests use the earlier scan code to change just the bit width. The main driver uses 32 bits for both IBLTs.
* evidence/grid_inputs.csv and grid_ref.csv record 200 calibration files and 23,400 observations. grid.py validates directed differences after regeneration. It checks five fields after removing common keys at 10,000 differences and six including message hashes with 200,000 keys per side at 100,000 differences. Use --limit 1 for a 234-attempt smoke test. Full replay is checked against both stored calibration summaries and grid_out.csv.
* The supplied fourth-review traces in evidence are separate from the new observations. The original widths and retry experiments come from results/third. The earlier experimental archives provide development and historical controls. Their timing curves do not supply the current fixed-method comparison.

## Regression commands

~~~bash
python3 -B scripts/fourth/test_protocol.py
python3 -B scripts/fourth/test_resume.py
python3 -B scripts/fourth/boundaries.py
bash scripts/fourth/check.sh
bash scripts/third/check.sh
bash scripts/revision/check_core.sh
~~~

The tests cover both field implementations, the full-cell constant-polynomial case, legal and illegal 30-bit keys, 250 placement and wire comparisons, stalled or bounded peeling, damaged wire data and interrupted replay.
