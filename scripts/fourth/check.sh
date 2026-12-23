#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
src=algorithms/baselines/iblt-compact
g++ -std=gnu++17 -O3 -DNDEBUG -mpclmul -DXYZ_TABLE_SQUARES -DXYZ_DYNAMIC_RECON \
    scripts/fourth/test_matched.cpp "$src"/{iblt,compact_count,murmurhash3}.cpp -lcrypto -o "$tmp/test"
"$tmp/test"
bash scripts/fourth/check_cells.sh
