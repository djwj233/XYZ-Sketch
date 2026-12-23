"""Negative controls for the same checks used before generating the tables."""
import itertools, unittest
from collections import Counter
from summary import BASE, PROFILES, METHODS, read, verify, plan, metrics, decoder, update

class ProtocolTests(unittest.TestCase):
    def setUp(self):
        r=read(BASE/'fresh/100000-1.json')
        self.seq=r['runs']['xyz']
        self.args=(r['cpu'],'xyz',self.seq[0]['seed'],*PROFILES[100000]['xyz'][:2],100000,100000)
        verify(self.seq,*self.args)

    def test_balanced(self):
        for kind in ('fresh','archive','serial'):
            tasks=plan(kind)
            for d in {t[0] for t in tasks}:
                counts=Counter(tuple(order) for size,i,order in tasks if size==d)
                self.assertEqual(counts,Counter({o:5 for o in itertools.permutations(METHODS)}))

    def test_accounting(self):
        a,b=self.seq
        m=metrics(self.seq)
        self.assertEqual(m['total_bytes'],414000+828000+1)
        self.assertAlmostEqual(m['total_ms'],update(a)+decoder(a)+update(b)+decoder(b))
        self.assertAlmostEqual(m['with_setup_ms']-m['total_ms'],1000*(a['setup']+b['setup']))
        self.assertAlmostEqual(m['update_ns'],1e9*(a['update_alice']+a['update_bob'])/20000000)

    def test_missing_retry(self):
        with self.assertRaises(ValueError):verify(self.seq[:1],*self.args)

    def test_missing_failure(self):
        with self.assertRaises(ValueError):verify(self.seq[1:],*self.args)

    def test_changed_method_or_timing(self):
        for name,new in (('peel',0),('algorithm','iblt_sc'),('seed',17),('affinity','invalid'),
                         ('stop','items'),('items',100001),('steps',250000),('failure','success'),
                         ('payload_bits',8),('resource',17999),('setup',-1)):
            with self.subTest(field=name):
                with self.assertRaises(ValueError):
                    verify([dict(self.seq[0],**{name:new}),self.seq[1]],*self.args)

if __name__=='__main__':unittest.main()
