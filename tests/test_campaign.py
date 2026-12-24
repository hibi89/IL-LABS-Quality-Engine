from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from quality_engine.__main__ import main
from quality_engine.campaign import audit, POLICIES, plan
from quality_engine.campaign_report import export, render
from quality_engine.contracts import pretty, read
from quality_engine.journal import journal
from quality_engine.local_demo import request,fixture
from quality_engine.sovia import consume,envelope,request_message,result_message


class EndToEnd(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'한글 경로'
        self.adapter = fixture()

    def test_resume_at_all_phases(self):
        calls = []
        def count(i,x):
            calls.append('probe')
            return self.adapter.run(i,x)
        def runner(path,x):
            calls.append('repair')
            return self.adapter.candidate.runner(path,x)
        adapter = replace(self.adapter,run=count,candidate=replace(self.adapter.candidate,runner=runner))
        for i,limit in enumerate((0,1,5,28,3,7,9,10)):
            r = audit(request(),adapter,self.root,resume=i>0,stop_after=limit)
            self.assertEqual(len(calls),r['costs']['calls'])
            self.assertLessEqual(r['costs']['calls'],64)
            export(self.root,r)
        self.assertEqual(r['status'],'HOLD')
        self.assertEqual(r['minimum']['changes'],list('abc'))
        self.assertEqual(r['repair']['status'],'VERIFIED_CANDIDATE')
        self.assertEqual(len(calls),55)
        self.assertEqual(audit(request(),adapter,self.root,resume=True),r)
        self.assertEqual(len(calls),55)
        self.assertEqual(len((self.root/'final/cases.csv').read_text().splitlines()),33)
        self.assertFalse(consume(read(self.root/'final/sovia.json'),plan_id=r['plan_id'])['may_release'])

    def test_no_label_access_and_policies(self):
        for policy in POLICIES:
            counter = []
            def run(i,x):
                counter.append(i)
                return {'result':True}
            def judge(i,x,y):
                if len(counter)<34:
                    early.append(1)
                return True
            early = []
            adapter = replace(self.adapter,run=run,oracle=judge,candidate=None)
            r = audit(request(policy=policy),adapter,self.root/policy)
            self.assertFalse(early)
            self.assertEqual(len(counter),34)
            self.assertEqual(r['status'],'OBSERVED_PASS')
            self.assertEqual(r['not_run'],0)

    def test_corruption_and_versioning(self):
        audit(request(),self.adapter,self.root,stop_after=4)
        for adapter in (replace(self.adapter,oracle_version='new'),replace(self.adapter,version='v2'),
                        replace(self.adapter,sources={'x':'pass'})):
            with self.assertRaises(ValueError):
                audit(request(),adapter,self.root,resume=True)
        with self.assertRaises(ValueError):
            audit(request(seed=17),self.adapter,self.root,resume=True)
        db = sqlite3.connect(self.root/'observations.sqlite')
        with db:
            db.execute('DELETE FROM calls WHERE id=2')
        db.close()
        with self.assertRaises(ValueError):
            audit(request(),self.adapter,self.root,resume=True)

    def test_busy_and_pending(self):
        spec,_ = plan(request(),self.adapter)
        with self.assertRaises(KeyboardInterrupt):
            with journal(self.root,spec) as log:
                with self.assertRaises(ValueError):
                    with journal(self.root,spec,resume=True):
                        self.fail()
                def interrupted():
                    raise KeyboardInterrupt
                log.call('training',{},interrupted)
        with self.assertRaisesRegex(ValueError,'unknown outcome'):
            audit(request(),self.adapter,self.root,resume=True)

    def test_cli_envelope(self):
        args = ['campaign','--out',str(self.root)]
        options = dict(adapter='local-quota',seed=17,budget=80,policy='hull15')
        f = self.root.parent/'input.json'
        f.write_text(pretty(request_message(dict(options,command='ignored'))))
        self.assertEqual(main(args+['--request',str(f)]),2)
        self.assertFalse(self.root.exists())
        f.write_text(pretty(request_message(options)))
        self.assertEqual(main(args+['--request',str(f),'--stop-after','4']),3)
        self.assertEqual(main(args+['--resume']),1)
        self.assertEqual(main(args),2)
        report = read(self.root/'final/report.json')
        self.assertEqual(report['policy'],'hull15')
        message = result_message(report)
        for edits in (dict(release='YES'),dict(calls=100),dict(status='OBSERVED_PASS')):
            bad = envelope(message['kind'],message['payload']|edits)
            with self.assertRaises(ValueError):
                consume(bad,plan_id=report['plan_id'])
        self.assertNotIn('<img src=',render(report|dict(run_id='<img src=x>')))

    def test_missing_oracle_and_baseline(self):
        a = replace(self.adapter,oracle=None,candidate=None)
        r = audit(request(),a,self.root)
        self.assertEqual(r['counts']['UNASSESSED'],32)
        def bad(*args):
            raise ValueError('untrusted detail')
        report = audit(request(),replace(a,run=bad),self.root/'second')
        self.assertEqual(report['reason'],'baseline_unavailable')
        self.assertNotIn('untrusted detail',str(report))
        with self.assertRaises(ValueError):
            audit(request(budget=10),self.adapter,self.root/'small')

    def test_damaged_copy_persists_after_resume(self):
        for error in (False,True):
            calls = []
            root = self.root/str(error)
            def damage(path,data):
                calls.append(1)
                data.clear()
                path.write_bytes(b'changed')
                if error:
                    raise ValueError('failed')
                return {}
            c = replace(self.adapter.candidate,runner=damage)
            adapter = replace(self.adapter,candidate=c)
            r = audit(request(),adapter,root,stop_after=43)
            self.assertEqual(r['next_job']['phase'],'verification')
            r = audit(request(),adapter,root,resume=True,stop_after=1)
            self.assertEqual(r['repair']['status'],'HOLD')
            self.assertFalse(r['repair']['integrity'])
            self.assertTrue(r['repair']['unchanged'])
            self.assertEqual(r['costs']['calls'],44)
            self.assertEqual(audit(request(),adapter,root,resume=True),r)
            self.assertEqual(len(calls),1)

    def test_corrupt_header_and_missing_plan_no_recall(self):
        for n in range(3):
            root = self.root/str(n)
            audit(request(),self.adapter,root,stop_after=1)
            if n==2:
                (root/'plan.json').unlink()
            else:
                db = sqlite3.connect(root/'observations.sqlite')
                with db:
                    db.execute('UPDATE header SET payload=?',(b'[]' if n==0 else b'{',))
                db.close()
            called = []
            adapter = replace(self.adapter,run=lambda *args:called.append(1))
            with self.assertRaises(ValueError):
                audit(request(),adapter,root,resume=True)
            self.assertFalse(called)

    def test_round_resume_does_not_reissue_planned_jobs(self):
        calls = []
        def run(i,x):
            calls.append((i,x))
            if x['a'] and x['b'] and not x['c']:
                raise RuntimeError()
            return {'z':x['d']}
        a = replace(self.adapter,run=run,oracle=None,candidate=None)
        spec = request(policy='round15',budget=120)|dict(
            rows=[dict.fromkeys('abcdef',False) for _ in range(6)],count=6,dimension=6,screen=92)
        audit(spec,a,self.root,stop_after=15)
        resumed = audit(spec,a,self.root,resume=True)
        first = calls[:]
        self.assertEqual(len(calls),resumed['costs']['calls'])
        calls.clear()
        clean = audit(spec,a,self.root/'separate')
        self.assertEqual(calls,first)
        self.assertEqual(clean['cases'],resumed['cases'])
        self.assertEqual(resumed['minimum']['reason'],'reproduced')
