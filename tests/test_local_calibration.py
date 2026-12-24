from dataclasses import replace
from fractions import Fraction
from math import comb
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.advisory import Review, describe, from_local, input_id
from quality_engine.calibration import shift
from quality_engine.campaign import audit, plan
from quality_engine.campaign_report import export
from quality_engine.contracts import read
from quality_engine.drift import Panel
from quality_engine.local_calibration import _pick, apply, route
from quality_engine.local_demo import registered
from quality_engine.receipt import verify_run
from quality_engine.recurrence import prepare
from quality_engine.sovia import options


def group(at,n=400,which='mixed'):
    def label(i):
        if which=='ambiguous' or (which=='partial' and i%4==2):
            return bool(i//4%2)
        if which in ('mixed','partial'):
            return bool(i%2)
        return (i%4>=2)!=(which=='reverse')
    return Panel(at,[dict(id=f't{at}.{i}',score=(i%4+.5)/4,label=label(i)) for i in range(n)])


class LocalTests(TestCase):
    def setUp(self):
        pairs = [(group(0,which='reverse'),group(1,which='reverse')),
                 (group(2,which='normal'),group(3,which='normal'))]
        self.bank = prepare(pairs,bins=4)
        self.probe = group(4,240)
        self.controls = group(5,800)
        self.items = [dict(id=f'x{i}',score=(i%4+.5)/4) for i in range(100)]

    def fit(self,**kwargs):
        return route(self.bank,self.probe,self.controls,as_of=6,**kwargs)

    def test_likelihood_agrees_with_exact_fractions_and_tie_order(self):
        for n in (1,2,8,30,301):
            for v in (0,n//2,n):
                p = Fraction(v+1,n+2)
                for m in range(1,25):
                    for k in range(m+1):
                        score = p**k*(1-p)**(m-k)
                        accepted = score>Fraction(1,(m+1)*comb(m,k))
                        choice,reason = _pick([(1,(n,v)),(2,(n,v))],m,k,True)
                        self.assertEqual(choice,2 if accepted else None)
                        self.assertEqual(reason,None if accepted else 'unfamiliar')
        self.assertEqual(_pick([(0,(80,0)),(1,(80,80))],60,30,False),(1,None))
        self.assertEqual(_pick([(0,(10000,0))],100000,100000,True),(None,'unfamiliar'))

    def test_per_bin_reuse_and_fresh_negative_controls(self):
        model,gate,h = self.fit()
        self.assertEqual(h.selected_bins,(1,0,0,1))
        self.assertEqual((h.common,h.labeled,gate.negatives,gate.control_flags),(240,240,400,0))
        self.assertEqual(gate.decided_percent,4)
        self.assertEqual(len(model['ids']),4*400+240)
        self.assertEqual([v['decision'] for v in apply(model,gate,h,self.items,at=6)['guarded']],
                         [bool(i%2) for i in range(100)])
        self.controls.rows[:] = [dict(r,label=not r['label']) for r in self.controls.rows]
        again,gate2,h2 = self.fit()
        self.assertEqual((model,h.selected_bins),(again,h2.selected_bins))
        self.assertIsNone(gate2.cutoff)
        self.assertEqual(h2.reason,'unsupported_controls')

    def test_unknown_is_local_and_histogram_uses_recent_scores(self):
        self.probe = group(4,240,'partial')
        self.controls = group(5,800,'partial')
        model,gate,h = self.fit()
        self.assertEqual(h.selected_bins,(1,0,None,1))
        self.assertEqual(h.withheld,(None,None,'unfamiliar',None))
        self.assertEqual(model['counts'][2],[0,0])
        self.assertEqual(shift(model,[v['score'] for v in self.items]),0)
        self.assertEqual(shift(model,[.99]*100),.75)
        result = apply(model,gate,h,self.items,at=6)
        self.assertEqual([v['reason'] for v in result['guarded']].count('unfamiliar'),25)
        self.assertEqual([v['decision'] for v in result['guarded']].count(None),25)
        with self.assertRaises(ValueError):
            shift(dict(model,score_counts=[3,9]),[.5]*80)

    def test_unseen_bin_and_one_remaining_period(self):
        self.probe.rows[:] = [r for r in self.probe.rows if r['score']<.75]
        _,_,h = self.fit(max_age=4)
        self.assertEqual(h.selected_bins,(1,None,None,None))
        self.assertEqual(h.withheld,(None,'unfamiliar','unfamiliar','unobserved'))
        self.assertEqual(h.common,180)
        self.assertEqual(_pick([],20,10,True),(None,'no_history'))

    def test_inadequate_panels_cannot_authorize_decisions(self):
        cases = [(dict(max_age=3),'expired_labels'),(dict(minimum_probe=241),'insufficient_probe')]
        for args,message in cases:
            values = self.fit(**args)
            self.assertEqual(values[-1].reason,message)
            output = apply(*values,self.items,at=6)
            self.assertTrue(all(r['decision'] is None and r['reason']==message for r in output['guarded']))
        self.probe = group(4,240,'ambiguous')
        self.assertEqual(self.fit()[-1].reason,'unfamiliar_profile')
        self.probe.rows[:] = [dict(r,score=None) for r in self.probe.rows]
        self.assertEqual(self.fit()[-1].reason,'insufficient_probe')

    def test_clock_overlap_and_multiple_label_roles(self):
        for value in (3,4,6,True,None):
            with self.assertRaises(ValueError):
                route(self.bank,self.probe,replace(self.controls,at=value),as_of=6)
        self.assertEqual(route(self.bank,self.probe,self.controls,as_of=7)[-1].reason,'expired_labels')
        for key in ('t0.0','t1.1','t2.6','t3.5','t4.0','t5.5'):
            with self.assertRaises(ValueError):
                apply(*self.fit(),[dict(id=key,score=.3)],at=6)
        with self.assertRaises(ValueError):
            apply(*self.fit(),[dict(id='new',score=.7,label=False)],at=6)
        for other in ('t1.7','t4.0','t5.1'):
            self.controls.rows[0]['id'] = other
            with self.assertRaises(ValueError):
                self.fit()
        self.controls = group(5)
        self.probe.rows[0]['id'] = 't2.7'
        with self.assertRaises(ValueError):
            self.fit()

    def test_malformed_parameters_and_stale_receipts(self):
        for args in (dict(max_age=True),dict(uniform=0),dict(minimum_probe=0)):
            with self.assertRaises(ValueError):
                self.fit(**args)
        model,gate,h = self.fit()
        for changes in (dict(as_of=7),dict(common=h.common-1),dict(selected_bins=(1,1,1,1)),
                        dict(earlier_ids=frozenset()),dict(binding=gate.source)):
            with self.assertRaises(ValueError):
                apply(model,gate,replace(h,**changes),self.items,at=6)
        for wrong in (replace(gate,cutoff=0.),replace(gate,control_flags=1)):
            if wrong!=gate:
                with self.assertRaises(ValueError):
                    apply(model,wrong,h,self.items,at=6)
        model['score_counts'][1] += 1
        with self.assertRaises(ValueError):
            apply(model,gate,h,self.items,at=6)
        self.bank[0].model['counts'][0][0] += 1
        with self.assertRaises(ValueError):
            self.fit()

    def test_removed_unknown_model_is_a_study_only(self):
        model,gate,h = self.fit(uniform=False)
        with self.assertRaises(ValueError):
            describe(Review('v',lambda y:y,model,gate,h))

    def test_campaign_rejects_duplicate_labels(self):
        req,adapter = registered('review-local',913,'legacy7',88)
        self.controls.rows[0]['id'] = input_id(0,req['rows'][0])
        study = from_local('v',lambda y:y['risk'],self.bank,self.probe,self.controls,as_of=6)
        with TemporaryDirectory() as folder:
            result = audit(req,replace(adapter,review=study),Path(folder)/'overlap')
            self.assertEqual(result['review']['reason'],'overlapping_samples')

    def test_campaign_pause_changed_controls_and_final_report(self):
        with TemporaryDirectory() as folder:
            for name,expected in (('review-local',(0,1,0)),('review-partial',(0,.8,.25)),
                                  ('review-delayed',(1,0,0))):
                msg = read(Path(__file__).resolve().parents[1]/'examples'/(name+'.json'))
                req,adapter = registered(name,**options(msg))
                with self.assertRaises(ValueError):
                    plan(dict(req,clock=5),adapter)
                root = Path(folder)/name
                self.assertEqual(audit(req,adapter,root,stop_after=32)['status'],'PAUSED')
                alt = from_local('local-v1',lambda y:y['risk'],self.bank,self.probe,self.controls,as_of=6)
                with self.assertRaises(ValueError):
                    audit(req,replace(adapter,review=alt),root,resume=True)
                result = audit(req,adapter,root,resume=True)
                out = export(root,result)
                self.assertEqual(verify_run(root)['state'],'HOLD')
                self.assertIn('새 대조 시점 5',(out/'report.html').read_text(encoding='utf8'))
                m = result['review']['comparison']
                self.assertEqual((m['fpr'],m['overall_recall'],m['hold']),expected)


    def test_counts_do_not_hide_controls_or_unknown_bins(self):
        from examples.local_study import validate_row
        row = dict(tp=0,tn=0,fp=0,fn=0,held_positive=260,held_negative=940,scored=0,
                   missing=42,total=1200,hold=1,fpr=None,overall_fpr=0,precision=None,
                   recall=None,fnr=None,overall_recall=0,method='local',mode='tails',
                   probe_used=240,fresh_controls=1200,labels=11040,limit=4,probe='p',
                   controls='c',control_flags=0,decided_controls=0,bins='-'*12,unknown=10,
                   from_old=0,from_recent=0,withheld=12,common=222,reason='unfamiliar_profile')
        validate_row(row)
        for bad in (dict(unknown=13),dict(labels=9840),dict(probe_used=1200),
                    dict(tn=1),dict(fpr=0),dict(overall_recall=None),dict(scored=1),
                    dict(control_flags=1),dict(bins='0'+'-'*11),dict(method='forced')):
            with self.assertRaises(ValueError):
                validate_row(dict(row,**bad))
