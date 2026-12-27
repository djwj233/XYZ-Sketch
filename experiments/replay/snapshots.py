"""Extract sets of canonical IPv4 prefix keys from RouteViews TABLE_DUMP_V2."""
import argparse
import bz2
from concurrent.futures import ProcessPoolExecutor
import datetime as dt
import hashlib
import json
from pathlib import Path
import struct
import urllib.request
from array import array
import sys

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT/'results/inputs/revision/telxatl'
BASE = 'https://archive.routeviews.org/route-views.telxatl/bgpdata/2025.01/RIBS/'
INTERVALS = [2,6,12,24,168]
STARTS = [dt.datetime(2025,1,i) for i in range(1,6)]
FORMAT = 'rib.%Y%m%d.%H%M.bz2'
HEADER = struct.Struct('>IHHI')


def pairs():
    for t in STARTS:
        for h in INTERVALS:
            yield h, t.strftime(FORMAT), (t+dt.timedelta(hours=h)).strftime(FORMAT)


def keys(data):
    """Use the binary trie node index including the leading one. Ignore AS paths."""
    pos = 0
    while pos < len(data):
        _, record, subtype, size = HEADER.unpack_from(data, pos)
        pos += HEADER.size
        end = pos+size
        if end>len(data) or record!=13 or subtype not in (1,2,4,8,10):
            raise ValueError('unexpected or truncated MRT record')
        if subtype in (2,8):
            if size < 7:
                raise ValueError('missing IPv4 unicast RIB header')
            length = data[pos+4]
            n = (length+7)//8
            if length>32 or 7+n>size:
                raise ValueError('invalid prefix')
            count = int.from_bytes(data[pos+5+n:pos+7+n], 'big')
            if count:
                bits = int.from_bytes(data[pos+5:pos+5+n], 'big') >> (8*n-length)
                yield (1<<length) | bits
        pos = end


def encode(values, fmt='I'):
    a = array(fmt, values)
    if sys.byteorder == 'little':
        a.byteswap()
    return a.tobytes()


def extract(file):
    path = CACHE/file
    if not path.exists():
        with urllib.request.urlopen(BASE+file,timeout=180) as src:
            data = src.read()
        record = next(x for x in json.loads(Path(__file__).with_name('snapshots.json').read_text())['files'] if x['file']==file)
        if hashlib.sha256(data).hexdigest()!=record['sha256']:
            raise ValueError('RIB digest mismatch')
        with path.open('xb') as fp:
            fp.write(data)
    data = path.read_bytes()
    unique = set(keys(bz2.decompress(data)))
    if not unique:
        raise ValueError('empty RIB')
    blob = encode(sorted(unique),'Q')
    path.with_suffix('.keys').write_bytes(blob)
    row = dict(file=file,sha256=hashlib.sha256(data).hexdigest(),count=len(unique),
               long_count=sum(x>=1<<29 for x in unique),keys_sha256=hashlib.sha256(blob).hexdigest())
    print(file,row['count'],row['long_count'],flush=True)
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workers',type=int,default=2)
    args = p.parse_args()
    CACHE.mkdir(parents=True,exist_ok=True)
    names = sorted({name for _,x,y in pairs() for name in (x,y)})
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(extract,names))
    manifest = {'base':BASE,'files':rows}
    pinned = Path(__file__).with_name('snapshots.json')
    if pinned.exists() and json.loads(pinned.read_text())!=manifest:
        raise RuntimeError('snapshot identity differs from pinned data')
    (CACHE/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')


if __name__=='__main__':
    main()
