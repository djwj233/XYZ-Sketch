#!/usr/bin/env bash
# Regenerate the tables and figures from the recorded runs.
set -euo pipefail
cd "$(dirname "$0")/../.."
PYTHON=${PYTHON:-python3}
"$PYTHON" -B scripts/reproduce.py verify
"$PYTHON" -B scripts/revision/figures.py
