#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
dir=algorithms/XYZ-Sketch-optimized
out=results/build/core-tests
mkdir -p "$out"
compile_test(){
    local test=$1
    local src=$test
    local flags=(-mpclmul -DXYZ_TABLE_SQUARES -DXYZ_DYNAMIC_RECON)
    if [[ $test == generic ]]; then flags=(-DXYZ_GF230_BACKEND=0 -DXYZ_DYNAMIC_RECON); src=test; fi
    g++ -std=gnu++17 -O2 "${flags[@]}" "$dir/$src.cpp" -lcrypto -o "$out/$test"
    "$out/$test" > "$out/$test.log"
    cat "$out/$test.log"
}
export dir out
export -f compile_test
printf '%s\n' test generic equivalence fast-equivalence gcd-equivalence output-order-equivalence reconstruct-equivalence root-equivalence verify-equivalence | xargs -n1 -P4 bash -ec 'compile_test "$1"' _
