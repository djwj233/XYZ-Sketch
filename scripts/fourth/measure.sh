#!/usr/bin/env bash
# Fresh measurements. For an offline rebuild, use scripts/reproduce.py round4.
set -euo pipefail
cd "$(dirname "$0")/../.."
py=${PYTHON:-python3}
workers=${WORKERS:-12}
cpu=${CPU:-10}
inputs=${XYZ_DATA_ROOT:-results/inputs}
out=${1:?Specify a new output directory relative to the repository or an absolute path}
mkdir -p "$(dirname "$out")"
mkdir "$out"
if [[ ! -f results/inputs/revision/telxatl/rib.20250101.0000.keys ]]; then
    echo "Missing local RouteViews inputs. Run scripts/revision/snapshots.py before timing." >&2
    exit 1
fi
"$py" -B scripts/build.py dataset matched iblt-output-control
"$py" -B scripts/fourth/data.py --out "$inputs/round4" --workers "$workers"
"$py" -B scripts/fourth/prepare.py --data-root "$inputs" --workers "$workers"
"$py" -B scripts/fourth/campaign.py fresh --workers "$workers" --data-root "$inputs/round4" --out "$out/fresh"
"$py" -B scripts/fourth/campaign.py archive --workers "$workers" --data-root "$inputs" --out "$out/archive"
"$py" -B scripts/fourth/campaign.py serial --cpu "$cpu" --data-root "$inputs" --out "$out/serial"
"$py" -B scripts/fourth/control.py --cpu "$cpu" --data-root "$inputs" --out "$out/control"
"$py" -B scripts/fourth/routes.py --out "$out/routes"
"$py" -B scripts/fourth/recovery.py --workers "$workers" --out "$out/recovery.csv"
"$py" -B scripts/fourth/recovery.py --workers "$workers" --independent --out "$out/independent.csv"
"$py" -B scripts/fourth/grid.py --workers "$workers" --data-root "$inputs" --out "$out/grid.csv"
"$py" -B scripts/fourth/supplement.py --workers "$workers" --data-root "$inputs" --out "$out/supplement"
"$py" -B scripts/fourth/summary.py --base "$out" --out "$out/summary"
"$py" -B scripts/fourth/plots.py --base "$out" "$out/summary"
