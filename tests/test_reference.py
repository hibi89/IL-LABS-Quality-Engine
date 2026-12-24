from contextlib import redirect_stdout, redirect_stderr
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.reference_study import DOCUMENT, contract, example, measure
from quality_engine.__main__ import main
from quality_engine.campaign import audit, plan
from quality_engine.campaign_report import export
from quality_engine.contracts import digest, read, pretty
from quality_engine.receipt import verify_run
from quality_engine.reference import Reference


class FrozenSpec(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.material = {'seats':DOCUMENT}
        self.body = contract()
        self.row = self.body['cases'][0]
        self.x = self.row['input']
        self.y = self.row['expect']

    def table(self):
        return Reference(self.body,self.material)

    def observations(self, rows):
        return dict(schema=1,revision='toy',reference_id=digest(self.body),rows=rows)

    def test_reference_scope_and_types(self):
        evaluator = self.table()
        self.assertEqual(evaluator.describe()['scope'], {'derived':63,'example':1})
        self.assertEqual(evaluator(0,self.x,self.y).verdict, 'PASS')
        self.assertEqual(evaluator(0,self.x,dict(free=float(self.y['free']))).rules, ('capacity',))
        self.assertEqual(evaluator(1,self.x,self.y).reason, 'outside_scope')
        self.assertEqual(evaluator(0,dict(self.x,a=0),self.y).verdict, 'UNASSESSED')
        self.assertEqual(evaluator(0,self.x,None).verdict, 'FAIL')
        with self.assertRaises(TypeError):
            bool(evaluator(0,self.x,None))
        self.row['expect'] = None
        self.assertEqual(self.table()(0,self.x,None).verdict,'PASS')
        with self.assertRaises(ValueError):
            evaluator(True,self.x,self.y)

    def test_no_voting_or_filling_missing_sources(self):
        self.body['cases'].append(dict(self.row,rule='other'))
        self.assertEqual(self.table()(0,self.x,{}).rules,('capacity','other'))
        self.body['cases'].append(dict(self.row,expect=None))
        decision = self.table()(0,self.x,self.y)
        self.assertEqual((decision.verdict,decision.reason),('HOLD','conflict'))
        self.body['cases'].pop()
        self.material['seats'] += b'new'
        self.assertEqual(self.table()(0,self.x,{}).reason,'changed_source')
        self.material.clear()
        self.assertEqual(self.table()(0,self.x,{}).reason,'missing_source')

    def test_unresolved_cannot_pass_by_agreement(self):
        self.row['kind'] = 'unresolved'
        with self.assertRaises(ValueError):
            self.table()
        del self.row['expect']
        self.body['cases'].append(dict(self.row,kind='derived',expect=self.y))
        self.assertEqual(self.table()(0,self.x,self.y).reason,'unresolved')

    def test_snapshot_does_not_adopt_edits(self):
        evaluator = self.table()
        token = evaluator.version
        self.row['expect'] = None
        evaluator.describe()['sources'].clear()
        self.material.clear()
        self.assertEqual(token,evaluator.version)
        self.assertEqual(evaluator(0,self.x,self.y).verdict,'PASS')
        self.assertNotEqual(token,self.table().version)

    def test_manifest_limits_and_keys(self):
        for key,value in (('schema',True),('sources',{}),('id','../illegal'),('cases',[])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                Reference(dict(self.body,**{key:value}),self.material)
        for key,value in (('sources',[]),('kind','guessed'),('rule',''),('index',False),
                          ('sources',['absent']),('sources',['seats','seats']),('code','file')):
            with self.subTest(key=key), self.assertRaises(ValueError):
                Reference(dict(self.body,cases=[dict(self.row,**{key:value})]),self.material)
        for material in ({'seats':b''},{'error':DOCUMENT},{'seats':'file'}):
            with self.assertRaises(ValueError):
                Reference(self.body,material)

    def test_missing_error_and_extra_are_distinct(self):
        report = self.table().review(self.observations([
            dict(index=0,input=self.x,value=self.y),
            dict(index=0,input=self.body['cases'][1]['input'],error='timeout'),
            dict(index=0,input=self.body['cases'][2]['input'],error='rejected'),
            dict(index=0,input=self.body['cases'][3]['input'],error='unavailable'),
            dict(index=7,input=self.x,value=None)]))
        self.assertEqual(report['counts'],dict(NOT_RUN=61,HOLD=1,REJECTED=1,PASS=1,UNASSESSED=1))
        self.assertEqual(report['status'],'HOLD')
        self.assertNotIn('"free"',pretty(report))
        self.assertNotIn(DOCUMENT.decode().strip(),pretty(report))

    def test_malformed_or_stale_evidence(self):
        row = dict(index=0,input=self.x,value=self.y)
        for rows in ([row,row],[dict(row,error='crash')],[dict(index=0,input=self.x)]):
            with self.assertRaises(ValueError):
                self.table().review(self.observations(rows))
        with self.assertRaises(ValueError):
            self.table().review(dict(self.observations([row]),reference_id='old'))

    def test_cli_binding(self):
        folder = self.root/'사례'
        folder.mkdir()
        rule, obs, source = [folder/name for name in ('rules.json','obs.json','source')]
        rule.write_text(pretty(self.body),encoding='utf8')
        obs.write_text(pretty(self.observations([
            dict(index=0,input=r['input'],value=r['expect']) for r in self.body['cases']])),
                       encoding='utf8')
        source.write_bytes(DOCUMENT)
        args = ['reference',str(rule),str(obs)]
        doc = ['--document','seats',str(source)]
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(main(args+doc+['--out',str(folder/'good')]),0)
            self.assertEqual(main(args+['--out',str(folder/'missing')]),1)
            self.assertEqual(main(args+doc+doc+['--out',str(folder/'bad')]),2)
            source.write_bytes(b'changed')
            self.assertEqual(main(args+doc+['--out',str(folder/'new')]),1)
            self.assertEqual(main(args+doc+['--out',str(folder/'good')]),2)
        for name,status in [('good','PASS'),('missing','UNASSESSED'),('new','HOLD')]:
            self.assertEqual(read(folder/name/'reference.json')['counts'],{status:64})

    def test_plan_redacts_answers_and_rejects_changes_on_resume(self):
        req,adapter = example()
        spec,_ = plan(req,adapter)
        self.assertNotIn('"expect"',pretty(spec))
        self.assertNotIn('"free"',pretty(spec))
        folder = self.root/'run'
        paused = audit(req,adapter,folder,stop_after=7)
        export(folder,paused)
        self.assertEqual(verify_run(folder)['state'],'PAUSED')
        self.row['expect'] = None
        changed = [self.table(),Reference(contract(),{}),
                   Reference(contract(),{'seats':b'other'})]
        for ref in changed:
            with self.assertRaises(ValueError):
                audit(req,replace(adapter,oracle=ref),folder,resume=True)
        result = audit(req,adapter,folder,resume=True)
        export(folder,result)
        self.assertEqual(result['counts'],{'PASS':16,'FAIL':48})
        self.assertEqual(result['minimum']['rule_id'],'capacity')
        self.assertEqual(verify_run(folder)['state'],'HOLD')
        self.assertEqual(audit(req,adapter,folder,resume=True),result)

    def test_incomplete_reference_and_signals_do_not_confirm_faults(self):
        req,adapter = example()
        result = audit(req,replace(adapter,oracle=Reference(self.body,{})),self.root/'unavailable')
        self.assertEqual(result['status'],'HOLD')
        self.assertFalse(result['rule_coverage']['detected'])
        self.assertTrue(all(c['reference']['verdict']=='UNASSESSED' for c in result['cases']))
        self.assertNotIn('FAIL',result['counts'])

    def test_paired_controls(self):
        rows = [r['input'] for r in self.body['cases']]
        for i,(mode,rel,absolute) in enumerate([('correct',0,0),('one',48,48),('shared',0,48)]):
            row = measure(i,mode,rows)
            self.assertEqual((row['pair'],row['verified']),(rel,absolute))
