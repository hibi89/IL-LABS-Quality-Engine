from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from quality_engine.allocation import dynamic
from quality_engine.experience import remember,select,transition,save,load,transfer_window


class Experience(TestCase):
    rows = [dict.fromkeys(['sensitive'+str(i) for i in range(6)],False) for _ in range(3)]

    @staticmethod
    def callback(i,x):
        return {'private':'secret'}

    def setUp(self):
        self.out = dynamic(self.callback,self.rows,3,budget=48)
        self.d = self.out['designs']
        self.r = remember('sourceFamily','revisionA',2,self.d,self.out['trace'],self.out['costs'])

    def test_isolation(self):
        self.assertFalse(select([self.r],'sourceFamily',3,self.d)['sources'])
        self.assertFalse(select([self.r],'other',1,self.d)['sources'])
        self.assertFalse(select([self.r],'other',100,self.d)['sources'])
        info = select([self.r],'other',6,self.d)
        self.assertEqual(info['sources'][0]['decay'],.5)
        out = transfer_window(self.callback,self.rows,[self.r],'sourceFamily',8,count=3,budget=48)
        self.assertFalse(out.pop('transfer')['sources'])
        self.assertEqual(out,self.out)

    def test_negative(self):
        bad = transition(self.r,'compare',-.1)
        self.assertFalse(select([bad],'other',2,self.d)['bias'])
        with self.assertRaises(ValueError):
            transition(bad,'restore',-.1)
        ok = transition(transition(bad,'discard',0),'restore',.01)
        self.assertTrue(select([ok],'other',3,self.d)['sources'])
        self.assertEqual(self.r['events'],[])

    def test_storage(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'snapshot.json'
            save(path,[self.r])
            self.assertEqual(load(path),[self.r])
            for text in ('sensitive','secret','private','sourceFamily','revisionA'):
                self.assertNotIn(text,path.read_text())
            with self.assertRaises(FileExistsError):
                save(path,[self.r])
            path.write_text(path.read_text().replace('"generation": 2','"generation": 3'))
            with self.assertRaises(ValueError):
                load(path)
            with self.assertRaises(ValueError):
                save(path,[dict(self.r,extra='leak')])

    def test_diverse_observations(self):
        runs = self.out['trace']
        values = [('private-signal',m%2) for j,m,*_ in runs]
        r = remember('src','build',0,self.d,runs,self.out['costs'],summaries=values)
        self.assertEqual(r['version'],2)
        self.assertNotIn('private-signal',str(r))
        info = select([r],'other',1,self.d)
        self.assertTrue(any(info['bias'].values()))
        self.assertFalse(select([r],'src',1,self.d)['sources'])
        with self.assertRaises(ValueError):
            remember('src','build',0,self.d,runs,self.out['costs'],summaries=[])
        with self.assertRaises(ValueError):
            select([r,dict(r,generation=2),r],'other',3,self.d)
