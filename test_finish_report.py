"""Use two owners with the same request ID and input. No network listener."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from demo import BATCHES, REVIEWED
from report_jobs.jobs import Jobs

ROOT = Path(__file__).resolve().parent
MARCH = {"owner": 1, "id": "march", "revision": REVIEWED, "batch": BATCHES["march"]}


class FinishReportTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())).resolve() / "test queue.sqlite"
        self.jobs = Jobs(self.path)
        self.jobs.init()

    def finish(self, snapshot, *, work=False, error=False):
        args = [sys.executable, "-EBS", "finish_report.py", str(self.path)]
        if work:
            args.append("--work")
        result = subprocess.run(args, input=json.dumps(snapshot), cwd=ROOT,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 1 if error else 0, result.stderr)
        if error:
            self.assertEqual(result.stdout, "")
            self.assertNotIn("march", result.stderr)
        else:
            self.assertEqual(result.stderr, "")
        return result.stdout.strip()

    def demo(self, action):
        return subprocess.run(
            [sys.executable, "-EB", "demo.py", action, "march"], cwd=ROOT,
            env={**os.environ, "REPORT_DB": str(self.path)}, text=True,
            capture_output=True, check=True, timeout=15,
        ).stdout.splitlines()

    def test_receiver_exits_before_pickup(self):
        other = UUID(int=1)
        earlier = self.jobs.submit(other, "march", BATCHES["march"])
        self.assertEqual(self.demo("approve"), ["POST /reports/march 202 (reply body discarded)"])
        before = self.path.read_bytes()
        self.assertEqual(self.finish(MARCH), "pending")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.finish(MARCH, work=True), "succeeded")
        self.assertEqual(self.demo("receipt"), ['GET /reports/march succeeded', '{"minimumInvoices": 2}'])
        done = self.path.read_bytes()
        self.assertEqual(self.finish(MARCH, work=True), "succeeded")
        self.assertEqual(self.finish({**MARCH, "owner": str(other)}), "pending")
        self.assertEqual(self.jobs.read(other, "march"), earlier)
        self.assertEqual(self.path.read_bytes(), done)

    def test_demo_finish_only_picks_the_reviewed_batch(self):
        april = self.jobs.submit(1, "april", BATCHES["april"])
        other = self.jobs.submit(2, "march", BATCHES["march"])
        self.demo("approve")
        self.assertEqual(self.demo("receipt"), ["GET /reports/march pending"])
        self.assertEqual(self.demo("finish"), ["succeeded"])
        self.assertEqual(self.demo("receipt"), ['GET /reports/march succeeded', '{"minimumInvoices": 2}'])
        self.assertEqual(self.jobs.read(1, "april"), april)
        self.assertEqual(self.jobs.read(2, "march"), other)
        done = self.path.read_bytes()
        self.assertEqual(self.demo("finish"), ["succeeded"])
        self.assertEqual(self.path.read_bytes(), done)

    def test_demo_finish_refuses_a_different_batch(self):
        self.jobs.submit(1, "march", BATCHES["april"])
        before = self.path.read_bytes()
        with self.assertRaises(subprocess.CalledProcessError) as failed:
            self.demo("finish")
        self.assertIn("No matching receipt", failed.exception.stderr)
        self.assertEqual(self.path.read_bytes(), before)

    def test_stop_before_picking_up_other_work(self):
        self.jobs.submit(1, "march", BATCHES["march"])
        before = self.path.read_bytes()
        for change in ({"owner": 2}, {"owner": True}, {"owner": "1"}, {"id": "april"},
                       {"revision": "0" * 64}, {"batch": {"payment": 125, "invoices": [75, 50]}}):
            with self.subTest(change=change):
                self.finish({**MARCH, **change}, work=True, error=True)
        self.assertEqual(self.path.read_bytes(), before)
        self.path = self.path.with_name("missing.sqlite")
        self.finish(MARCH, work=True, error=True)
        self.assertFalse(self.path.exists())

    def test_pending_under_a_previous_revision(self):
        self.jobs.revision = "a" * 64
        self.jobs.submit(1, "march", BATCHES["march"])
        approved = {**MARCH, "revision": self.jobs.revision}
        self.assertEqual(self.finish(approved), "pending")
        self.finish(approved, work=True, error=True)
        self.assertEqual(self.jobs.read(1, "march")["state"], "pending")


if __name__ == "__main__":
    unittest.main()
