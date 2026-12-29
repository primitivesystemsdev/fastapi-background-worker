"""Replay one approved synthetic job across fresh Python processes."""

import hashlib
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory


class RestartTest(unittest.TestCase):
    def test_lost_reply(self):
        directory = self.enterContext(TemporaryDirectory())
        database = str(Path(directory).resolve() / "private queue.sqlite")

        root = Path(__file__).resolve().parent

        def invoke(*args, project=root, error=None):
            result = subprocess.run(
                [sys.executable, *args], cwd=project,
                env={**os.environ, "REPORT_DB": database},
                capture_output=True, text=True, timeout=30,
            )
            if error:
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(error, result.stderr)
                return
            self.assertEqual(result.returncode, 0, result.stderr)
            if project == root and not {"--save-receipt", "--save-csv"}.intersection(args):
                print(result.stdout.strip(), flush=True)
            return result.stdout.splitlines()

        def worker(action):
            return invoke("-EBS", "-m", "report_jobs", action, database)

        worker("init")
        saved = Path(directory) / "march receipt.json"
        export = ("--save-receipt", str(saved))
        csv = Path(directory) / "invoice match.csv"
        download = ("--save-csv", str(csv))
        before = Path(database).read_bytes()
        invoke("-B", "demo.py", "approve", "march", *download, error="GET only")
        invoke("-B", "demo.py", "approve", "march", *export, error="GET only")
        self.assertEqual(Path(database).read_bytes(), before)
        self.assertFalse(saved.exists())
        self.assertEqual(invoke("-B", "demo.py", "approve", "march"),
                         ["POST /reports/march 202 (reply body discarded)"])
        self.assertEqual(invoke("-B", "demo.py", "receipt", "march"), ["GET /reports/march pending"])

        invoke("-B", "demo.py", "finish", "march", *download, error="GET only")
        invoke("-B", "demo.py", "receipt", "march", *download, error="pending. No file saved")
        self.assertFalse(csv.exists())
        invoke("-B", "demo.py", "receipt", "march", *export, error="pending. No file saved")
        self.assertFalse(saved.exists())

        # A missing receipt is not permission to approve another request.
        before = Path(database).read_bytes()
        invoke("-B", "demo.py", "receipt", "april", error="GET /reports/april 404. Stop")
        self.assertEqual(Path(database).read_bytes(), before)

        # A later checkout can read the receipt but its worker will skip this job.
        edited = Path(directory) / "edited"
        (edited / "report_jobs").mkdir(parents=True)
        for name in ("app.py", "demo.py", "report_jobs/__init__.py", "report_jobs/__main__.py",
                     "report_jobs/jobs.py", "report_jobs/routes.py", "report_jobs/calculation.py"):
            copyfile(root / name, edited / name)
        with (edited / "report_jobs/calculation.py").open("a") as source:
            source.write("\n# changed revision\n")
        invoke("-B", "demo.py", "receipt", "march", project=edited, error="Run the original worker")
        invoke("-B", "demo.py", "approve", "april", project=edited, error="calculation.py changed")

        invoke("-EBS", "-m", "report_jobs", "work", database, project=edited,
               error="another calculation revision")
        self.assertEqual(invoke("-B", "demo.py", "receipt", "march"), ["GET /reports/march pending"])
        worker("work")
        expected = ["GET /reports/march succeeded", '{"minimumInvoices": 2}']
        for project in (root, edited):
            self.assertEqual(invoke("-B", "demo.py", "receipt", "march", project=project), expected)
        before = Path(database).read_bytes()
        invoke("-B", "demo.py", "receipt", "march", *download)
        self.assertEqual(csv.read_bytes(), b"payment_cents,matched,minimum_invoices\r\n125,yes,2\r\n")
        if os.name == "posix":
            self.assertEqual(csv.stat().st_mode & 0o077, 0)
        csv.write_bytes(b"keep this file")
        invoke("-B", "demo.py", "receipt", "march", *download, error="File already exists")
        self.assertEqual(csv.read_bytes(), b"keep this file")
        invoke("-B", "demo.py", "receipt", "march", *export)
        self.assertEqual(json.loads(saved.read_bytes()), {
            "id": "march", "state": "succeeded", "result": {"minimumInvoices": 2},
            "revision": hashlib.sha256((root / "report_jobs/calculation.py").read_bytes()).hexdigest(),
            "inputSha256": hashlib.sha256(b'{"invoices":[50,75],"payment":125}').hexdigest(),
        })
        if os.name == "posix":
            self.assertEqual(saved.stat().st_mode & 0o077, 0)
        saved.write_bytes(b"keep this file")
        invoke("-B", "demo.py", "receipt", "march", *export, error="File already exists")
        self.assertEqual(saved.read_bytes(), b"keep this file")
        self.assertEqual(Path(database).read_bytes(), before)
        self.assertEqual(worker("work"), ["No pending jobs for this calculation revision."])

    def test_starter_help_without_site_packages(self):
        result = subprocess.run(
            [sys.executable, "-ISB", "demo.py", "--help"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        for term in ("POST", "GET", "REPORT_DB", "march"):
            self.assertIn(term, result.stdout)


if __name__ == "__main__":
    unittest.main()
