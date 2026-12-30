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


def _stop_submitter(database, when):
    """Child process only. Exit without cleanup or a reply at either side of COMMIT."""
    from contextlib import contextmanager

    from demo import BATCHES, REVIEWED
    from report_jobs.jobs import Jobs

    def stop_before_commit(statement):
        # SQLite traces the statement just before executing it.
        if statement == "COMMIT":
            os._exit(71)

    class InterruptedJobs(Jobs):
        @contextmanager
        def connect(self, mode="rw"):
            with super().connect(mode) as db:
                db.set_trace_callback(stop_before_commit)
                yield db

    jobs = InterruptedJobs(database) if when == "before" else Jobs(database)
    if jobs.revision != REVIEWED:
        raise SystemExit("Restore the reviewed calculation for this trial.")
    Jobs(database).init()  # Refuses any existing queue.
    jobs.submit(1, "march", BATCHES["march"])
    os._exit(72)


class QueueRestartTest(unittest.TestCase):
    """Exercise the queue boundary without HTTP, a listening port or site packages."""

    def test_commit(self):
        from demo import REVIEWED
        from report_jobs.jobs import Jobs

        root = Path(__file__).resolve().parent
        tmp = Path(self.enterContext(TemporaryDirectory())).resolve()
        child = "import sys, test_restart; test_restart._stop_submitter(*sys.argv[1:])"
        for when, code in (("before", 71), ("after", 72)):
            database = tmp / f"{when} commit.sqlite"
            stopped = subprocess.run(
                [sys.executable, "-EBS", "-c", child, str(database), when],
                cwd=root, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(stopped.returncode, code, stopped.stderr)
            saved = Jobs(database).read(1, "march")
            if when == "before":
                self.assertIsNone(saved)
                print("Stopped before commit: no receipt.", flush=True)
                continue

            self.assertEqual(saved, {
                "id": "march", "state": "pending", "revision": REVIEWED,
                "inputSha256": hashlib.sha256(b'{"invoices":[50,75],"payment":125}').hexdigest(),
            })
            print("Stopped after commit: pending.", flush=True)
            worker = subprocess.run(
                [sys.executable, "-EBS", "demo.py", "finish", "march"],
                cwd=root, env={**os.environ, "REPORT_DB": str(database)},
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(worker.returncode, 0, worker.stderr)
            answer = Jobs(database).read(1, "march")
            self.assertEqual(answer, {**saved, "state": "succeeded", "result": {"minimumInvoices": 2}})
            print("After worker exit:", json.dumps(answer["result"]), flush=True)


class RestartTest(unittest.TestCase):
    def test_lost_reply(self):
        directory = self.enterContext(TemporaryDirectory())
        database = str(Path(directory).resolve() / "private queue.sqlite")

        root = Path(__file__).resolve().parent

        def invoke(*args, project=root, error=None, queue=database):
            result = subprocess.run(
                [sys.executable, *args], cwd=project,
                env={**os.environ, "REPORT_DB": queue},
                capture_output=True, text=True, timeout=30,
            )
            if error:
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(error, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                return
            self.assertEqual(result.returncode, 0, result.stderr)
            if project == root and not {"--save-receipt", "--save-csv", "--check-csv"}.intersection(args):
                print(result.stdout.strip(), flush=True)
            return result.stdout.splitlines()

        def worker(action):
            return invoke("-EBS", "-m", "report_jobs", action, database)

        worker("init")
        saved = Path(directory) / "march receipt.json"
        export = ("--save-receipt", str(saved))
        csv = Path(directory) / "invoice match.csv"
        download = ("--save-csv", str(csv))
        check = ("--check-csv", str(csv))
        for action in ("approve", "finish"):
            invoke("-B", "demo.py", action, "march", *check, error="GET only")
        before = Path(database).read_bytes()
        invoke("-B", "demo.py", "approve", "march", *download, error="GET only")
        invoke("-B", "demo.py", "approve", "march", *export, error="GET only")
        self.assertEqual(Path(database).read_bytes(), before)
        self.assertFalse(saved.exists())
        if os.name == "posix":
            # Restoring a queue can leave group access that the worker refuses.
            path = Path(database)
            path.chmod(0o640)
            invoke("-B", "demo.py", "approve", "march", error="No POST sent. Other users")
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)
            path.chmod(0o600)
        self.assertEqual(invoke("-B", "demo.py", "approve", "march"),
                         ["POST /reports/march 202 (reply body discarded)"])
        # A new shell can point at an existing file that isn't the original queue.
        empty = Path(directory) / "empty.sqlite"
        empty.touch(mode=0o600)
        invoke("-B", "demo.py", "receipt", "march", queue=str(empty),
               error="GET /reports/march 503. Stop and check the original REPORT_DB")
        invoke("-B", "demo.py", "approve", "april", queue=str(empty),
               error="demo.py receipt april. Do not approve again.")
        self.assertEqual(empty.read_bytes(), b"")
        self.assertEqual(invoke("-B", "demo.py", "receipt", "march"), ["GET /reports/march pending"])

        invoke("-B", "demo.py", "finish", "march", *download, error="GET only")
        invoke("-B", "demo.py", "receipt", "march", *download, error="pending. No file saved")
        invoke("-B", "demo.py", "receipt", "march", *check, error="pending")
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
        invoke("-B", "demo.py", "receipt", "march", *check, error="original path")
        self.assertFalse(csv.exists())
        invoke("-B", "demo.py", "receipt", "march", *download)
        self.assertEqual(csv.read_bytes(), b"payment_cents,matched,minimum_invoices\r\n125,yes,2\r\n")
        if os.name == "posix":
            self.assertEqual(csv.stat().st_mode & 0o077, 0)
        # The save reply was lost. A successful GET alone cannot verify the file.
        original = csv.read_bytes()
        digest = hashlib.sha256(original).hexdigest()
        self.assertEqual(invoke("-B", "demo.py", "receipt", "march", *check),
                         [f"Verified CSV: {len(original)} bytes, SHA-256 {digest}"])
        self.assertEqual(csv.read_bytes(), original)
        changed = original.replace(b"125", b"126")
        csv.write_bytes(changed)
        invoke("-B", "demo.py", "receipt", "march", *check, error="CSV differs")
        self.assertEqual(csv.read_bytes(), changed)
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

    def test_keep_march_sample(self):
        from report_jobs.jobs import Jobs

        root = Path(__file__).resolve().parent
        folder = Path(self.enterContext(TemporaryDirectory())).resolve() / "march report"
        env = os.environ.copy()
        env.pop("REPORT_DB", None)

        def sample(**extra):
            return subprocess.run(
                [sys.executable, "-B", "try_march.py", str(folder)],
                cwd=root, env={**env, **extra}, capture_output=True, text=True, timeout=60,
            )

        blocked = sample(REPORT_DB=str(folder.parent / "original.sqlite"))
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("REPORT_DB is set", blocked.stderr)
        self.assertFalse(folder.exists())

        saved = sample()
        self.assertEqual(saved.returncode, 0, saved.stderr)
        self.assertEqual(saved.stdout.count("POST /reports/march 202"), 1)
        self.assertIn("GET /reports/march pending", saved.stdout)
        self.assertIn("Verified CSV", saved.stdout)
        csv = folder / "jobs.sqlite.march.csv"
        self.assertEqual(csv.read_bytes(), b"payment_cents,matched,minimum_invoices\r\n125,yes,2\r\n")
        database = folder / "jobs.sqlite"
        self.assertEqual(Jobs(database).read(1, "march")["result"], {"minimumInvoices": 2})
        before = (database.read_bytes(), csv.read_bytes())
        repeat = sample()
        self.assertNotEqual(repeat.returncode, 0)
        self.assertIn("Folder already exists", repeat.stderr)
        self.assertEqual(repeat.stdout, "")
        self.assertEqual((database.read_bytes(), csv.read_bytes()), before)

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
