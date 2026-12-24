from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.advisory import from_windows, input_id
from quality_engine.calibration import fit
from quality_engine.campaign import audit, plan
from quality_engine.campaign_report import export
from quality_engine.contracts import digest, read
from quality_engine.drift import Panel, apply, refresh
from quality_engine.local_demo import registered
from quality_engine.receipt import verify_run
from quality_engine.risk import decided_gate, priority
from quality_engine.sovia import options


def block(n,reverse=False):
    return Panel(n,[dict(id=f't{n}.{i}',score=.2 if i<150 else .8,label=(i>=150)!=reverse)
                    for i in range(300)])


class WindowChecks(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.panels = (block(1),block(2,True),block(3,True))
        self.options = dict(as_of=4,max_age=2,bins=2,minimum=20)
        self.sample = [dict(id=f'test{i}',score=.2 if i%2 else .8) for i in range(50)]

    def test_meaning_shifts_despite_equal_histograms(self):
        model,gate,w = refresh(*self.panels,**self.options)
        self.assertEqual((w.prior_shift,w.compared,w.changed),(0,2,(0,1)))
        results = apply(model,gate,w,self.sample,at=4)
        self.assertEqual(results['drift'],0)
        self.assertEqual([r['decision'] for r in results['guarded']],[False,True]*25)
        self.assertGreater(priority(model,.1,'local'),priority(model,.6,'local'))
        self.assertLess(priority(model,.1,'score'),priority(model,.6,'score'))

    def test_nonmonotone_and_sparse_neighbors(self):
        rows = [dict(id=str(i),score=x,label=x!=.5)
                for i,x in enumerate([.1,.5,.9]*120)]
        model = fit(rows,bins=3)
        self.assertGreater(priority(model,0,'local'),priority(model,.5,'local'))
        self.assertGreater(priority(model,1,'local'),priority(model,.5,'local'))
        model = fit(rows,bins=8)
        self.assertEqual(priority(model,.02,'local'),priority(model,.1,'local'))
        with self.assertRaises(ValueError):
            decided_gate(model,block(3).rows,ordering='labels')

    def test_time_overlap_and_wrong_clock(self):
        a,b,c = self.panels
        for bad in ((a,c,b),(a,block(1),c),(a,b,block(4)),
                    (a,Panel(2,a.rows),c),(a,b,Panel(3,b.rows)),
                    (a,b,Panel(3,a.rows)),(Panel(True,a.rows),b,c)):
            with self.assertRaises(ValueError):
                refresh(*bad,**self.options)
        model,gate,w = refresh(a,b,c,**self.options)
        with self.assertRaises(ValueError):
            apply(model,gate,w,self.sample,at=5)
        with self.assertRaises(ValueError):
            apply(model,replace(gate,ordering='score'),w,self.sample,at=4)
        req,adapter = registered('review-shift',10,'legacy7',90)
        with self.assertRaises(ValueError):
            plan(dict(req,clock=5),adapter)

    def test_all_roles_excluded_and_no_future_labels(self):
        study = refresh(*self.panels,**self.options)
        for cohort in self.panels:
            with self.assertRaises(ValueError):
                apply(*study,[dict(id=cohort.rows[0]['id'],score=.4)],at=4)
        with self.assertRaises(ValueError):
            apply(*study,[dict(self.sample[0],label=True)],at=4)

    def test_stale_or_no_negative_controls(self):
        stale = refresh(*self.panels,**dict(self.options,as_of=5))
        unsupported = refresh(*self.panels[:2],Panel(3,[dict(x,label=True)
                              for x in self.panels[2].rows]),**self.options)
        for model,why,at in [(stale,'expired_labels',5),(unsupported,'unsupported_controls',4)]:
            answers = apply(*model,self.sample,at=at)['guarded']
            self.assertEqual({a['reason'] for a in answers},{why})
            self.assertEqual({a['decision'] for a in answers},{None})

    def test_control_reversal_and_cutoff_use_the_same_ordering(self):
        a,b,c = self.panels
        for i in range(150):
            b.rows[i]['score'] = c.rows[i]['score'] = i/300
        for i in range(0,150,3):
            c.rows[i]['label']=False
        model,gate,w = refresh(a,b,c,**self.options)
        self.assertIsNotNone(gate.cutoff)
        flagged = [x for x in c.rows if not x['label'] and x['score']<.5 and
                   priority(model,x['score'],gate.ordering)>gate.cutoff]
        self.assertEqual(len(flagged),gate.control_flags)
        self.assertTrue(0<len(flagged)<10)
        self.assertGreater(priority(model,0,'local'),priority(model,.1,'local'))
        self.assertEqual(gate.ordering,'local')

    def test_campaign_replay_and_unchanged_planner(self):
        designs = []
        for name,fpr,alarm,held in [('review-shift',0,1,0),('review-late',1,0,0),
                                    ('review-expired',None,0,1)]:
            path = self.root/name
            msg = read(Path(__file__).resolve().parents[1]/'examples'/(name+'.json'))
            req,adapter = registered(name,**options(msg))
            paused = audit(req,adapter,path,stop_after=13)
            export(path,paused)
            verify_run(path)
            alternate = replace(adapter.review,version='changed')
            with self.assertRaises(ValueError):
                audit(req,replace(adapter,review=alternate),path,resume=True)
            result = audit(req,adapter,path,resume=True)
            final = export(path,result)
            report = result['review']['comparison']
            self.assertEqual((report['fpr'],report['overall_recall'],report['hold']),(fpr,alarm,held))
            self.assertEqual(result['status'],'HOLD')
            self.assertEqual(verify_run(path)['state'],'HOLD')
            self.assertIn('과거와 최근 라벨',(final/'report.html').read_text(encoding='utf8'))
            designs.append(digest(result['cases']))
        self.assertEqual(len(set(designs)),1)

    def test_earlier_input_overlap_in_advisory(self):
        req,adapter = registered('review-shift',0,'legacy7',80)
        self.panels[0].rows[0]['id'] = input_id(0,req['rows'][0])
        review = from_windows('v1',lambda y:y['risk'],*self.panels,**self.options)
        result = audit(req,replace(adapter,review=review),self.root/'overlap')
        self.assertEqual(result['review'],dict(status='HOLD',reason='overlapping_samples'))
