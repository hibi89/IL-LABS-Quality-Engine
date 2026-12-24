from unittest import TestCase

from quality_engine.sampling import proposals,sample


class NeighborTests(TestCase):
    def paid(self,n,dimension,limit,mode,width=3):
        seed = 812
        orders = [proposals(dimension,'projection',seed+i,min(1<<dimension,32)) for i in range(n)]
        seen = set()
        def test(j,m):
            self.assertNotIn((j,m),seen)
            seen.add((j,m))
            if mode=='rejected':
                return 'rejected',(),()
            if mode=='empty' or j>=2:
                return 'ok',(),()
            if mode=='after':
                fails = m==orders[j][9]
            else:
                fails = (orders[j][0]^m).bit_count()<=int(mode=='cluster')
            return ('error:X',('error:X',),()) if fails else ('ok',(),())
        result = sample(test,n,dimension,limit,seed,sweep=8,neighbors=width,hull=True,diversity=True)
        self.assertEqual(len(seen),limit)
        self.assertEqual(sum(result['per_block']),limit)
        self.assertEqual(len(result['trace']),limit)
        return result

    def test_positive_and_negative_controls(self):
        small = self.paid(3,6,35,'two')['decision']
        self.assertEqual(small['reason'],'small')
        self.assertFalse(small['probes'])
        r = self.paid(5,6,160,'two')
        self.assertEqual(r['decision'],dict(reason='concentrate',switched_at=32,probes=6,reused=0))
        probe = r['trace'][26:32]
        for j,m,*_ in probe:
            first = next(item[1] for item in r['trace'] if item[0]==j)
            self.assertEqual((first^m).bit_count(),1)
        self.assertEqual(self.paid(5,6,160,'cluster')['decision']['reason'],'repeated')
        self.assertEqual(self.paid(5,6,160,'empty')['decision']['reason'],'waiting')
        self.assertEqual(self.paid(5,6,160,'rejected')['decision']['reason'],'unavailable')

    def test_all_dimensions_and_limits(self):
        for d in (4,5,6,10):
            n = 4
            for width in (0,1,3,d):
                for budget in (1,16,12*n,min(n*(1<<d),1000)):
                    r = self.paid(n,d,budget,'after',width)
                    decision = r['decision']
                    self.assertLessEqual(decision['probes']+decision['reused'],2*width)
                    if decision['switched_at']:
                        self.assertLessEqual(decision['switched_at'],budget)
        later = self.paid(4,4,64,'after',4)['decision']
        self.assertGreater(later['reused'],0)

    def test_reject_conflicting_settings(self):
        for width in (4,False,-1,'one'):
            with self.assertRaises(ValueError):
                sample(lambda *_: self.fail(),5,3,100,sweep=1,neighbors=width,hull=True,diversity=True)
        for opts in ({},{'method':'cyclic','sweep':1},{'sweep':1,'batch':2}):
            with self.assertRaises(ValueError):
                sample(lambda *_: self.fail(),5,5,100,neighbors=2,hull=True,diversity=True,**opts)

    def test_full_neighbor_confirmation(self):
        result = self.paid(5,6,160,'two',6)
        self.assertEqual(result['decision']['probes']+result['decision']['reused'],12)
        end = result['decision']['switched_at']
        trace = result['trace'][:end]
        for j in (0,1):
            first = next(item[1] for item in trace if item[0]==j)
            self.assertTrue({first^(1<<i) for i in range(6)}.issubset(
                m for i,m,*_ in trace if i==j))
        self.assertIsNone(self.paid(5,6,160,'cluster',6)['decision']['switched_at'])

    def test_resume_during_checks(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from quality_engine.campaign import Adapter,audit
        from quality_engine.interactions import blocks,point
        rows = [dict.fromkeys('abcdef',False) for _ in range(5)]
        designs = list(blocks(rows,5,6,812))
        # Pick a nonzero initial input in two blocks. Lookup stays in the fixture.
        targets = []
        for j,block in enumerate(designs):
            m = proposals(6,'projection',812+j,32)[0]
            if m and len(targets)<2:
                i = block['index']
                targets.append((i,point(rows[i],block['changes'],m)))
        self.assertEqual(len(targets),2)
        called = []
        def run(i,x):
            called.append((i,x))
            if (i,x) in targets:
                raise ValueError()
            return {'ok':True}
        a = Adapter('neighborhood','v1','none',run)
        spec = dict(schema=1,run_id='probe',adapter=a.name,revision='v1',policy='neighbor15',
                    seed=812,dimension=6,count=5,rows=rows,clock=0,state='clean',
                    budget=100,screen=72)
        with TemporaryDirectory() as d:
            root = Path(d)/'demo'
            paused = audit(spec,a,root,stop_after=34)
            self.assertEqual(paused['status'],'PAUSED')
            result = audit(spec,a,root,resume=True)
            self.assertEqual(result['decision']['reason'],'concentrate')
            self.assertEqual(result['costs']['calls'],len(called))
            self.assertEqual(result,audit(spec,a,root,resume=True))
            self.assertEqual(result['costs']['calls'],len(called))
