"""Replay all archived responses through the runner, with no input regeneration."""
import argparse
import contextlib
from io import StringIO
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import run_measurements as runner
import sharp


def replay(n):
    saved={}
    results=iter(sharp.load(sharp.ROOT/'results/sharp/raw.json'))
    def execute(*args):
        return dict(returncode=0,stdout=json.dumps(next(results)['result']),failure=None)
    def save(path,obj):
        if path.name in ['summary.json','validation.json']:
            saved[path.name]=obj
    with tempfile.TemporaryDirectory() as tmp, patch.object(runner,'build',lambda name:name), \
        patch.object(runner,'dataset',lambda k,*args:k), patch.object(runner,'execute',execute), \
        patch.object(runner,'save',save), contextlib.redirect_stdout(StringIO()):
        args=argparse.Namespace(d=None,method=None,kind=None,limit=n,dry_run=False,smoke=False,
            cpu=min(os.sched_getaffinity(0)),data_root='',workers=1)
        runner.run('optimized-sharp',args,Path(tmp))
    return saved['summary.json'],saved['validation.json']


class SharpTests(unittest.TestCase):
    def test_boundary(self):
        groups,validation=replay(101)
        self.assertEqual(validation['threshold_groups'],2)
        self.assertEqual(sorted(g['trials'] for g in groups),[1,100])
        self.assertEqual(len({g['M'] for g in groups}),2)

    def test_coverage(self):
        groups,v=replay(None)
        self.assertEqual((v['validation_failures'],v['jobs'],len(groups)),(0,11700,117))
        ref={sharp.fields(r):r for r in sharp.load(sharp.ROOT/'results/sharp/summary.json')}
        self.assertEqual(sum(not g['successes'] for g in groups),29)
        for g in groups:
            r=ref[sharp.fields(g)]
            for k in ('trials','successes','total_payload_bits','failure_counts'):
                self.assertEqual(g[k],r[k])
            for k in ('success_rate','ci_low','ci_high','R_w30'):
                self.assertAlmostEqual(g[k],r[k])

    def test_invalid(self):
        jobs=list(map(json.loads,(sharp.ROOT/'scripts/jobs/optimized-sharp.jsonl').read_text().splitlines()[:101]))
        rows=[dict(**sharp.config(j),config_id=sharp.identity(sharp.config(j)),trial=j['trial'],job=j['id'],**j['expected']) for j in jobs]
        groups=[dict(**sharp.summarize(rr),config_id=rr[0]['config_id'],observations=len(rr)) for rr in (rows[:100],rows[100:])]
        sharp.validate(jobs,rows,groups)
        for changed in (rows[:-1],rows+[rows[-1]],rows[:1]+rows[:1]+rows[2:],
                        [dict(rows[0],payload_bits=0)]+rows[1:]):
            with self.assertRaises(ValueError): sharp.validate(jobs,changed,groups)
        for changed in (groups[:1],groups+groups[:1],[dict(groups[0],successes=99),groups[1]]):
            with self.assertRaises(ValueError): sharp.validate(jobs,rows,changed)
        with self.assertRaises(ValueError): sharp.validate(jobs,rows,groups,complete=True)

if __name__=='__main__': unittest.main()
