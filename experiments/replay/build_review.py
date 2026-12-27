"""Build the experiment-specific drivers in a separate cache on x86-64 Linux."""
import argparse
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
A = ROOT / "algorithms"
OUT = ROOT / "results/build/current"
BASE = A / "XYZ-Sketch-optimized/src"
XYZ_FLAGS = ["-mpclmul", "-DXYZ_TABLE_SQUARES", "-DXYZ_DYNAMIC_RECON"]
TARGETS = ["xyz", "dataset", "prefix", "scan-xyz", "scan-iblt", "off-on-100000", "off-on-1000000"]


def build(name):
    if name not in TARGETS:
        raise ValueError(name)
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OUT / name
    if exe.exists():
        return exe
    flags = ["g++", "-std=gnu++17", "-O3", "-DNDEBUG", "-w"]
    if name in ("xyz", "scan-xyz"):
        # The ordinary source directory supplies the unchanged minisketch headers.
        flags += XYZ_FLAGS + ["-I", str(BASE)]
        folder = HERE / "xyz/src" if name == "xyz" else BASE
        sources = [folder / "xyz_gf230_engine.cpp"]
    elif name == "scan-iblt":
        sources = [A / "baselines/iblt-compact" / fn for fn in
                   ("engine.cpp", "iblt.cpp", "compact_count.cpp", "murmurhash3.cpp")]
    elif name == "prefix":
        sources = [HERE / "prefix_pair.cpp"]
    elif name == "dataset":
        sources = [ROOT / "scripts/dataset_engine.cpp"]
    else:
        d = name.split("-")[-1]
        original = A / "baselines" / ("fingerprint-" + d)
        flags += ["-I", str(original)]
        sources = [HERE / "fingerprint" / d / fn for fn in ("engine.cpp", "iblt.cpp")]
        sources.append(original / "murmurhash3.cpp")
    subprocess.run(flags + [str(p) for p in sources] + ["-lcrypto", "-o", str(exe)], check=True)
    return exe


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="*", help="optional subset of " + ", ".join(TARGETS))
    for target in parser.parse_args().targets or TARGETS:
        print(build(target), flush=True)
