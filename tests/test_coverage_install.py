"""Run the documented workflow in the actual offline layout, away from the source."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from install_local import install
from quality_engine.contracts import read


class OfflineInstall(TestCase):
    def test_new_directory(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/"검사 도구"
            manifest = install(folder)
            self.assertEqual(manifest, read(folder/"manifest.json"))
            with self.assertRaises(FileExistsError):
                install(folder)
            for name, checksum in manifest.items():
                self.assertEqual(hashlib.sha256((folder/name).read_bytes()).hexdigest(), checksum)
            self.assertIn("examples/probe_flags.json", manifest)
            self.assertIn("examples/witness_orders.json", manifest)
            self.assertIn("examples/witness_policy.json", manifest)

            def run(module, *args):
                env = os.environ.copy()
                env.pop("PYTHONPATH", None)
                child = subprocess.run([sys.executable, "-B", "-s", "-m", module, *args],
                                       cwd=folder, env=env, capture_output=True, timeout=60)
                self.assertEqual(child.returncode, 0, child.stderr)

            q = "examples/coverage_flags.json"
            run("quality_engine", "design", q, "--out", "d")
            run("quality_engine", "audit-design", q, "d/plan.json", "--out", "a")
            run("examples.coverage_replay", q, "d/plan.json", "--out", "r")
            run("examples.coverage_replay", q, "d/plan.json", "--verify", "r")
            expect = ("--expect","examples/coverage_answers.json")
            run("quality_engine","coverage-jobs",q,"d/plan.json",*expect,"--out","j")
            self.assertEqual(read(folder/"j/jobs.json"),read(folder/"r/after/jobs.json"))
            run("quality_engine","coverage-check",q,"d/plan.json","r/after/observations.json",
                "--revision","after",*expect,"--out","review")
            self.assertEqual(read(folder/"review/report.json")["verdict"],"PASS")
            self.assertTrue(read(folder/"a/audit.json")["verified"])
            self.assertEqual(read(folder/"r/before/findings.json")["verdict"], "HOLD")
            self.assertEqual(read(folder/"r/after/findings.json")["verdict"], "PASS")
