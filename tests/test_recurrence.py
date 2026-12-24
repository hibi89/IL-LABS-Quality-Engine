from dataclasses import replace
from math import comb
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.advisory import Review, describe, from_periods, input_id
from quality_engine.campaign import audit, plan
from quality_engine.campaign_report import export
from quality_engine.contracts import digest, read
from quality_engine.drift import Panel
from quality_engine.local_demo import registered
from quality_engine.receipt import verify_run
from quality_engine.recurrence import _critical, apply, choose, prepare
from quality_engine.sovia import options


def block(t,reverse=False):
    return Panel(t,[dict(id=f'b{t}.{i}',score=.8 if i%2 else .2,label=bool(i%2)!=reverse)
                    for i in range(240)])


class RecurrenceTests(TestCase):
    def setUp(self):
        self.pairs = [(block(0,True),block(1,True)),(block(2),block(3))]
        self.bank = prepare(self.pairs,bins=2,minimum=20)
        self.probe = block(4,True)
        self.items = [dict(id=f'x{i}',score=.8 if i%2 else .2) for i in range(60)]
        self.settings = dict(as_of=5,max_age=6)

    def test_return_and_tie_break(self):
        selection = choose(self.bank,self.probe,**self.settings)
        record = selection[-1]
        self.assertEqual((record.selected,record.common,record.negatives),(0,240,120))
        self.assertLess(*record.losses)
        self.assertEqual(record.distances,(0.,0.))
        self.assertIsNone(record.reason)
        answers = apply(*selection,self.items,at=5)['guarded']
        self.assertEqual([r['decision'] for r in answers],[True,False]*30)
        fixed = choose(self.bank,self.probe,rule='score',**self.settings)
        self.assertEqual(fixed[-1].selected,1)
        with self.assertRaises(ValueError):
            describe(Review('score',lambda x:1.,*fixed))

    def test_unknown_mixture_rejects_either_old_choice(self):
        for i,r in enumerate(self.probe.rows):
            r['label'] = bool((i//2)%2)
        selected = choose(self.bank,self.probe,**self.settings)
        context = selected[-1]
        self.assertEqual(context.changed,(0,1))
        self.assertEqual(context.flags,60)
        self.assertGreaterEqual(context.flags,context.critical)
        self.assertEqual(context.reason,'contradictory_probe')
        predictions = apply(*selected,self.items,at=5)
        with self.assertRaises(ValueError):
            apply(selected[0],selected[1],replace(context,reason=None),self.items,at=5)
        self.assertTrue(all(v['decision'] is None for v in predictions['guarded']))
        self.assertTrue(all(v['probability'] is None for v in predictions['guarded']))
        self.assertTrue(all(v['decision'] is not None for v in predictions['unrestricted']))

    def test_false_alert_screen_can_disagree_alone(self):
        for i in range(0,36,2):
            self.probe.rows[i]['label'] = False
        model,gate,record = choose(self.bank,self.probe,**self.settings)
        self.assertFalse(record.changed)
        self.assertGreaterEqual(record.flags,record.critical)
        self.assertEqual(record.reason,'contradictory_probe')
        self.assertIsNone(choose(self.bank,self.probe,rule='loss',**self.settings)[-1].reason)

    def test_finite_tail_against_integer_counts(self):
        for count in (1,2,8):
            for n in (0,1,2,14,61,90,300,510):
                total = 20**n
                tail = total
                for k in range(n+2):
                    if 40*count*tail<total:
                        break
                    tail -= comb(n,k)*19**(n-k)
                self.assertEqual(_critical(n,count),k)

    def test_expiry_filters_history_then_probe(self):
        one = choose(self.bank,self.probe,as_of=5,max_age=4)
        self.assertEqual(one[-1].selected,1)
        self.assertIsNone(one[-1].losses[0])
        self.assertEqual(one[-1].reason,'contradictory_probe')
        for clock,age in ((5,1),(6,8)):
            choice = choose(self.bank,self.probe,as_of=clock,max_age=age)
            self.assertEqual(choice[-1].reason,'expired_labels')
            self.assertTrue(all(r['decision'] is None for r in
                                apply(*choice,self.items,at=clock)['guarded']))

    def test_sparse_support_and_missing_scores(self):
        for row in self.probe.rows[29:]:
            row['score']=None
        result = choose(self.bank,self.probe,**self.settings)
        self.assertEqual(result[-1].common,29)
        self.assertEqual(result[-1].reason,'insufficient_probe')
        for row in self.probe.rows:
            row['score']=None
        result = choose(self.bank,self.probe,**self.settings)
        self.assertEqual(result[-1].losses,(None,None))
        self.assertEqual(result[-1].reason,'insufficient_probe')
        p = block(2)
        for row in p.rows:
            row['label']=True
        no_support = prepare([(block(1),p)],bins=2)
        self.assertEqual(choose(no_support,block(4),**self.settings)[-1].reason,'unsupported_controls')

    def test_disjoint_ids_including_unused_earlier_period(self):
        choice = choose(self.bank,self.probe,**self.settings)
        for t in range(5):
            items = self.items.copy()
            items[0] = dict(id=f'b{t}.0',score=.8)
            with self.assertRaises(ValueError):
                apply(*choice,items,at=5)
        self.probe.rows[0]['id']='b3.19'
        with self.assertRaises(ValueError):
            choose(self.bank,self.probe,**self.settings)
        self.pairs[1][0].rows[1]['id']='b0.0'
        with self.assertRaises(ValueError):
            prepare(self.pairs)
        combined = prepare(self.pairs[:1])+prepare(self.pairs[1:])
        with self.assertRaises(ValueError):
            choose(combined,block(4),**self.settings)

    def test_measurements_do_not_accept_labels_or_new_clock(self):
        choice = choose(self.bank,self.probe,**self.settings)
        with self.assertRaises(ValueError):
            apply(*choice,self.items,at=6)
        with self.assertRaises(ValueError):
            apply(*choice,[dict(self.items[0],label=True)],at=5)
        with self.assertRaises(ValueError):
            apply(choice[0],replace(choice[1],cutoff=.6),choice[2],self.items,at=5)
        self.bank[1].model['counts'][0][0]+=1
        with self.assertRaises(ValueError):
            choose(self.bank,self.probe,**self.settings)

    def test_invalid_configuration(self):
        for pairs in (self.pairs[::-1],[],[self.pairs[0]]*9,[(block(0),block(0))],
                      [(Panel(False,block(0).rows),block(1))]):
            with self.assertRaises(ValueError):
                prepare(pairs)
        for change in (dict(as_of=4),dict(max_age=True),dict(max_probe_age=0),
                       dict(rule='peek'),dict(minimum_probe=0)):
            with self.assertRaises(ValueError):
                choose(self.bank,self.probe,**(self.settings|change))
        for bad in (block(2),Panel('bad',[]),Panel(4,[])):
            with self.assertRaises(ValueError):
                choose(self.bank,bad,**self.settings)

    def test_advisory_holds_when_probe_touches_scored_item(self):
        req,adapter = registered('review-return',913,'legacy7',88)
        self.probe.rows[0]['id'] = input_id(0,req['rows'][0])
        study = from_periods('t',lambda y:y['risk'],self.bank,self.probe,**self.settings)
        with TemporaryDirectory() as folder:
            result = audit(req,replace(adapter,review=study),Path(folder)/'overlap')
            self.assertEqual(result['review']['reason'],'overlapping_samples')

    def test_campaign_and_replay(self):
        with TemporaryDirectory() as base:
            observations = []
            for name,expected in (('review-return',(0,1,0)),('review-novel',(None,0,1)),
                                  ('review-after',(1,0,0))):
                msg = read(Path(__file__).resolve().parents[1]/'examples'/(name+'.json'))
                req,adapter = registered(name,**options(msg))
                with self.assertRaises(ValueError):
                    plan(dict(req,clock=6),adapter)
                root = Path(base)/name
                self.assertEqual(audit(req,adapter,root,stop_after=32)['status'],'PAUSED')
                changed = from_periods('periods-v1',lambda y:y['risk'],self.bank,block(4),**self.settings)
                with self.assertRaises(ValueError):
                    audit(req,replace(adapter,review=changed),root,resume=True)
                done = audit(req,adapter,root,resume=True)
                out = export(root,done)
                self.assertEqual(verify_run(root)['state'],'HOLD')
                self.assertIn('사전 검산 시점',(out/'report.html').read_text(encoding='utf8'))
                m = done['review']['comparison']
                self.assertEqual((m['fpr'],m['overall_recall'],m['hold']),expected)
                if name!='review-novel':
                    observations.append(digest(done['cases']))
            self.assertEqual(*observations)

    def test_comparison_does_not_accept_a_hidden_extra_label_or_missing_held_case(self):
        from examples.period_study import _validate
        base = dict(method='checked',tp=0,tn=0,fp=0,fn=0,held_positive=480,held_negative=720,
                    total=1200,scored=0,missing=39,fpr=None,overall_fpr=0,precision=None,recall=None,
                    fnr=None,overall_recall=0,hold=1,probe_used=240,labels=9840,limit=4,common=230,
                    probe_flags=40,probe_negatives=80,reason='contradictory_probe')
        _validate(base)
        for change in (dict(labels=9841),dict(fpr=0),dict(held_positive=479),
                       dict(probe_used=60),dict(scored=1),dict(probe_flags=81)):
            with self.assertRaises(ValueError):
                _validate(dict(base,**change))
