"""Regression tests for failure accounting and the experiment cohorts."""
import unittest
from aggregate import (FINAL, PLAN, PROFILES, draws, interval, load, proportion,
                       timed, validate_sequence, estimate, trace)


class FinalTests(unittest.TestCase):
    def test_paired_bootstrap(self):
        r=interval([10,50,30],'ratio',draws(3),[1,5,3])
        for v in r.values(): self.assertAlmostEqual(v,10.)

    def test_decode_failure(self):
        rows=[load(FINAL/'full'/f'300-{i}.json')['rows']['xyz'] for i in PLAN['trial_ids']]
        seq=next(x for x in rows if len(x)==2)
        cpu=int(seq[0]['affinity'])
        validate_sequence(seq,cpu,2)
        for invalid in (seq[:1],seq[::-1],seq+seq[1:],[dict(seq[0],failure='wrong_output'),seq[1]]):
            with self.assertRaises(ValueError): validate_sequence(invalid,cpu,2)
        stats=timed([r[0] for r in rows],300)
        self.assertEqual((stats['successes'],stats['trials']),(28,30))
        self.assertAlmostEqual(stats['decode_ms'],(28*stats['success_decode_ms']+2*stats['failure_decode_ms'])/30)

    def test_success_vs_evidence(self):
        stats=proportion(['success']*90+['decode_failed']*9+['wrong_output'])
        self.assertTrue(stats['observed_target'])
        self.assertFalse(stats['lower_meets_target'])
        self.assertEqual(stats['wrong'],1)

    def test_fixed_budget_is_independent_of_d(self):
        for d in (1,20,99,300,11223): self.assertEqual(estimate('fixed500',d),500)

    def test_paired_checksum(self):
        for i in PLAN['trial_ids']:
            rows=load(FINAL/'full'/f'100000-{i}.json')['rows']
            self.assertEqual(trace(rows['repeated']),trace(rows['external_iblt']))

if __name__=='__main__': unittest.main()
