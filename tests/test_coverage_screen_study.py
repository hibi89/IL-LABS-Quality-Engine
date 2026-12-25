from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from examples import coverage_screen_study as study
from quality_engine.contracts import canonical, read


class Paired(TestCase):
    def test_observation_and_budget(self):
        rep = 14992
        plain = study.trial(rep,'mixed',126,'balanced')
        changing = study.trial(rep,'silent',126,'balanced')
        flat = study.trial(rep,'silent',126,'flat')
        self.assertEqual(plain['task_id'],changing['task_id'])
        self.assertEqual(flat['trace_id'],changing['trace_id'])
        self.assertEqual(changing['paid']+changing['training'],126)
        self.assertNotEqual(plain['trace_id'],changing['trace_id'])
        for mode in study.MODES:
            r = study.trial(rep,mode,238,'balanced')
            self.assertLessEqual(r['found'],r['reachable'])
            self.assertEqual(r['rejected']>0,mode=='gated')
        self.assertEqual(len(set(study.GRID)),len(study.GRID))

    def test_paired_reduced_and_incomplete(self):
        reps = [14990,14991]
        rows = [dict(rep=i,mode='mixed',budget=b,method=k,found=f,total=20,
                     first=None,at95=None,peak=2,reachable=20,rejected=0,wall_ns=20,
                     cpu_ns=1,training_ns=2,setup_ns=3,transfer_ns=None,pilot=0)
                for i in reps for b,k,f in [(126,'7',3),(126,'balanced',8),(180,'7',7)]]
        result = list(study.aggregate(rows,reps))
        target, = [r for r in result if r['method']=='balanced']
        self.assertEqual(target['delta'],25)
        self.assertEqual(target['saved_delta'],5)
        self.assertEqual(target['saved_half95'],0)
        self.assertEqual(target['at95_missing'],2)
        for bad in (rows[1:],rows+[rows[2]]):
            with self.assertRaises(ValueError):
                list(study.aggregate(bad,reps))

    def test_checkpoint_refuses_relabelled_or_stale(self):
        with TemporaryDirectory() as name:
            root = Path(name)
            rep = 14991
            grid = (('mixed',180,'7'),('mixed',180,'balanced'))
            def fake(i,mode,cap,key):
                return dict(rep=i,mode=mode,budget=cap,method=key,task_id=study.digest(study.task(i,mode)),
                            total=20,found=0,first=None,at95=None,reachable=20,training=20,
                            rejected=0,paid=160,trace_id='example')
            with patch.object(study,'GRID',grid),patch.object(study,'trial',fake):
                study.compute((root,rep,'code'))
                data = study.restore(root,rep,'code')
                self.assertEqual(len(data['rows']),2)
                with self.assertRaises(FileExistsError):
                    study.compute((root,rep,'code'))
                with self.assertRaises(ValueError):
                    study.restore(root,rep,'other')
                path = study.part(root,rep)
                obj = read(path)
                obj['data']['rows'][0]['paid'] -= 1
                path.write_bytes(canonical(obj))
                with self.assertRaises(ValueError):
                    study.restore(root,rep,'code')
                obj['id'] = study.digest(obj['data'])
                path.write_bytes(canonical(obj))
                with self.assertRaises(ValueError):
                    study.restore(root,rep,'code')
