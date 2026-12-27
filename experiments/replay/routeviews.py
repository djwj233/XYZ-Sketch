"""Measure the three fixed-table methods on the pinned RouteViews snapshots."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import random
import subprocess

from build_review import ROOT, HERE, build


def run(method, fd, bound, seed, rep, j, profiles, engines):
    base = max((n for n in profiles if n <= bound), default=min(profiles))
    res, k, z, a = profiles[base][method]
    size = math.ceil(res * max(bound, base) * 1.05 / base) * 2**j
    path = f"/proc/self/fd/{fd}"
    if method == "xyz":
        cmd = [engines["scan-xyz"], "--run", path, k, 6, "circular", size, a, z, seed]
    else:
        cmd = [engines["scan-iblt"], path, method, size, k, z, seed, 1, rep % 2]
    result = subprocess.check_output(list(map(str, cmd)), text=True, pass_fds=(fd,), timeout=60)
    rows = [line.split("\t") for line in result.splitlines()]
    assert [x[1] for x in rows] == (["xyz-gf230"] if method == "xyz" else ["canonical", "compact_count"])
    v = rows[-1]
    assert len(v) == 19 and v[2:4] in (["1", "success"], ["0", "decode_failed"])
    if method != "xyz":
        assert rows[0][2:4] + rows[0][13:16] == v[2:4] + v[13:16]
    return dict(resource=size, success=int(v[2]), wire_bytes=int(v[7]) // 8,
                build_ms=1000 * sum(map(float, v[8:10])), decode_ms=1000 * sum(map(float, v[10:13])))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--cpu", type=int, default=min(os.sched_getaffinity(0)))
    cli.add_argument("--limit", type=int, default=25, help="number of snapshot pairs")
    cli.add_argument("--keys", type=Path, default=ROOT / "results/inputs/revision/telxatl")
    args = cli.parse_args()
    if not __debug__ or not 1 <= args.limit <= 25:
        cli.error("Use normal Python mode with --limit between 1 and 25")
    os.sched_setaffinity(0, {args.cpu})
    jobs = json.loads((HERE / "route-jobs.json").read_text())
    random.Random(223).shuffle(jobs)
    jobs = jobs[:args.limit]
    plan = json.loads((HERE / "route-profiles.json").read_text())
    profiles = {int(k): v for k, v in plan["profiles"].items()}
    manifest = json.loads((HERE / "snapshots.json").read_text())["files"]
    hashes = {x["file"]: x["keys_sha256"] for x in manifest}

    def key(name):
        return args.keys / Path(name).with_suffix(".keys")

    for name in {fn for _, old, new, _ in jobs for fn in (old, new)}:
        if hashlib.sha256(key(name).read_bytes()).hexdigest() != hashes[name]:
            raise ValueError(f"Unexpected key file for {name}")
    with (HERE.parent / "records/routeviews.csv").open() as file:
        refs = {(x["old"], x["new"], x["policy"], x["method"], int(x["repetition"]), int(x["attempt"])): x
                for x in csv.DictReader(file)}
    methods = {"xyz": "XYZ", "external_iblt": "IBLT", "iblt_sc": "IBLT+SC"}
    engines = {name: build(name) for name in ("prefix", "scan-iblt", "scan-xyz")}
    args.out.mkdir(parents=True, exist_ok=False)
    with (args.out / "attempts.jsonl").open("x") as out:
        for h, old, new, work in jobs:
            seed = int(plan["seeds"][old+"|"+new])
            for rep in range(3):
                with os.fdopen(os.memfd_create("prefix-pair"), "rb+") as buf:
                    fd = buf.fileno()
                    meta = json.loads(subprocess.check_output(
                        [engines["prefix"], key(new), key(old), f"/proc/self/fd/{fd}"],
                        pass_fds=(fd,), text=True))
                    d = meta["d"]
                    for index, policy, method in work:
                        if index != rep:
                            continue
                        b = dict(known=d, half=(d+1)//2, double=2*d, fixed500=500)[policy]
                        for j in range(7):
                            rec = run(method, fd, b, seed, rep, j, profiles, engines)
                            ref = refs[old, new, policy, methods[method], rep, j+1]
                            assert all(rec[k] == int(ref[k]) for k in ("success", "wire_bytes", "resource"))
                            assert all(meta[k] == int(ref[k]) for k in ("added", "removed", "d", "short_d"))
                            rec.update(d=d, old=old, new=new, hours=h, policy=policy, method=methods[method],
                                       repetition=rep, attempt=j+1, retry_bytes=int(j > 0),
                                       tail_bytes=meta["tail_bytes"] if not j else 0)
                            if not j:
                                rec["build_ms"] += meta["partition_s"] * 1000
                                rec["decode_ms"] += meta["tail_decode_s"] * 1000
                            print(json.dumps(rec), file=out, flush=True)
                            if rec["success"]:
                                break
                        assert rec["success"]
            print(f"{old} +{h} hours, d={d}", flush=True)


if __name__ == "__main__":
    main()
