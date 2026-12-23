#!/usr/bin/env bash
# Recompute measurements in a new directory without replacing the manuscript archive.
set -euo pipefail
cd "$(dirname "$0")/../.."
PYTHON=${PYTHON:-python3}
DATA=${DATA:-results/inputs}
WORKERS=${WORKERS:-4}
OUT=${OUT:-$(mktemp -d results/repeat-XXXXXXXX)}
BASE=${BASE:-baseline-0a963d6}
if [[ ! -e "$BASE/algorithms/XYZ-Sketch-optimized/src/xyz_gf230_engine_ell10.cpp" ]]; then
    BASE="$OUT/baseline-0a963d6"
    mkdir -p "$BASE"
    git archive 0a963d6 algorithms/XYZ-Sketch-optimized | tar -x -C "$BASE"
fi
printf 'Measurement directory %s\n' "$OUT"
"$PYTHON" -B scripts/final/benchmark.py --data-root "$DATA" --workers "$WORKERS" --out "$OUT/full"
"$PYTHON" -B scripts/final/reliability.py --workers "$WORKERS" --out "$OUT/heldout"
"$PYTHON" -B scripts/final/followup.py --data-root "$DATA" --workers "$WORKERS" --out "$OUT/followup"
"$PYTHON" -B scripts/final/capacity.py --data-root "$DATA" --workers "$WORKERS" --baseline-source "$BASE" --out "$OUT/capacity"
"$PYTHON" -B scripts/reproduce.py optimized-sharp --data-root "$DATA" --workers "$WORKERS" --limit 101 --out "$OUT/sharp101"
"$PYTHON" -B scripts/revision/parameter_check.py --data-root "$DATA" --workers "$WORKERS" --out "$OUT/supplement/reliability"
CPU=$("$PYTHON" -c 'import os;print(min(os.sched_getaffinity(0)))')
"$PYTHON" -B scripts/revision/ablation.py --data-root "$DATA" --cpu "$CPU" --workers "$WORKERS" --out "$OUT/supplement/ablation"
"$PYTHON" -B scripts/revision/control.py --data-root "$DATA" --workers "$WORKERS" --ablation "$OUT/supplement/ablation" --out "$OUT/supplement/control"
"$PYTHON" -B scripts/revision/snapshots.py --workers "$WORKERS"
"$PYTHON" -B scripts/final/windows.py --workers "$WORKERS" --out "$OUT/routes"
"$PYTHON" -B scripts/final/equivalence.py --out "$OUT/equivalence" --workers "$WORKERS"
"$PYTHON" -B scripts/final/charts.py --base "$OUT"
