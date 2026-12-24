from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.offline import respond
from quality_engine.__main__ import main
from quality_engine.contracts import read, pretty
from quality_engine.exchange import advance, reply
from quality_engine.sovia import envelope


class Exchange(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)/'out'
        self.spec = read('examples/exchange.json')

    def test_loop_and_stale(self):
        r = advance(self.spec,self.root)
        self.assertEqual(r,advance(self.spec,self.root))
        for index in range(1,13):
            if r['status']!='PAUSED':
                break
            job = r['job']
            self.assertEqual(job['payload']['index'],index)
            self.assertNotIn('expect',str(job))
            self.assertEqual(r['costs']['calls'],index-1)
            answer = respond(job)
            r = advance(self.spec,self.root,answer)
            with self.assertRaises(ValueError):
                advance(self.spec,self.root,answer)
        self.assertEqual(r['status'],'HOLD')
        self.assertEqual(r['minimum']['reason'],'reproduced')
        self.assertEqual(r['minimum']['changes'],['left','right'])
        self.assertEqual(r['counts']['CANDIDATE'],1)
        self.assertTrue((self.root/'final/sovia.json').exists())

    def test_cli_rejects_wrong_job(self):
        args = ['exchange','examples/exchange.json','--out',str(self.root)]
        self.assertEqual(main(args),3)
        job = read(self.root/'jobs/1.json')
        answer = self.root/'response.json'
        answer.write_text(pretty(envelope('QE.OBSERVATION',dict(job_id='wrong',outcome={}))))
        self.assertEqual(main(args+['--answer',str(answer)]),2)
        answer.write_text(pretty(respond(job)))
        self.assertEqual(main(args+['--answer',str(answer)]),3)
        self.assertTrue((self.root/'jobs/2.json').exists())
        with self.assertRaises(ValueError):
            reply(job,dict(status='error',value={}))
        with self.assertRaises(ValueError):
            reply(job,dict(status='ok',value={},command='arbitrary'))

    def test_baseline_rejected(self):
        r = advance(self.spec,self.root)
        out = advance(self.spec,self.root,reply(r['job'],{'status':'rejected'}))
        self.assertEqual(out['reason'],'baseline_unavailable')
        self.assertEqual(out['costs']['calls'],1)
