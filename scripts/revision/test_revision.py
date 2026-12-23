"""Offline checks for prefix handling, calibration and archived experiment joins."""
import json
import struct
import unittest

from ablation import choose, wilson, ROOT
from routeviews import config, profiles
from snapshots import keys, pairs, HEADER


def record(length, bits, count=1):
    n = (length + 7) // 8
    packed = (bits << (8*n - length)).to_bytes(n, 'big')
    body = struct.pack('>IB', 1, length) + packed + struct.pack('>H', count)
    body += struct.pack('>HIH', 0, 1, 0) * count
    return HEADER.pack(0, 13, 2, len(body)) + body


class RevisionTests(unittest.TestCase):
    def test_prefix_length_and_boundaries(self):
        data = b''.join(record(i, (1<<i)-1) for i in range(33))
        self.assertEqual(list(keys(data)), [(1<<(i+1))-1 for i in range(33)])
        self.assertEqual(list(keys(record(28,0)+record(29,0))), [1<<28,1<<29])
        self.assertEqual(list(keys(record(12,0,0))), [])
        self.assertEqual(len(set(keys(record(8,0)*2))), 1)

    def test_malformed_records(self):
        with self.assertRaises(ValueError):
            list(keys(record(33,0)))
        with self.assertRaises(ValueError):
            list(keys(record(8,1)[:-1]))

    def test_calibration(self):
        self.assertLess(wilson(95,100)[0], .9)
        self.assertGreater(wilson(96,100)[0], .9)
        rows = choose()
        self.assertEqual(len(rows),6)
        for r in rows:
            self.assertGreaterEqual(wilson(r['successes'],r['trials'])[0],.9)

    def test_intervals_and_sizing(self):
        self.assertEqual(len(set(pairs())),25)
        self.assertEqual(len({v for _,a,b in pairs() for v in (a,b)}),26)
        table=profiles()
        for method in ('xyz','external_iblt','iblt_sc'):
            base=config(table,374,method,0)
            self.assertEqual(base['base'],300)
            self.assertEqual(config(table,374,method,1)['resource'],2*base['resource'])

    def test_directed_recovery_and_bytes(self):
        path=ROOT/'results/revision/routeviews/raw.jsonl'
        rows=list(map(json.loads,path.read_text().splitlines()))
        self.assertEqual(len(rows),225)
        for r in rows:
            self.assertTrue(r['success'] and r['first_success'])
            self.assertEqual(r['d'],r['added']+r['removed'])
            self.assertEqual(r['wire_bytes'],r['tail_bytes']+r['attempts'][0]['payload_bits']//8)


if __name__=='__main__':
    unittest.main()
