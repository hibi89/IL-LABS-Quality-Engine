from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from dataclasses import replace

from examples.offline import respond
from quality_engine.campaign import audit
from quality_engine.contracts import read
from quality_engine.coverage_screen import order, run_blocks, screen
from quality_engine.exchange import advance
from quality_engine.interactions import projections
from quality_engine.local_demo import fixture, request


class Screen(TestCase):
    def test_complete_design_and_first_panel(self):
        for d in range(2,9):
            for seed in range(20):
                seq = order(d,seed)
                self.assertEqual(len(seq),1<<d)
                self.assertEqual(set(seq),set(range(1<<d)))
                self.assertEqual(seq[0],(1<<d)-1)
                self.assertEqual(seq[min(7,(1<<d)-1)],0)
                covered = set().union(*(projections(m,d,2) for m in seq[:8]))
                self.assertEqual(len(covered),2*d*(d-1))
                for option in (dict(middle=False),dict(flip=True)):
                    self.assertEqual(set(order(d,seed,**option)),set(seq))

    def test_total_cost_and_no_duplicates(self):
        def callback(j,m):
            paid.append((j,m))
            if j==0:
                return 'error:X',['error:X','error:Y'] if m%3 else [],()
            if j==1:
                return 'rejected',[],()
            return 'unstable',['unstable'],()
        for d in range(2,9):
            paid = []
            r = screen(callback,3,d,3<<d,19)
            self.assertEqual(r['budget'],sum(r['allocation'].values()))
            self.assertEqual(r['budget'],len(set(paid)))
            self.assertEqual([t[:2] for t in r['trace']],paid)
            self.assertEqual(r['per_block'],[1<<d]*3)
            self.assertEqual(r['first_errors'],{0:1})
            self.assertEqual(r['decision']['incomplete_blocks'],2)
            self.assertNotIn('finish',r['allocation'])
            self.assertTrue(r['decision']['multiple'])
            self.assertTrue(all(not h['complete'] for h in r['hits']))

    def test_sparse_and_dense(self):
        def probe(j,m):
            if j==0 and m in (0,255):
                return 'error:X',['error:X'],()
            return 'ok',['logic:warning'],(m%2,)
        r = screen(probe,10,8,200,0)
        self.assertEqual(r['decision']['blocks_with_error'],1)
        self.assertEqual(r['decision']['contrasts'],1)
        self.assertEqual(r['trace'][40][:3],(0,0,'contrast'))
        self.assertTrue(r['decision']['sparse'])
        self.assertEqual(r['decision']['revisits'],0)
        def dense(j,m):
            if j<5 and m==255:
                return 'error:Y',[],()
            return 'ok',[],()
        r = screen(dense,10,8,153,0)
        self.assertEqual(r['first_errors'],{i:i+1 for i in range(5)})
        self.assertFalse(r['decision']['sparse'])
        self.assertGreater(r['allocation']['finish'],0)
        self.assertEqual(r['per_block'][:5],[1]*5)
        flat = screen(dense,10,8,80,0,reallocate=False)
        self.assertEqual(flat['per_block'],[8]*10)
        self.assertEqual(flat['allocation'],{'spread':80})

    def test_drop_private_signatures_and_budget_is_a_prefix(self):
        def probe(j,m):
            return 'ok',[],object()
        r = screen(probe,12,6,176,5)
        other = screen(lambda j,m:('ok',[],('answer',)),12,6,176,5)
        self.assertEqual(r,other)
        self.assertEqual(r['trace'][:145],screen(probe,12,6,145,5)['trace'])
        rows = [dict.fromkeys('abcd',False)]*3
        calls = []
        def run(i,row):
            calls.append(i)
            return dict(result=True)
        result = run_blocks(run,rows,3,4,5,29)
        self.assertEqual((len(calls),result['calls'],result['training']),(29,29,3))

    def test_guards(self):
        for coords in [(1,1,1),(1,9,1),(True,2,4),(1,2,5),(0,3,0),(1,3,True),(500,8,8193)]:
            with self.assertRaises(ValueError):
                screen(self.fail,*coords)
        with self.assertRaises(ValueError):
            screen(self.fail,1,3,1,flip='no')
        for malformed in [(None,[],()),('ok',[1],()),('ok','error',())]:
            with self.assertRaises(ValueError):
                screen(lambda j,m:malformed,1,2,1)

    def test_campaign_replay_and_offline_queue(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)/'state'
            calls = []
            original = fixture()
            def run(i,x):
                calls.append(i)
                return original.run(i,x)
            adapter = replace(original,run=run,candidate=None)
            spec = request(policy='balanced')
            self.assertEqual(audit(spec,adapter,root,stop_after=8)['status'],'PAUSED')
            with self.assertRaises(ValueError):
                audit(request(),adapter,root,resume=True)
            result = audit(spec,adapter,root,resume=True)
            self.assertEqual(result['screened'],32)
            self.assertEqual(result['counts']['FAIL'],2)
            self.assertEqual(audit(spec,adapter,root,resume=True),result)
            self.assertEqual(len(calls),result['costs']['calls'])
            spec = dict(read('examples/exchange.json'),policy='balanced')
            folder = Path(folder)/'queue'
            result = advance(spec,folder)
            for _ in range(spec['budget']):
                if result['status']!='PAUSED':
                    break
                result = advance(spec,folder,respond(result['job']))
            self.assertEqual(result['counts']['CANDIDATE'],1)
            self.assertEqual(result['minimum']['reason'],'reproduced')
            self.assertEqual(result['status'],'HOLD')
