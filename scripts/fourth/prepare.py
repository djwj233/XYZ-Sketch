"""Cache and verify the original full inputs before starting any measurements."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from campaign import ORIGINAL,read,resolve,build

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-root',type=Path,required=True)
    p.add_argument('--workers',type=int,default=12)
    a=p.parse_args()
    generator=build('dataset')
    def prepare(item):
        path,info=item
        return resolve(a.data_root,path,info,generator)
    with ThreadPoolExecutor(a.workers) as pool:
        print('Checked',len(list(pool.map(prepare,read(ORIGINAL).items()))),'original inputs')
