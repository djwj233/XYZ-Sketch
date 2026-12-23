#!/usr/bin/env bash
# Regenerate the experimental tables and figures from the preserved raw observations.
set -euo pipefail
cd "$(dirname "$0")/../.."
PYTHON=${PYTHON:-python3}
"$PYTHON" -B scripts/reproduce.py verify
sha256sum --quiet --check results/final/raw.sha256
"$PYTHON" -B scripts/final/charts.py
