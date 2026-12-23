"""End-to-end legal and illegal nonzero 30-bit keys through the dataset readers and decoders."""
import argparse
import csv
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile
from timing import ROOT, build, parse

METHODS=('xyz','external_iblt','iblt_sc','iblt_sc_queue')
CASES=('alice','bob','common')
VALUES=(0,1,998244352,998244353,998244354,(1<<30)-1,1<<30)

def dataset(path,x,case):
    a=[2,3,x if case!='bob' else 7]
    b=[2,3,x if case!='alice' else 7]
    arrays=[a,b,sorted(set(a)-set(b)),sorted(set(b)-set(a))]
    size=sum(map(len,arrays[2:]))
    data=[b''.join(struct.pack('>I',v) for v in arr) for arr in arrays]
    hashes=[hashlib.sha256(blob).digest() for blob in data]
    header=struct.pack('>4sIII7Q',b'F2DS',1,1,size,*map(len,arrays),1,2,3)
    path.write_bytes(header+b''.join(hashes+data))
    return size,hashes[2].hex(),hashes[3].hex()

def validate(records):
    seen=set()
    for row in records:
        case,x,method=row['case'],int(row['key']),row['method']
        key=(case,x,method)
        if key in seen: raise ValueError('duplicate boundary observation')
        seen.add(key)
        ok=0<x<1<<30
        if row['status']!=('success' if ok else 'rejected'):
            raise ValueError('incorrect key validation')
        if row['matched']!=('1' if ok else ''):
            raise ValueError('wrong directed output')
    if seen!={(c,x,m) for c in CASES for x in VALUES for m in METHODS}:
        raise ValueError('missing boundary case')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path)
    a=parser.parse_args()
    xyz=build('xyz')
    iblt=build('iblt-compact-only')
    records=[]
    with tempfile.TemporaryDirectory() as folder:
        p=Path(folder)/'boundary.bin'
        for case in CASES:
            for x in VALUES:
                d,ah,bh=dataset(p,x,case)
                for method in METHODS:
                    if method=='xyz':
                        cmd=[xyz,'--run',p,2,6,'circular',23,0.7243668166820519,1,223,'--work-limit',d]
                    elif method=='external_iblt':
                        cmd=[iblt,p,method,94,4,0,223,1,0]
                    else:
                        cmd=[iblt,p,'iblt_sc',172,4,1,223,1,0,'queue' if method.endswith('queue') else 'scan']
                    r=subprocess.run(list(map(str,cmd)),text=True,capture_output=True,timeout=10)
                    if r.returncode:
                        if 'invalid nonzero 30-bit key' not in r.stderr or r.stdout:
                            raise ValueError((case,x,method,r.stderr))
                        status,matched='rejected',''
                    else:
                        row,=parse(r.stdout)
                        status=row['failure']
                        matched=str(int(row['alice_hash']==ah and row['bob_hash']==bh))
                    records.append(dict(case=case,key=x,method=method,status=status,matched=matched))
    validate(records)
    if a.out:
        with a.out.open('x') as f:
            w=csv.DictWriter(f,records[0])
            w.writeheader()
            w.writerows(records)
    print('Passed',len(records),'key-domain cases')
if __name__=='__main__':
    main()
