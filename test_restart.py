"""Replay one approved synthetic job across fresh Python processes."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class RestartTest(unittest.TestCase):
    def test_lost_reply(self):
        directory = self.enterContext(TemporaryDirectory())
        database = str(Path(directory).resolve() / "private queue.sqlite")

        def invoke(*args):
            result = subprocess.run(
                [sys.executable, *args], cwd=Path(__file__).resolve().parent,
                env={**os.environ, "REPORT_DB": database},
                check=True, stdout=subprocess.PIPE, text=True, timeout=30,
            )
            print(result.stdout.strip(), flush=True)
            return result.stdout.splitlines()

        def worker(action):
            return invoke("-EBS", "-m", "report_jobs", action, database)

        worker("init")
        self.assertEqual(invoke("-B", "demo.py", "approve", "march"),
                         ["POST /reports/march 202 (reply body discarded)"])
        self.assertEqual(invoke("-B", "demo.py", "receipt", "march"), ["GET /reports/march pending"])
        worker("work")
        self.assertEqual(invoke("-B", "demo.py", "receipt", "march"),
                         ["GET /reports/march succeeded", '{"minimumInvoices": 2}'])
        self.assertEqual(worker("work"), ["No pending jobs for this calculation revision."])


if __name__ == "__main__":
    unittest.main()
