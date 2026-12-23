import unittest
from collections import Counter
from summary import BASE, cost, index, pair, rows
from boundary import validate
from replay import sweep_grid
from timing import plan

class ThirdTests(unittest.TestCase):
    def test_counterbalance(self):
        blocks=list(plan())
        self.assertEqual(sorted(i for i,_ in blocks), list(range(35,65)))
        counts=Counter(order for _,order in blocks)
        self.assertEqual(len(counts),6)
        self.assertEqual(set(counts.values()),{5})

    def test_key_domain(self):
        data=rows(BASE/'boundary.csv')
        validate(data)
        bad=next(r for r in data if r['key']=='998244353' and r['method']=='iblt_sc')
        bad['status']='rejected'
        with self.assertRaises(ValueError): validate(data)

    def test_missing_and_duplicate(self):
        data=rows(BASE/'boundary.csv')
        with self.assertRaises(ValueError): validate(data[:-1])
        with self.assertRaises(ValueError): index([1,1],lambda x:x)

    def test_separate_budgets(self):
        cfg=sweep_grid(100000)
        self.assertEqual(cfg['circular'][3],17968)
        self.assertEqual(cfg['ell6'][3],18000)
        self.assertEqual(cost(18000,6),414000)
        self.assertEqual(cost(13600,8),416500)
        self.assertEqual(cost(1,8),31)
        self.assertEqual(cost(2,8),62)
        self.assertEqual(cost(8,8),245)

    def test_resampling(self):
        for discrete in [True,False]:
            self.assertEqual(tuple(pair([1,2,3],[2,4,6],discrete)),(.5,.5,.5))
        with self.assertRaises(ValueError): pair([1],[1,2])

if __name__=='__main__':unittest.main()
