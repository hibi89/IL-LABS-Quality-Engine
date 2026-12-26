from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from install_local import install
from quality_engine.contracts import read


class ChangeInstall(TestCase):
    def test_portable_demo_ci_and_manifest_integrity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/"검사 도구"
            files = install(root)
            out = root/"runs"/"first"
            self.assertIn("docs/V3.md", files)
            self.assertIn("examples/refund_reference.json", files)

            def execute(code, *args):
                child = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8",
                                        str(root/"qe_start.py"), *args], cwd=tmp,
                                       capture_output=True, timeout=240)
                self.assertEqual(child.returncode, code, child.stderr)
                return child.stdout

            execute(0, "--check")
            self.assertFalse((root/"runs").exists())
            execute(0, "--out", out)
            history = read(out/"history/history.json")
            self.assertEqual(history["cases"]["order.3"], ["regression", "fixed", "recurrence"])
            self.assertTrue(history["continuous"])
            self.assertEqual(history["release"], "NOT_AUTHORIZED")
            execute(2, "--out", out)
            self.assertEqual(read(out/"history/history.json"), history)
            for folder, status in (("01-detection",1), ("02-fix",0), ("03-return",1)):
                evidence = out/folder
                child = subprocess.run([sys.executable, "-B", "-E", "-s", "-X", "utf8", "-m",
                                        "quality_engine", "v3", "summary", str(evidence)], cwd=root,
                                       capture_output=True, encoding="utf8", timeout=60)
                self.assertEqual(child.returncode, status)
                self.assertFalse(child.stderr)
                self.assertEqual(child.stdout, (evidence/"final/ci.md").read_text(encoding="utf8"))
            path = root/"examples/change_walkthrough.py"
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), files["examples/change_walkthrough.py"])
            path.write_bytes(b"raise AssertionError()")
            execute(2, "--out", root/"changed")
            self.assertFalse((root/"changed").exists())
