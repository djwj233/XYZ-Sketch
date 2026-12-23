import tempfile,unittest,sys
from pathlib import Path
from data import ROOT
sys.path.insert(0,str(ROOT/'scripts/third'))
from resume_sweep import resume,encode,XYZ_FIELDS

class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        self.out=self.path/'sweep.csv'
        self.part=self.path/'resume.part'
        self.header=encode([XYZ_FIELDS])
        self.grid={10000:1,100000:1}
        self.data=self.header+b''.join(encode(self.runblock((d,i))) for d in self.grid for i in range(0,3000,20))
    def runblock(self,job):
        return [[*job,1,2,'circular',0,'success',23,1,1,'none']]
    def check_resume(self,old,partial=None):
        self.out.write_bytes(old)
        if partial is not None:self.part.write_bytes(partial)
        resume(self.path,self.data,self.grid,2,self.runblock)
        self.assertEqual(self.out.read_bytes(),self.data)
    def test_empty(self):self.check_resume(b'')
    def test_torn_header(self):self.check_resume(self.header[:3])
    def test_header(self):self.check_resume(self.header)
    def test_torn_first(self):self.check_resume(self.data[:len(self.header)+10])
    def test_torn_last(self):self.check_resume(self.data[:-1])
    def test_valid_longer(self):self.check_resume(self.header,self.data[:-10])
    def test_complete(self):self.check_resume(self.data)
    def test_complete_temp(self):self.check_resume(self.header,self.data)
    def test_bad_temp(self):
        prev=self.data[:-620]
        bad=self.data[:-300]+b'X'
        with self.assertRaises(ValueError):self.check_resume(prev,bad)
        self.assertEqual(self.out.read_bytes(),prev)
        self.assertEqual(self.part.read_bytes(),bad)
    def test_bad_replay(self):
        prev=self.data[:-620]
        self.out.write_bytes(prev)
        with self.assertRaises(ValueError):
            resume(self.path,self.data,self.grid,1,lambda job:[[1,2,3]])
        self.assertEqual(self.out.read_bytes(),prev)
if __name__=='__main__':unittest.main()
