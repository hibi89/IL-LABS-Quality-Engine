from itertools import combinations,product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.pair_domain import CANDIDATES, METHODS, evaluate, population, validate
from quality_engine.admission import Admission
from quality_engine.campaign import Adapter, audit
from quality_engine.contracts import read
from quality_engine.exchange import advance
from quality_engine.explore import Rejected
from quality_engine.projections import PairConstraint
from quality_engine.sampling import sample


class TruthTables(TestCase):
    def test_every_three_axis_partial_observation(self):
        # Independently enumerate every completion of each pair's four-cell table.
        functions = set()
        for i,j in combinations(range(3),2):
            for table in product((False,True),repeat=4):
                values = sum(1<<m for m in range(8) if table[((m>>i)&1)+2*((m>>j)&1)])
                functions.add(values)
        for labels in product((None,'ok','rejected'),repeat=8):
            hypothesis = PairConstraint(3)
            yes = no = 0
            for m in reversed(range(8)):
                if labels[m]:
                    hypothesis.observe(m,labels[m])
                    if labels[m]=='ok':
                        yes |= 1<<m
                    else:
                        no |= 1<<m
            possible = [x for x in functions if x&yes==yes and not x&no]
            self.assertEqual(hypothesis.refuted,not possible)
            must,never = (255,255) if possible else (0,0)
            for x in possible:
                must &= x
                never &= ~x
            self.assertEqual((hypothesis.accepted,hypothesis.rejected),(must,never))
            self.assertEqual(hypothesis.condition(positive=True),
                             (never,must) if must and never else (0,0))

    def test_exception_is_not_a_coordinate_label(self):
        rule = PairConstraint(6)
        for m in (0,3,12,27,63):
            rule.observe(m,'error:Injected')
        self.assertTrue(rule.seen)
        self.assertEqual((rule.rejected,rule.accepted,len(rule.active)),(0,0,15))
        for m in (1,2,4,7,8,16,32,48):
            rule.observe(m,'ok' if (m&3) in (0,3) else 'rejected')
        self.assertEqual(len(rule.active),1)
        self.assertEqual(rule.condition()[0].bit_count(),32)
        self.assertEqual(rule.condition(positive=True)[1].bit_count(),32)
        self.assertFalse(rule.refuted)

    def test_ambiguity_and_withdrawal(self):
        rule = PairConstraint(5)
        rule.observe(0,'ok')
        rule.observe(1,'rejected')
        self.assertEqual(len(rule.active),4)
        self.assertNotEqual(rule.condition(first=True),rule.condition())
        self.assertEqual(rule.condition()[0].bit_count(),1)
        rule.observe(3,'ok')
        self.assertTrue(rule.learned)
        rule.observe(7,'rejected')
        self.assertTrue(rule.refuted)
        rule.observe(4,'ok')
        self.assertEqual(rule.condition(positive=True),(0,0))

    def test_large_space_partial_tables(self):
        rng = Random(4812)
        rule = PairConstraint(12)
        for m in rng.sample(range(4096),120):
            rule.observe(m,'rejected' if (m&513).bit_count()==1 else 'ok')
        self.assertEqual(len(rule.active),1)
        self.assertEqual(rule.rejected,sum(1<<m for m in range(4096) if (m&513).bit_count()==1))
        for d in (True,1,13):
            with self.assertRaises(ValueError):
                PairConstraint(d)
        for m in (False,-1,4096):
            with self.assertRaises(ValueError):
                rule.observe(m,'ok')


class Scheduling(TestCase):
    def test_every_deferred_mask_is_paid_at_full_budget(self):
        def observe(i,m):
            if m==120 and i==1:
                return 'error:X',('error:X',),()
            return ('rejected' if (m&6).bit_count()==1 else 'ok'),(),()
        self.assertEqual(CANDIDATES,Admission.projected)
        for key in CANDIDATES:
            run = sample(observe,4,8,1024,29,diversity=True,hull=True,sweep=8,neighbors=8,census=key)
            self.assertEqual(len({(i,m) for i,m,*_ in run['trace']}),1024)
            detail = run['decision']
            self.assertEqual(detail['rejected'],512)
            self.assertEqual(detail['refuted'],0)
            if key!='pairs-first':
                for row in detail['deferred_masks']:
                    self.assertTrue(all((m&6).bit_count()==1 for m in range(256) if int(row,16)&(1<<m)))

    def test_invalidated_projection_does_not_stop_exploration(self):
        def observe(i,m):
            return ('rejected' if (m&7).bit_count()%2 else 'ok'),(),()
        run = sample(observe,5,6,320,90,diversity=True,hull=True,sweep=8,neighbors=6,census='pairs')
        self.assertEqual(run['decision']['refuted'],5)
        self.assertIsNone(run['decision']['census_stop'])
        self.assertEqual(run['per_block'],[64]*5)

    def test_evaluator_retains_denominator_and_false_projections(self):
        plans = [dict(changes=dict.fromkeys(range(6),True)) for _ in range(20)]
        control = population('mixed',32)
        self.assertEqual([sum(r[0]=='ok' for r in b) for b in control],[32,16,48,32,64]*4)
        rows = evaluate(32,plans,control,[],methods=CANDIDATES,budgets=(480,),family='mixed')
        search = [r for r in rows if r['method']=='pairs']
        self.assertTrue(any(r['deferred_count'] for r in search))
        self.assertTrue(all(not r['deferred_valid'] for r in search))
        self.assertIn('7',METHODS)
        with self.assertRaises(ValueError):
            validate(dict(search[0],deferred_count=1,deferred_valid=1),'mixed')

    def test_resume_and_offline_queue(self):
        spec = dict(schema=1,run_id='domain',adapter='filter',revision='v1',policy='projected15',
                    seed=812,dimension=5,count=4,rows=[dict.fromkeys('abcde',False) for _ in range(4)],
                    clock=1,state='clean',budget=137,screen=128)
        def run(i,x):
            if x['a']!=x['b']:
                raise Rejected()
            return dict(qty=int(x['c']))
        adapter = Adapter('filter','v1','none',run)
        with TemporaryDirectory() as folder:
            root = Path(folder)/'study'
            self.assertEqual(audit(spec,adapter,root,stop_after=83)['status'],'PAUSED')
            with self.assertRaises(ValueError):
                audit(dict(spec,policy='admission15'),adapter,root,resume=True)
            result = audit(spec,adapter,root,resume=True)
            self.assertEqual(result['counts'],dict(UNASSESSED=64,REJECTED=64))
            self.assertEqual(result['decision']['refuted'],0)
            self.assertGreater(result['decision']['deferred_count'],0)
            self.assertEqual(audit(spec,adapter,root,resume=True),result)
            req = dict(read('examples/exchange.json'),policy='projected15')
            self.assertEqual(advance(req,Path(folder)/'queue')['status'],'PAUSED')
