#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/../.."
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
g++ -std=gnu++17 -O3 -Ialgorithms/XYZ-Sketch-unoptimized scripts/fourth/prime_cell.cpp -o "$dir/prime"
"$dir/prime"
for flags in "" "-DXYZ_DYNAMIC_RECON" "-DXYZ_DYNAMIC_RECON -DXYZ_SHORT_CELLS=0" ; do
    g++ -std=gnu++17 -O3 -mpclmul -DXYZ_TABLE_SQUARES $flags -Ialgorithms/XYZ-Sketch-optimized/src scripts/fourth/pure_cell.cpp -o "$dir/gf"
    "$dir/gf"
done
