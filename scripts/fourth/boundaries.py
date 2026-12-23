"""End-to-end key checks with the three methods in the common driver."""
import subprocess,sys,tempfile
from pathlib import Path
from campaign import ROOT,METHODS,PROFILES,build,parse
sys.path.insert(0,str(ROOT/'scripts/third'))
from boundary import dataset,CASES,VALUES

if __name__=='__main__':
    exe=build('matched')
    n=0
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'input.bin'
        for case in CASES:
            for x in VALUES:
                d,a,b=dataset(path,x,case)
                for m in METHODS:
                    cmd=[exe,path,m,*PROFILES[100][m],223,d]
                    proc=subprocess.run(list(map(str,cmd)),capture_output=True,text=True,timeout=10)
                    if 0<x<1<<30:
                        proc.check_returncode()
                        row,=parse(proc.stdout)
                        if not row['success'] or (a,b)!=(row['alice_hash'],row['bob_hash']):
                            raise ValueError((case,x,m))
                    elif not proc.returncode or 'invalid nonzero 30-bit key' not in proc.stderr:
                        raise ValueError(('accepted',case,x,m))
                    n+=1
    print('Passed',n,'matched boundary checks')
