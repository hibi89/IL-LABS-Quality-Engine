from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.__main__ import main
from quality_engine.campaign import audit,plan
from quality_engine.campaign_report import export
from quality_engine.contracts import pretty,read
from quality_engine.exchange import advance
from quality_engine.journal import journal
from quality_engine.local_demo import registered
from quality_engine.receipt import verify_run


def inventory(folder):
    return {p.relative_to(folder):(sha256(p.read_bytes()).hexdigest(),p.stat().st_mtime_ns)
            for p in folder.rglob('*') if p.is_file()}


class Evidence(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/'한글 검증'
        self.spec,self.adapter = registered('integer-study',budget=30)

    def test_checkpoints_read_only(self):
        for stop in (9,None):
            result = audit(self.spec,self.adapter,self.root,resume=stop is None,stop_after=stop)
            folder = export(self.root,result)
            before = inventory(self.root)
            response = verify_run(self.root)
            self.assertEqual(response['state'],result['status'])
            self.assertEqual(response['section'],folder.name)
            self.assertEqual(response['calls'],result['costs']['calls'])
            with redirect_stdout(StringIO()):
                self.assertEqual(main(['verify-run',str(self.root)]),0)
            self.assertEqual(before,inventory(self.root))
        copied = self.root.parent/'receipt'
        shutil.copytree(self.root,copied)
        self.assertEqual(response,verify_run(copied))

    def test_artifacts_checkpoint_and_db(self):
        result = audit(self.spec,self.adapter,self.root,stop_after=6)
        folder = export(self.root,result)
        for path in (folder/'report.html',folder/'sovia.json',folder/'cases.csv',
                     folder/'report.json',self.root/'plan.json'):
            before = path.read_bytes()
            path.write_bytes(before+b' ')
            with self.assertRaises(ValueError):
                verify_run(self.root)
            path.write_bytes(before)
        data = read(folder/'report.json')
        data['next_job']['request']['index'] += 1
        (folder/'report.json').write_text(pretty(data),encoding='utf8',newline='\n')
        with self.assertRaisesRegex(ValueError,'inconsistent pause'):
            verify_run(self.root)
        (folder/'report.json').write_text(pretty(result),encoding='utf8',newline='\n')
        self.assertEqual(verify_run(self.root)['calls'],6)
        db = sqlite3.connect(self.root/'observations.sqlite')
        with db:
            db.execute('DELETE FROM calls WHERE id=6')
        db.close()
        with self.assertRaises(ValueError):
            verify_run(self.root)

    def test_exchange_and_lock(self):
        r = advance(read('examples/exchange.json'),self.root)
        self.assertEqual(verify_run(self.root)['section'],'jobs')
        job = self.root/'jobs/1.json'
        job.write_text(pretty(r['job']|dict(checksum='bad')),encoding='utf8')
        with self.assertRaises(ValueError):
            verify_run(self.root)
        other = self.root/'second'
        result = audit(self.spec,self.adapter,other)
        export(other,result)
        spec,_ = plan(self.spec,self.adapter)
        with journal(other,spec,resume=True):
            with self.assertRaises(ValueError):
                verify_run(other)
        (other/'final/cases.csv').unlink()
        with self.assertRaises(ValueError):
            verify_run(other)

    def test_stateful_units_and_estimate(self):
        result = audit(*registered('timeline-fixed',budget=100),self.root)
        export(self.root,result)
        receipt = verify_run(self.root)
        self.assertEqual(receipt['calls'],46)
        self.assertEqual(receipt['checked_records'],20)
        args = ['estimate','--blocks','20','--dimension','6','--budget','660',
                '--training','20','--out',str(self.root/'estimate')]
        with redirect_stdout(StringIO()):
            self.assertEqual(main(args),0)
        report = read(self.root/'estimate/estimate.json')
        self.assertEqual((report['mean95'],report['chance95']),(683,770))
