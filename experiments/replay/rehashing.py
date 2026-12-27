"""Run the two scan decoders on identical full inputs and compare their outcomes."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
from build_review import ROOT, HERE, build


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--pairs", type=int, default=100, help="number of pairs per scale")
    cli.add_argument("--d", type=int, choices=(100000, 1000000))
    args = cli.parse_args()
    if not 1 <= args.pairs <= 100:
        cli.error("--pairs must be between 1 and 100")
    args.out.mkdir(parents=True, exist_ok=False)
    generator = build("dataset")
    inputs = json.loads((ROOT / "scripts/inputs.json").read_text())
    lookup = json.loads((HERE / "fingerprint/inputs.json").read_text())
    with (HERE.parent / "records/rehashing.csv").open() as handle:
        expected = {(int(r["d"]), int(r["trial"]), int(r["rehash"]), int(r["bits"])): r
                    for r in csv.DictReader(handle)}
    with (args.out / "results.jsonl").open("x") as output:
        for d in ([args.d] if args.d else [100000, 1000000]):
            engine = build("off-on-" + str(d))
            for trial in range(args.pairs):
                spec = inputs[lookup[f"{d}-{trial}"]]
                path = args.out / f"{d}-{trial}.bin"
                seeds = [str(spec["seeds"][k]) for k in ("identity", "alice_order", "bob_order")]
                subprocess.run([generator, path, "full", str(d), "10000000", *seeds],
                               check=True, capture_output=True)
                if hashlib.sha256(path.read_bytes()).hexdigest() != spec["sha256"]:
                    raise ValueError("Input SHA-256 mismatch")
                seen = {}
                for enabled in (0, 1):
                    lines = subprocess.check_output([engine, path, str(enabled)], text=True)
                    for line in lines.splitlines():
                        row = json.loads(line)
                        bits = row["fingerprint_bits"]
                        key = (d, trial, enabled, bits)
                        ref = expected[key]
                        identities = row["payload_sha256"], row["initial_residual_sha256"]
                        if enabled and seen[bits] != identities:
                            raise ValueError(f"Different paired input state at {key}")
                        if not enabled:
                            seen[bits] = identities
                        if row["status"] != ref["status"] or row["payload_bytes"] != int(ref["payload_bytes"]):
                            raise ValueError(f"Outcome mismatch at {key}")
                        print(json.dumps(dict(row, d=d, trial=trial, rehash=enabled)), file=output)
                    if len(lines.splitlines()) != 27 or len(seen) != 27:
                        raise ValueError("Incomplete width coverage")
                print(f"Verified d={d}, trial={trial}", flush=True)


if __name__ == "__main__":
    main()
