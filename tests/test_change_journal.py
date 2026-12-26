"""Check clean portability and an actual process exit between intent and response."""
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.change_adapter import Target
from quality_engine.change_demo import shop, target
from quality_engine.change_run import run, verify


class DurableChanges(TestCase):
    def test_full_clean_snapshot_and_resume(self):
        spec, oracle = shop()
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/"run"
            for stage in (False, True):
                result = run(spec, oracle, [target("stable")], folder, budget=24,
                             stop_after=None if stage else 6, resume=stage)
                self.assertEqual(result["verdict"], "PASS" if stage else "PAUSED")
                self.assertFalse(list(folder.glob("*.sqlite-*")))
                with closing(sqlite3.connect((folder/"observations.sqlite").as_uri()+"?mode=ro",
                                             uri=True)) as db:
                    self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("delete",))
                    self.assertEqual(db.execute("PRAGMA quick_check").fetchone(), ("ok",))
            self.assertEqual(verify(folder)[1], result)
            self.assertFalse(list(folder.glob("*.sqlite-*")))

    def test_abrupt_action_exit_never_automatically_retries(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/"interrupted"
            child = """
import os, sys
from quality_engine.change_adapter import Target
from quality_engine.change_demo import shop, target
from quality_engine.change_run import run
t = target("stable")
def call(job, limit):
    reply = t.call(job, limit)
    if job["op"] == "action":
        os._exit(43)
    return reply
run(*shop(), [Target(t.build, t.version, call)], sys.argv[1], budget=24)
"""
            p = subprocess.run([sys.executable, "-B", "-E", "-s", "-c", child, str(folder)],
                               cwd=Path(__file__).resolve().parents[1],
                               timeout=60, capture_output=True)
            self.assertEqual(p.returncode, 43, p.stderr)
            invoked = []
            t = target("stable")
            unsafe = Target(t.build, t.version, lambda job, limit: invoked.append(job))
            for action in (lambda: verify(folder), lambda: run(*shop(), [unsafe], folder,
                                                               budget=24, resume=True)):
                with self.assertRaises(ValueError):
                    action()
            self.assertFalse(invoked)
            self.assertFalse((folder/"final").exists())
