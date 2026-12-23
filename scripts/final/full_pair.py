"""Paired recovery validation, run from the 0a963d6 revision package root, not a latency benchmark."""
import concurrent.futures, hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path
from collections import Counter
ROOT=Path.cwd()
sys.path.insert(0, str(ROOT/'scripts'))
from run_measurements import parse

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def invoke(cpu, args):
    return subprocess.run(['taskset','-c',str(cpu), *map(str,args)],timeout=240,
                          text=True,capture_output=True,check=True).stdout

def seed(i,role):
    s='sigmetrics-223/post-audit/full-paired-v1/300/'+str(i)+'/'+role
    return int.from_bytes(hashlib.sha256(s.encode('utf-8')).digest()[:8],'big')

def trial(i):
    cpu=cpus[i%len(cpus)]
    seeds=[seed(i,k) for k in ['identity','alice_order','bob_order','decoder']]
    with tempfile.TemporaryDirectory() as t:
        full,diff=Path(t)/'full.bin',Path(t)/'difference.bin'
        meta=json.loads(invoke(cpu,[gen,'--equivalence',full,diff,300,10000000,*seeds[:3],'figure2-equivalence-v1']))
        assert meta['full_set_size']==10000000 and meta['d']==300 and full.stat().st_size==80001400
        rec=dict(trial=i,full_sha256=sha(full),seeds=seeds,**meta)
        for m in [64,65]:
            results=[]
            for path in [full,diff]:
                r,=parse(invoke(cpu,[exe,'--run',path,2,6,'circular',m,a,2,seeds[-1]]))
                assert r['payload_bits']==m*184 and r['failure'] in ['success','decode_failed','wrong_output']
                if r['success']:
                    assert (r['alice_hash'],r['bob_hash'])==(meta['alice_only_sha256'],meta['bob_only_sha256'])
                results.append({k:r[k] for k in ['success','failure','alice_hash','bob_hash','residual_hash','payload_bits','payload_sha256']})
            rec[str(m)]=dict(full=results[0],difference=results[1],equal=all(results[0][k]==results[1][k] for k in ['success','failure','alice_hash','bob_hash','residual_hash']))
        return rec

if __name__=='__main__':
    dst=Path(sys.argv[1])
    dst.mkdir(exist_ok=True,parents=True)
    cpus=sorted(os.sched_getaffinity(0))[:14]
    gen=ROOT/'results/build/dataset-portable-v1'
    exe=ROOT/'results/build/xyz-rev10'
    a='0.7243668166820519'
    protocol=dict(N=10000000,d=300,k=2,ell=6,placement='circular',M=[64,65],z=2,a=a,
                  trials=100,cpus=cpus,source=sha(Path(__file__)),generator=sha(gen),xyz=sha(exe),
                  purpose='fixed-size paired full recovery check, no performance inference')
    assert protocol['xyz']==json.load(open('results/revision/main/protocol.json'))['executables']['revised']
    with open(dst/'protocol.json','x') as f:json.dump(protocol,f,indent=2)
    with (dst/'raw.jsonl').open('x') as f, concurrent.futures.ThreadPoolExecutor(len(cpus)) as pool:
        for i,r in enumerate(pool.map(trial,range(100))):
            print(json.dumps(r),file=f,flush=True)
            if i%10==9:print(i+1,flush=True)
