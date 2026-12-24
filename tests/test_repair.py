from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from quality_engine.repair import boundaries,validate_suite,verify


class Repair(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name)/'trusted.py'
        self.original = 'def f(값): return 값 < 3  # boundary\n'.encode()
        self.source.write_bytes(self.original)
        self.change = next(boundaries(self.original.decode()))['source'].encode()
        self.cases = [dict(id=f'c{i}',role=role,input=x,expect=y) for i,(role,x,y) in enumerate(
            [('trigger',3,True),('invariant',4,False),('regression',1,True)])]

    @staticmethod
    def runner(path,x):
        # Only this fixed, synthetic test fixture is executable.
        env = {}
        exec(compile(path.read_bytes(),'<fixture>','exec'),env)
        return env['f'](x)

    def check_candidate(self,**kwargs):
        opts = dict(source=self.source,candidate=self.change,cases=self.cases,
                    runner=self.runner,budget=12,source_sha=sha256(self.original).hexdigest(),
                    suite_id=validate_suite(self.cases))
        return verify(**(opts|kwargs))

    def test_candidate(self):
        result = self.check_candidate()
        self.assertEqual(result['status'],'VERIFIED_CANDIDATE')
        self.assertEqual(result['calls'],12)
        self.assertEqual(self.source.read_bytes(),self.original)
        self.assertFalse(result['merged'])
        self.assertIn(b'# boundary',self.change)

    def test_regression_and_weakening(self):
        result = self.check_candidate(candidate=b'def f(x):return True')
        self.assertEqual(result['status'],'HOLD')
        self.assertEqual(result['observations'][1][1]['status'],'FAIL')
        with self.assertRaises(ValueError):
            self.check_candidate(suite_id='other')
        with self.assertRaises(ValueError):
            self.check_candidate(cases=self.cases[:2])
        with self.assertRaises(ValueError):
            self.check_candidate(budget=11)

    def test_integrity(self):
        def overwrite(path,x):
            path.write_text('changed')
        result = self.check_candidate(runner=overwrite)
        self.assertEqual(result['status'],'HOLD')
        self.assertFalse(result['integrity'])
        self.assertTrue(result['unchanged'])
        self.assertEqual(result['calls'],1)
        with self.assertRaises(ValueError):
            self.check_candidate(source_sha='wrong')
