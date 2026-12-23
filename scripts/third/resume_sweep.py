"""Resume a verified prefix. Never replace sweep.csv with incomplete data."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import csv
import io
import json
import os
from pathlib import Path
import tempfile
from replay import ROOT, XYZ_FIELDS, read, sha, sweep_grid, keys, trials

def atomic(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp=Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            temp.unlink()
            raise
    try:
        os.replace(temp,path)
    finally:
        if temp.exists():temp.unlink()

def encode(rows):
    buffer=io.StringIO(newline='')
    csv.writer(buffer).writerows(rows)
    return buffer.getvalue().encode()

def checkpoint(target,part,ref):
    header=encode([XYZ_FIELDS])
    if not ref.startswith(header) or not ref.endswith(b'\n'):
        raise ValueError('malformed reference')
    valid=[]
    for path in (target,part):
        data=path.read_bytes() if path.exists() else b''
        if not ref.startswith(data):
            raise ValueError(f'inconsistent prefix in {path.name}, progress left untouched')
        valid.append(data)
    prev=max(valid,key=len)
    if prev==ref:return prev,None
    # Keep only complete rows. Replay the last started block, including the
    # first block for an empty file, a short header, or a partial first row.
    complete=prev[:prev.rfind(b'\n')+1].splitlines(keepends=True)
    if len(complete)<2:return header,(10000,0)
    d,i=map(int,complete[-1].split(b',')[:2])
    start=d,(i//20)*20
    while len(complete)>1 and tuple(map(int,complete[-1].split(b',')[:2]))>=start:
        complete.pop()
    return b''.join(complete),start

def resume(folder,ref,grid,workers,run):
    target=folder/'sweep.csv'
    partial=folder/'resume.part'
    prefix,start=checkpoint(target,partial,ref)
    if start is None:
        if not target.exists() or target.read_bytes()!=ref:atomic(target,ref)
        return
    jobs=[(size,j) for size in sorted(grid) for j in range(0,3000,20) if (size,j)>=start]
    print('Resume from',start,len(jobs),'blocks',flush=True)
    # Preserve the original file even if the worker fails, and keep the longest
    # verified checkpoint until the replay has caught up with it.
    done=bytearray(prefix)
    protected=max((f.stat().st_size if f.exists() else 0 for f in (target,partial)))
    with ThreadPoolExecutor(workers) as pool:
        for group in pool.map(run,jobs):
            block=encode(group)
            if not block or not ref.startswith(block,len(done)):
                raise ValueError('divergent block, original sweep left untouched')
            done.extend(block)
            if len(done)>=protected:atomic(partial,done)
    if done!=ref:raise ValueError('incomplete replay')
    atomic(target,done)
    if partial.exists():partial.unlink()
    record=dict(d=start[0],trial=start[1],script=sha(Path(__file__)))
    atomic(folder/'resume.json',json.dumps(record,indent=2).encode())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    folder=p.parse_args().folder
    meta=read(folder/'protocol.json')
    exe=ROOT/'results/build/retry-check'
    grid={d:sweep_grid(d) for d in (10000,100000)}
    if (sha(exe)!=meta['executables']['retry-check'] or sha(ROOT/'scripts/third/replay.py')!=meta['script']
        or any(meta['grid'][str(d)]!={k:list(v) for k,v in grid[d].items()} for d in grid)):
        raise ValueError('cannot mix different drivers, profiles or binaries')
    def sweep(job):
        size,offset=job
        data=[(name,*v) for name,v in grid[size].items()]+[('END',)]
        data.extend((j,*keys(size,j)) for j in range(offset,offset+20))
        return trials(exe,[size],data)
    resume(folder,(ROOT/'results/third/audit/sweep.csv').read_bytes(),grid,meta['workers'],sweep)

if __name__=='__main__':main()
