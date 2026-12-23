"""Rerun every selected XYZ full input and all snapshot policies with work limits."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts/final'))
from benchmark import CHECK, PROFILES, build, physical, resolve, run, sha, save
from windows import REPETITIONS, LIMIT
from routeviews import trial
from snapshots import CACHE, pairs

FINAL = ROOT/'results/final'
REV = ROOT/'scripts/revision'


def synthetic(data_root, key, info, cpu, exe, gen):
    path = resolve(data_root, key, info, gen)
    d, i = info['d'], info['trial']
    source = FINAL/(f'followup/full-{i}.json' if d == 1000000 else f'full/{d}-{i}.json')
    old = json.loads(source.read_text())
    if old['input_sha256'] != info['sha256']:
        raise ValueError('input manifest mismatch')
    cells, k, z, a = PROFILES[d]['xyz']
    records = []
    for step in (0, 1):
        previous = old['rows']['xyz'][step]
        cmd = [exe, '--run', path, k, 6, 'circular', cells << step, a, z,
               previous['seed'], '--work-limit', d]
        r, = run(cmd, cpu)
        if any(previous[t] != r[t] for t in CHECK):
            raise ValueError(f'changed synthetic output {d} {i} {step}')
        records.append(r)
        if r['success']:
            break
    return dict(kind='synthetic', d=d, trial=i, input_sha256=info['sha256'], attempts=records)


def snapshot(paths, spec, cpu, exe, prep):
    h, old, new = spec
    records = []
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)/'keys.bin'
        meta = json.loads(subprocess.check_output(['taskset','-c',str(cpu),prep,paths[new],paths[old],p]))
        for line in (FINAL/'routes'/f'{h}-{old}.jsonl').read_text().splitlines():
            archived = json.loads(line)
            if archived['method'] != 'xyz':
                continue
            size = archived['bound']
            known = size if archived['policy']=='known' else None
            r = trial({'xyz': exe}, PROFILES, p, meta, 'xyz', archived['seed'],
                      archived['repetition'], cpu, size, LIMIT, known_upper=known)
            if r['wire_bytes'] != archived['wire_bytes'] or len(r['attempts']) != len(archived['attempts']):
                raise ValueError(f'changed retries for {old} {h}')
            for before, after in zip(archived['attempts'],r['attempts']):
                if any(before[t] != after[t] for t in CHECK):
                    raise ValueError(f'changed snapshot output {old} {h}')
            records.append(dict(kind='snapshot', hours=h, old=old, new=new,
                                policy=archived['policy'], bound=size, **meta, **r))
    return records


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--data-root',type=Path,default=ROOT/'results/inputs')
    p.add_argument('--workers',type=int,default=4)
    args=p.parse_args()
    cpus=physical(args.workers)
    exe, gen = build('xyz'), build('dataset')
    paths={}
    for f in json.loads((REV/'snapshots.json').read_text())['files']:
        path=(CACHE/f['file']).with_suffix('.keys')
        if sha(path)!=f['keys_sha256']: raise ValueError('wrong snapshot')
        paths[f['file']]=path
    prep=ROOT/'results/build/second-prefix-pair'
    subprocess.run(['g++','-O3','-DNDEBUG','-std=gnu++17',str(REV/'prefix_pair.cpp'),
                    '-lcrypto','-o',str(prep)],check=True)
    out=args.out
    out.mkdir(parents=True,exist_ok=False)
    inputs=json.loads((ROOT/'scripts/final/inputs.json').read_text())
    save(out/'protocol.json',dict(executable=sha(exe),prep=sha(prep),cpus=cpus,script=sha(Path(__file__)),
         helper=sha(REV/'routeviews.py'),inputs=sha(ROOT/'scripts/final/inputs.json'),
         policy='known synthetic or full-prefix bound d, estimated snapshots use M*ell'))
    jobs=[('snapshot',s) for s in pairs()] + [('synthetic',j) for j in inputs.items()]
    def worker(cpu,part):
        for kind,spec in part:
            if kind=='snapshot':
                rows=snapshot(paths,spec,cpu,exe,prep)
                name=f'{spec[0]}-{spec[1]}'
            else:
                row=synthetic(args.data_root,*spec,cpu,exe,gen)
                rows=[row]
                name=f"{row['d']}-{row['trial']}"
            with (out/(name+'.jsonl')).open('x') as f:
                for r in rows:print(json.dumps(r),file=f)
    with ThreadPoolExecutor(len(cpus)) as pool:
        tasks=[pool.submit(worker,cpu,jobs[i::len(cpus)]) for i,cpu in enumerate(cpus)]
        for task in tasks:task.result()
    print('Replayed',len(inputs),'synthetic pairs and',len(list(pairs())),'windows.')

if __name__=='__main__': main()
