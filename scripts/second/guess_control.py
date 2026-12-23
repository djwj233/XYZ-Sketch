"""Check the final successful payload of each window exceeding the doubled guess."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path
from replay import ROOT, REV, CACHE, build, run, physical, sha


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay',type=Path,default=ROOT/'results/second/replay')
    parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args()
    exe=build('xyz')
    cpu=physical(1)[0]
    paths={}
    for f in json.loads((REV/'snapshots.json').read_text())['files']:
        p=(CACHE/f['file']).with_suffix('.keys')
        if sha(p)!=f['keys_sha256']: raise ValueError('snapshot checksum')
        paths[f['file']]=p
    with tempfile.TemporaryDirectory() as tmp, args.out.open('x') as output:
        prep=Path(tmp)/'pair'
        data=Path(tmp)/'input.bin'
        subprocess.run(['g++','-O3','-DNDEBUG','-std=gnu++17',str(REV/'prefix_pair.cpp'),
                        '-lcrypto','-o',str(prep)],check=True)
        for source in sorted(args.replay.glob('*-rib.*.jsonl')):
            r,=[x for x in map(json.loads,source.read_text().splitlines())
                if x['policy']=='fixed500' and x['repetition']==0]
            ref=r['attempts'][-1]
            cap=500 << (len(r['attempts'])-1)
            if r['short_d']<=cap: continue
            c=ref['config']
            subprocess.run([prep,paths[r['new']],paths[r['old']],data],check=True,stdout=subprocess.PIPE)
            other,=run([exe,'--run',data,c['k'],6,'circular',c['resource'],c['a'],c['z'],
                        r['seed'],'--work-limit',cap],cpu)
            if any(ref[k]!=other[k] for k in ('payload_sha256','residual_hash','payload_bits')) or \
                    other['work']['stop']!='items' or other['success']:
                raise ValueError('counterfactual must reject the same message at the item check')
            print(json.dumps(dict(old=r['old'],hours=r['hours'],executable=sha(exe),**other)),file=output)


if __name__=='__main__': main()
