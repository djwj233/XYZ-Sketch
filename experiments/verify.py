"""Recompute key results from the included measurements. Python 3.8+, no network."""
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def read_csv(name, folder="data"):
    with (HERE / folder / (name + ".csv")).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def by(rows, names):
    grouped = defaultdict(list)
    for row in rows:
        grouped[tuple(row[n] for n in names.split())].append(row)
    return grouped


def index(rows, names):
    result = by(rows, names)
    assert all(len(r) == 1 for r in result.values()), ("Duplicate key", names)
    return {k: v[0] for k, v in result.items()}


def close(value, expected):
    assert math.isclose(float(value), float(expected), rel_tol=1e-10, abs_tol=1e-10), (value, expected)


def integrity():
    manifest = load("results/source-manifest.json")
    for name, digest in manifest.items():
        raw = (ROOT / name).read_bytes()
        assert digest in (hashlib.sha256(raw).hexdigest(),
                          hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()), name
    ledger = HERE / "SHA256SUMS"
    listed = set()
    for line in ledger.read_text().splitlines():
        digest, name = line.split("  ", 1)
        listed.add(name)
        data = (HERE / name).read_bytes()
        if Path(name).suffix not in (".pdf", ".png"):
            data = data.replace(b"\r\n", b"\n")
        assert hashlib.sha256(data).hexdigest() == digest, name
    print(f"Checked {len(manifest)} baseline sources and {len(listed)} experiment files.")


def parameters():
    threshold = read_csv("threshold")
    assert len(threshold) == 117
    ref = load("results/sharp/summary.json")
    for point, row in zip(ref, threshold):
        for k in ("d", "k", "ell", "M", "trials", "successes", "success_rate", "a", "z"):
            close(point[k], row[k])
        close(row["R"], 184 * int(row["M"]) / (30 * int(row["d"])))
        assert row["placement"] == {"naive":"standard"}.get(point["mode"], point["mode"])
    with (ROOT / "results/reference/heatmaps.csv").open() as fh:
        source = index(csv.DictReader(fh), "d M a z")
    heat = read_csv("peeling")
    assert len(heat) == 245 and sum(int(x["heuristic"]) for x in heat) == 5
    for key, row in index(heat, "d M a z").items():
        assert source[key]["successes"] == row["successes"]
        close(row["success_rate"], int(row["successes"])/int(row["trials"]))
    for name, validation, keys, length in [
            ("parameters", "parameter-validation", "k ell M", 12),
            ("placement", "placement-validation", "placement d M", 6)]:
        times = by(read_csv(name, "records"), keys)
        checks = by(read_csv(validation, "records"), keys)
        points = index(read_csv(name), keys)
        assert len(points) == length and times.keys() == points.keys() == checks.keys()
        for key, row in points.items():
            valid = checks[key]
            assert sorted(int(x["trial"]) for x in valid) == list(range(100))
            close(row["successes"], sum(int(x["success"]) for x in valid))
            close(row["trials"], len(valid))
            good = [x for x in times[key] if int(x["selected"])]
            trials = by(good, "trial")
            assert len(trials) == 5 and all(
                sorted(x["repetition"] for x in items) == ["0","1","2"] for items in trials.values())
            assert all(x["success"] == "1" and x["wire_bytes"] == row["wire_bytes"] for x in good)
            for metric in ("update_ns", "decode_ms"):
                close(row[metric], mean(float(x[metric]) for x in good))
                assert float(row[metric+"_lo"]) <= float(row[metric]) <= float(row[metric+"_hi"])
            close(row["R"], 8 * int(row["wire_bytes"]) / (30 * int(row["d"])))
    print("Figure 4, Figure 8 and Table 2: 117 thresholds, 245 grid points, 18 timing and validation groups.")


def comparison():
    rows = index(read_csv("comparison"), "method d")
    assert len(rows) == 44
    source = load("results/optimized/plotted-series.json")
    for method, series in source.items():
        for metric, column in [("communication", "R"), ("update", "update_ns"), ("decode", "decode_us")]:
            assert len(series[metric]) == sum(key[0] == method for key in rows)
            for d, y, limits in series[metric]:
                item = rows[method, str(d)]
                close(item[column], y)
                if limits:
                    close(item[column+"_lo"], limits[0])
                    close(item[column+"_hi"], limits[1])
    profiles = index(read_csv("profiles"), "method d")
    assert len(profiles) == 27
    checks = by(read_csv("profile-validation", "records"), "d")
    for key, item in profiles.items():
        trials = checks[(item["d"],)]
        assert sorted(int(x["trial"]) for x in trials) == list(range(int(item["trials"])))
        close(item["successes"], sum(int(x[item["method"]]) for x in trials))
        close(item["success_rate"], int(item["successes"])/int(item["trials"]))
        if key[0] == "XYZ":
            close(rows[key]["R"], 184 * int(item["M"]) / (30 * int(key[1])))
    close(profiles["XYZ", "300"]["success_rate"], 4315 / 5000)
    for item in read_csv("breakdown"):
        bits = sum(float(x) for k, x in item.items() if k.endswith("_bits"))
        close(item["R"], bits / (30 * int(item["d"])))
        close(item["R"], rows[item["method"], item["d"]]["R"])
    for item, truth in zip(read_csv("thresholds"), load("results/threshold-tables/expected.json")):
        for k in ("k", "ell", "c_peel", "c_orient"):
            close(item[k], truth[k])
        for k in ("peel", "orient"):
            c = truth["c_"+k]
            close(item[k+"_ratio"], truth["ell"]/c if c else math.inf)
    assert len(read_csv("thresholds")) == 48
    print("Figure 5, Figure 6a and Tables 4–6: 44 points per metric, three bit totals, 48 threshold pairs and 27 profiles.")


def rehashing():
    raw = read_csv("rehashing", "records")
    assert len(raw) == 10800
    groups = by(raw, "d rehash bits")
    points = index(read_csv("rehashing"), "d rehash bits")
    assert len(groups) == 108 and points.keys() == groups.keys()
    for key, items in groups.items():
        counts = Counter(x["status"] for x in items)
        row = points[key]
        assert sorted(int(x["trial"]) for x in items) == list(range(100))
        close(row["successes"], counts["success"])
        close(row["success_rate"], counts["success"]/100)
        for state in ("wrong_output", "decode_failed", "decode_budget_exceeded", "process_failure"):
            close(row[state], counts[state])
    for item in read_csv("paired"):
        d, bits = item["d"], item["bits"]
        a, b = (index(groups[d, check, bits], "trial") for check in ("0", "1"))
        assert all(a[j]["payload_bytes"] == b[j]["payload_bytes"] for j in a)
        c = Counter((a[j]["status"]=="success", b[j]["status"]=="success") for j in a)
        for pair, column in [((1,1), "both_success"), ((1,0),"only_off"),
                             ((0,1),"only_on"), ((0,0),"both_fail")]:
            close(item[column], c[pair])
    for d, off in [("100000",20),("1000000",23)]:
        for check, first in [("0",off),("1",5)]:
            assert min(int(bits) for (scale, on, bits), point in points.items()
                       if scale == d and on == check and int(point["successes"]) >= 90) == first
    scan = by(read_csv("sc-checksums", "records"), "bits cohort")
    for row in read_csv("sc-checksums"):
        fresh = scan[row["bits"], "fresh"]
        full = scan[row["bits"], "full"]
        assert len(full) == 30 and len(fresh) == 500
        close(row["successes"], sum(x["status"] == "success" for x in fresh))
        close(row["mean_bytes"], mean(int(x["wire_bytes"]) for x in full))
        close(row["xyz_saving"], 1 - 414000/float(row["mean_bytes"]))
    print("Figure 6b: 5,400 matched cases × two verification rules. First 90% recovery at 20/23 bits off, 5/5 on.")


def routeviews():
    rows = read_csv("routeviews", "records")
    keys = "policy hours method old"
    groups = by(rows, keys)
    pairs = index(read_csv("pairs"), keys)
    assert len(rows) == 1056 and len(groups) == 300 and groups.keys() == pairs.keys()
    profiles = load("experiments/replay/route-profiles.json")["profiles"]
    methods = {"XYZ":"xyz", "IBLT":"external_iblt", "IBLT+SC":"iblt_sc"}
    runs = 0
    for key, group in groups.items():
        item = pairs[key]
        reps = by(group, "repetition")
        runs += len(reps)
        close(len(reps), item["reps"])
        for attempts in reps.values():
            assert [int(x["attempt"]) for x in attempts] == list(range(1, len(attempts)+1))
            assert [x["success"] for x in attempts] == ["0"]*(len(attempts)-1) + ["1"]
            for i, x in enumerate(attempts):
                d = int(x["added"]) + int(x["removed"])
                close(x["d"], d)
                b = {"double":2*d, "half":(d+1)//2, "known":d, "fixed500":500}[x["policy"]]
                close(x["bound"], b)
                base = max(int(n) for n in profiles if int(n) <= b)
                resource = profiles[str(base)][methods[x["method"]]][0]
                close(x["resource"], math.ceil(resource * b * 1.05 / base) * 2**i)
                close(x["retry_bytes"], int(i>0))
        close(item["attempts"], len(group)/len(reps))
        close(item["wire_bytes"], sum(int(x[k]) for x in group for k in
              ("wire_bytes","retry_bytes","tail_bytes"))/len(reps))
        for k in ("build_ms","decode_ms"):
            close(item[k], sum(float(x[k]) for x in group)/len(reps))
        close(item["total_ms"], float(item["build_ms"])+float(item["decode_ms"]))
    assert runs == 600
    metrics = ("d","attempts","wire_bytes","build_ms","decode_ms","total_ms")
    for dataset, fields in [("sizing","policy method"),("routeviews","policy hours method")]:
        grouped = by(pairs.values(), fields)
        summary = index(read_csv(dataset), fields)
        assert len(summary) == (12 if dataset == "sizing" else 15)
        for key, point in summary.items():
            samples = grouped[key]
            close(point["n"], len(samples))
            for k in metrics:
                values = [float(x[k]) for x in samples]
                close(point[k], mean(values))
                if dataset == "routeviews":
                    close(point[k+"_min"], min(values))
                    close(point[k+"_max"], max(values))
            if dataset == "sizing":
                close(point["first_success"], sum(float(x["attempts"])==1 for x in samples))
                close(point["max_attempts"], max(float(x["attempts"]) for x in samples))
    print("Figure 7 and Table 7: 1,056 attempts → 600 runs → 300 policy/method/pair means. All cost totals agree.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so assertions are active.")
    integrity()
    parameters()
    comparison()
    rehashing()
    routeviews()
    print("Offline validation passed. No benchmarks were run.")
