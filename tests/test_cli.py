import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import subprocess
import sys

from quality_engine.contracts import read

ROOT = Path(__file__).resolve().parents[1]
PILOT = "examples/pilot.json"


class CommandTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.temp = Path(folder.name) / "측정 출력"

    def run_cli(self, *args, expected=0):
        result = subprocess.run([sys.executable, "-m", "quality_engine", *args], cwd=ROOT,
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)
        return result.stdout

    def test_demo_roundtrip_and_directory_guard(self):
        self.run_cli("demo", "--out", self.temp)
        for folder, rev, code in [("regression", "r4", 1), ("repaired", "r5", 0)]:
            sample = self.temp / folder
            dest = sample / "recheck"
            args = ("check", PILOT, sample / "observations.json", "--revision", rev, "--out", dest)
            self.run_cli(*args, expected=code)
            for filename in ["report.json", "report.html", "orbit.json"]:
                self.assertEqual((sample / filename).read_bytes(), (dest / filename).read_bytes())
            self.run_cli(*args, expected=2)

    def test_motion_export(self):
        self.run_cli("motion", "--intervals", "100", "--out", self.temp)
        with (self.temp / "motion.csv").open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 101)
        self.assertEqual(float(rows[-1]["position"]), 1)

    def test_plan_and_explicit_previous_runs(self):
        self.run_cli("plan", PILOT, "--out", self.temp)
        target = self.temp / "demo"
        self.run_cli("demo", "--out", target)
        self.assertEqual(read(self.temp / "jobs.json"), read(target / "jobs.json"))
        before = target / "regression" / "observations.json"
        batch = read(target / "repaired" / "observations.json")
        batch["runs"] = batch["runs"][-1:]
        latest = self.temp / "latest.json"
        latest.write_text(json.dumps(batch), encoding="utf-8")
        args = ("check", PILOT, latest, "--previous", before, "--revision", "r5")
        self.run_cli(*args, "--out", self.temp / "result")
        self.assertEqual(read(self.temp / "result" / "report.json"),
                         read(target / "repaired" / "report.json"))
        batch["source"] = "local"
        latest.write_text(json.dumps(batch), encoding="utf-8")
        invalid = self.temp / "invalid"
        self.run_cli(*args, "--out", invalid, expected=2)
        self.assertFalse(invalid.exists())

    def test_bad_input_does_not_create_report(self):
        file = self.temp.parent / "bad.json"
        file.write_text('{"schema": 1, "project": "bad", "matrix": {}}', encoding="utf-8")
        self.run_cli("plan", file, "--out", self.temp, expected=2)
        self.assertFalse(self.temp.exists())
