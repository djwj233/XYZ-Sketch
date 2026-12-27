"""Single-core replay of the paper's jobs. Keep failed trials and compare wire bytes."""
import argparse
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from common import dataset, fresh, save, sha
from build_review import build
from run_measurements import parse

CHECK = ('success', 'failure', 'logical_bits', 'payload_bits', 'payload_sha256',
         'alice_hash', 'bob_hash', 'residual_hash')


def run(cmd, cpu, timeout=600):
    p = subprocess.run(['taskset', '-c', str(cpu), *map(str, cmd)],
                       text=True, capture_output=True, timeout=timeout, check=True)
    rows = parse(p.stdout)
    if not rows or any(str(row['affinity']) != str(cpu) for row in rows):
        raise ValueError('missing result or affinity mismatch')
    if '--work-limit' in cmd:
        row, = rows
        row['work'] = json.loads(p.stderr)
    return rows


def baseline(source, out):
    src = source / 'algorithms/XYZ-Sketch-optimized/src/xyz_gf230_engine_ell10.cpp'
    binary = out / 'xyz-original'
    subprocess.run(['g++', '-O3', '-DNDEBUG', '-std=gnu++17', '-w', '-mpclmul',
                    '-DXYZ_TABLE_SQUARES', '-DXYZ_DYNAMIC_RECON', str(src),
                    '-lcrypto', '-o', str(binary)], check=True)
    return binary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, default=ROOT/'results/inputs')
    parser.add_argument('--baseline-source', type=Path, help='original baseline checkout')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--cpu', type=int, default=min(os.sched_getaffinity(0)))
    parser.add_argument('--main', action='store_true', help='refresh main XYZ curve')
    args = parser.parse_args()
    jobs_file = ROOT/'scripts/jobs'/('main-comparison.jsonl' if args.main else 'optimized-parameters.jsonl')
    jobs = [json.loads(line) for line in jobs_file.read_text().splitlines()]
    jobs = [j for j in jobs if j['engine'].startswith('xyz') and (args.main or j['d']==100000)]
    rand = random.Random(223)
    rand.shuffle(jobs)
    out = fresh('revision', args.out)
    exes = {'revised':build('xyz')}
    if args.baseline_source:
        exes['original'] = baseline(args.baseline_source, out)
    inputs = {key: dataset(key, args.data_root, out) for key in sorted({j['dataset'] for j in jobs})}
    save(out/'protocol.json', dict(jobs=jobs_file.name, jobs_sha256=sha(jobs_file),
         executables={k:sha(v) for k,v in exes.items()}, cpu=args.cpu, order_seed=223,
         compiler=subprocess.check_output(['g++','--version'],text=True).splitlines()[0],
         platform=platform.platform(), n_jobs=len(jobs), check=CHECK, N=10000000,
         metrics='thread CPU; updates on 2N inputs; decode = sender + memory copy + receiver'))
    errors = []
    with (out/'raw.jsonl').open('x') as f:
        for index, job in enumerate(jobs):
            a = job['args']
            cmd = [str(inputs[job['dataset']]) if v=='{dataset}' else v for v in a]
            versions = list(exes) if int(a[3]) in (8,10) else ['revised']
            if rand.getrandbits(1):
                versions.reverse()
            for variant in versions:
                row = run([exes[variant], *cmd], args.cpu, job['timeout'])[0]
                diff = [k for k in CHECK if row[k]!=job['expected'][k]]
                rec = dict(id=job['id'], variant=variant, d=job['d'], k=int(a[2]),
                           ell=int(a[3]), M=int(a[5]), trial=job['trial'], repetition=job['repetition'],
                           mismatches=diff, **row)
                print(json.dumps(rec), file=f, flush=True)
                if diff:
                    errors.append([job['id'], variant, diff])
                    print('mismatch',errors[-1],flush=True)
            if index%20==0:
                print(index+1,len(jobs),flush=True)
    save(out/'checks.json', dict(mismatches=errors, passed=not errors))
    if errors:
        raise RuntimeError('disagreement with archived results')


if __name__ == '__main__':
    main()
