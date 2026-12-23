#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT
src=algorithms/baselines/iblt-compact
for bits in 32 16 8; do
    g++ -std=gnu++17 -O2 -DIBLT_SC_BITS="$bits" scripts/third/test_sc.cpp \
        "$src"/{iblt,compact_count,murmurhash3}.cpp -lcrypto -o "$out/check"
    "$out/check"
done
