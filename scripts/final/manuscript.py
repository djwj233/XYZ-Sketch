"""Regenerate and validate the experimental tables and figures from saved observations."""
import subprocess
import sys


def rebuild(root, out, second=False, third=False, fourth=False):
    third = third or fourth
    python = [sys.executable, "-B"]
    saved = root / "results/final"

    def run(command, cwd=root, **kwargs):
        subprocess.run(command, check=True, cwd=cwd, **kwargs)

    run(python + ["scripts/reproduce.py", "verify"])
    run(["sha256sum", "--quiet", "-c", "results/final/raw.sha256"])
    data = out / "data"
    run(python + ["scripts/final/charts.py", "--out", data])
    for pattern in ("*.csv", "selected.json", "validation.json"):
        sources = sorted(p.name for p in saved.glob(pattern))
        if not sources or sorted(p.name for p in data.glob(pattern)) != sources:
            raise ValueError("Unexpected set of regenerated files for " + pattern)
        for name in sources:
            if (data/name).read_bytes() != (saved/name).read_bytes():
                raise ValueError(f"Rebuilt {name} differs from the archived results")
    if second or third:
        run(["sha256sum", "--quiet", "-c", "results/second/raw.sha256"])
        run(python + ["scripts/second/summary.py", "--out", data/"second"])
        summary = root / "results/second/summary"
        for name in ("load", "work", "windows-over-guess", "order-means", "paired"):
            path = name + ".csv"
            if (summary/path).read_bytes() != (data/"second"/path).read_bytes():
                raise ValueError(f"Rebuilt {path} differs from the second-round results")
    if third:
        run(["sha256sum", "--quiet", "-c", "results/third/raw.sha256"])
        run(python + ["scripts/third/summary.py", "--out", data/"third"])
        summary = root / "results/third/summary"
        for name in ("timing", "schedule", "width", "budget", "contrast"):
            path = name + ".csv"
            if (summary/path).read_bytes() != (data/"third"/path).read_bytes():
                raise ValueError(f"Rebuilt {path} differs from the third-round results")
    if fourth:
        run(["sha256sum", "--quiet", "-c", "results/fourth/raw.sha256"])
        output = data/"fourth"
        run(python + ["scripts/fourth/summary.py", "--out", output])
        run(python + ["scripts/fourth/plots.py", output])
        source = root/"results/fourth/summary"
        for pattern, count in [("*.csv", 10), ("figures/*.pdf", 4)]:
            files = sorted(source.glob(pattern))
            if len(files)!=count:
                raise ValueError("Missing fourth-round outputs")
            for f in files:
                rebuilt = output/f.relative_to(source)
                if f.suffix=='.pdf':
                    render=lambda p:subprocess.check_output(["pdftoppm","-singlefile","-r","144",p])
                    if render(f)!=render(rebuilt):raise ValueError(f"Plot changed {f}")
                elif f.read_bytes()!=rebuilt.read_bytes():
                    raise ValueError(f"Table changed {f}")
    print("Verified experimental outputs in", data)
