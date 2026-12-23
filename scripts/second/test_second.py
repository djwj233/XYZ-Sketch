import unittest
from collections import Counter
from summary import balanced_order, validate_work


class SecondTests(unittest.TestCase):
    def test_orders(self):
        for n in (3,12):
            orders=[balanced_order(range(n),i,223) for i in range(100)]
            self.assertTrue(all(sorted(o)==list(range(n)) for o in orders))
            for j in range(n):
                counts=Counter(o[j] for o in orders)
                self.assertEqual(len(counts),n)
                self.assertLessEqual(max(counts.values())-min(counts.values()),1)

    def test_bad_work(self):
        w=dict(steps=17,step_limit=17,items=7,item_limit=7,stop='none')
        validate_work(dict(work=w,success=True),3,2,7,7)
        for key,value in [('steps',18),('items',8),('item_limit',8),('step_limit',16),('stop','items')]:
            with self.assertRaises(ValueError):
                validate_work(dict(work={**w,key:value},success=True),3,2,7,7)

    def test_guess_is_not_item_limit(self):
        w=dict(steps=230,step_limit=2964,items=1012,item_limit=1368,stop='none')
        validate_work(dict(work=w,success=True),228,2,228*6,1012)
        with self.assertRaises(ValueError):
            validate_work(dict(work=w,success=True),228,2,1000,1012)

if __name__=='__main__': unittest.main()
