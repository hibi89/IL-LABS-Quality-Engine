from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from examples.auto_demo import demo
from quality_engine.contracts import read


class Demo(TestCase):
    def test_saved_decisions_and_counts(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)/"routing"
            form,sparse=demo(root)
            self.assertEqual(form["decision"]["isolated_blocks"],[0])
            self.assertEqual(form["counts"]["FAIL"],1)
            self.assertEqual(sparse["decision"]["isolated_blocks"],[])
            self.assertGreater(sparse["decision"]["deep_calls"],0)
            self.assertGreater(sparse["decision"]["second_calls"],0)
            for r in (form,sparse):
                self.assertEqual(r["status"],"HOLD")
                final=root/r["run_id"]/"final"
                self.assertEqual(read(final/"report.json")["decision"],r["decision"])
                self.assertIn("자동 검사 전략",(final/"report.html").read_text(encoding="utf8"))
                self.assertLessEqual(r["costs"]["calls"],r["costs"]["budget"])
            with self.assertRaises(FileExistsError):
                list(demo(root))
