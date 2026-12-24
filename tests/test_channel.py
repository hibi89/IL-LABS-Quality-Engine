from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.external import respond as paired
from examples.offline import respond
from quality_engine.contracts import canonical,decode_json,read
from quality_engine.exchange import advance,reply,stream
from quality_engine.receipt import verify_run
from quality_engine.sovia import consume


class Duplex:
    """Inject only the current observation. No knowledge of future requests."""
    def __init__(self,respond):
        self.respond = respond
        self.messages = []
        self.outstanding = False

    def write(self,raw):
        assert raw.endswith(b'\n') and not self.outstanding
        self.messages.append(decode_json(raw))
        self.outstanding = True
        return len(raw)

    def flush(self):
        pass

    def readline(self,limit):
        assert self.outstanding and limit==1_000_001
        self.outstanding = False
        return canonical(self.respond(self.messages[-1]))+b'\n'


class OfflineStream(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'run'
        self.spec = read('examples/external.json')

    def test_eof_file_and_stream_are_interchangeable(self):
        output = BytesIO()
        self.assertEqual(stream(self.spec,self.root,BytesIO(),output),3)
        first = decode_json(output.getvalue())
        self.assertEqual(first,read(self.root/'jobs/1.json'))
        self.assertEqual(verify_run(self.root)['calls'],0)
        answer = paired(first)
        result = advance(self.spec,self.root,answer)
        self.assertEqual(result['job']['payload']['index'],2)
        before = verify_run(self.root)
        with self.assertRaises(ValueError):
            stream(self.spec,self.root,BytesIO(canonical(answer)+b'\n'),BytesIO())
        self.assertEqual(before,verify_run(self.root))
        pipe = Duplex(paired)
        self.assertEqual(stream(self.spec,self.root,pipe,pipe),1)
        self.assertEqual([m['payload']['index'] for m in pipe.messages[:-1]],list(range(2,16)))
        self.assertTrue(all(set(job['payload']['request'])=={'index','input'} for job in pipe.messages[:-1]))
        final = verify_run(self.root)
        self.assertEqual(final['calls'],15)
        self.assertFalse(consume(pipe.messages[-1],plan_id=final['plan_id'])['may_release'])
        report = read(self.root/'final/report.json')
        self.assertEqual(report['pairs']['declared'],'FAIL')
        self.assertEqual(report['pairs']['reproduction']['changes'],['left','right'])
        self.assertEqual(len(report['pairs']['reproduction']['reused']),2)
        replay = Duplex(lambda j:self.fail('duplicate request'))
        self.assertEqual(stream(self.spec,self.root,replay,replay),1)
        self.assertEqual(replay.messages,[pipe.messages[-1]])

    def test_malformed_input_keeps_job(self):
        root = self.root
        pending = advance(self.spec,root)
        answer = canonical(paired(pending['job']))
        for line in (b'\xff\n',b'{"a":1,"a":2}\n',b'NaN\n',b'1e999\n',b'[]\n',answer,
                     b' '*1_000_000+b'\n',b'{"payload":{}}\n'):
            with self.assertRaises(ValueError):
                stream(self.spec,root,BytesIO(line),BytesIO())
            self.assertEqual(verify_run(root)['calls'],0)
        self.assertEqual(advance(self.spec,root),pending)

    def test_configuration_frozen_no_instructions(self):
        for key,value in [('command','not-code'),('reuse_controls','yes'),('cross_check',True),
                          ('pairs',{'declared':'reverse','infer':True,'reserve':6}),
                          ('pairs',{'declared':['bad-axis'],'infer':True,'reserve':6})]:
            spec = deepcopy(self.spec)
            spec['analysis'][key] = value
            with self.assertRaises(ValueError):
                advance(spec,self.root)
            self.assertFalse(self.root.exists())
        r = advance(self.spec,self.root)
        for key,value in [('reuse_controls',False),('pairs',{'declared':['right'],'infer':False,'reserve':6})]:
            spec = deepcopy(self.spec)
            spec['analysis'][key] = value
            with self.assertRaises(ValueError):
                advance(spec,self.root,paired(r['job']))
        self.assertEqual(verify_run(self.root)['calls'],0)

    def test_numeric_interventions_stay_label_free(self):
        spec = self.spec|dict(rows=[dict(n=10,flag=False)],dimension=2,screen=4,budget=30,
                              analysis=dict(numeric_axes=1,cross_check=True,pairs=None,reuse_controls=False))
        def compute(job):
            n = job['payload']['request']['input']['n']
            return reply(job,dict(status='ok',value={'sum':2*n+int(n==18)}))
        pipe = Duplex(compute)
        self.assertEqual(stream(spec,self.root,pipe,pipe),1)
        r = read(self.root/'final/report.json')
        self.assertEqual(r['intervention']['flagged_inputs'],1)
        self.assertEqual(r['minimum']['reason'],'reproduced')
        self.assertIn('intervention',r['costs']['phases'])
        self.assertEqual(verify_run(self.root)['calls'],len(pipe.messages)-1)

    def test_v1_replay(self):
        pipe = Duplex(respond)
        self.assertEqual(stream(read('examples/exchange.json'),self.root,pipe,pipe),1)
        self.assertEqual(verify_run(self.root)['calls'],10)
        self.assertEqual(len(pipe.messages),11)
        self.assertEqual(pipe.messages[-1]['kind'],'SOVIA.QA.RESULT')
