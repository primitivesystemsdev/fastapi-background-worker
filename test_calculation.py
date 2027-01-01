"""Check this starter's calculation with a synthetic request and a known answer."""

import asyncio
import hashlib
import subprocess
import sys
import unittest
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from report_jobs.jobs import Jobs, encode
from report_jobs.routes import Batch, reports

# In a disposable copy, pair your request model with the edited calculation.py.
MODEL = Batch
REQUEST = {"invoices": [50, 75], "payment": 125}
EXPECTED = {"minimumInvoices": 2}


async def _stop_trial(start):
    # Cancellation of the trial must not interrupt process creation.
    while not start.done():
        with suppress(asyncio.CancelledError):
            await asyncio.shield(start)
    if start.cancelled():
        return
    child = start.result()
    if child.returncode is None:
        with suppress(ProcessLookupError):
            child.kill()
    # Another cancellation can interrupt wait(). Reap before removing the queue.
    while True:
        try:
            await child.wait()
            return
        except asyncio.CancelledError:
            continue


async def _run_trial(args, cwd):
    start = asyncio.create_task(asyncio.create_subprocess_exec(*args, cwd=cwd))
    try:
        child = await asyncio.shield(start)
        await child.wait()
    except BaseException as original:
        if start.done() and (start.cancelled() or start.exception() is not None):
            raise  # No process handle was returned.
        # Runner shutdown may cancel a newly queued cleanup task before it runs.
        try:
            await _stop_trial(start)
        except Exception as error:
            original.add_note(f"Trial worker cleanup failed ({type(error).__name__}).")
        raise
    if child.returncode:
        raise subprocess.CalledProcessError(child.returncode, args)


class CalculationTest(unittest.IsolatedAsyncioTestCase):
    async def test_saved_report(self):
        root = Path(__file__).resolve().parent
        directory = self.enterContext(TemporaryDirectory())
        database = Path(directory).resolve() / "trial.sqlite"
        jobs = Jobs(database)
        jobs.init()
        approved_input = encode(MODEL.model_validate(REQUEST).model_dump())
        answer = encode(EXPECTED)
        url = "/api/reports/trial"

        def client(owner, *, allow=False):
            def approved(user, key, revision, batch):
                return (
                    allow and user == 7 and key == "trial"
                    and revision == jobs.revision and encode(batch) == approved_input
                )

            app = FastAPI()
            app.include_router(
                reports(database, lambda: owner, approved, batch_model=MODEL), prefix="/api"
            )
            return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

        async with client(7, allow=True) as api:
            self.assertEqual((await api.post(url, json=REQUEST)).status_code, 202)

        # Recover without the POST response body or a second approval.
        receipt = {
            "id": "trial",
            "state": "pending",
            "revision": jobs.revision,
            "inputSha256": hashlib.sha256(approved_input.encode()).hexdigest(),
        }
        async with client(7) as api:
            pending = await api.get(url)
            self.assertEqual(pending.status_code, 200)
            self.assertEqual(pending.json(), receipt)

        async with asyncio.timeout(120):
            await _run_trial(
                [sys.executable, "-EBS", "-m", "report_jobs", "work", str(database)],
                cwd=root,
            )
        async with client(8) as api:
            self.assertEqual((await api.get(url)).status_code, 404)
        async with client(7) as api:
            saved = await api.get(url)
            self.assertEqual(saved.status_code, 200)
            record = saved.json()
            result = record.pop("result", None)
            self.assertEqual(record, {**receipt, "state": "succeeded"})
            self.assertIsInstance(result, dict)
            self.assertEqual(encode(result), answer)


class TrialShutdownTest(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_during_startup_reaps_the_worker(self):
        started, release = asyncio.Event(), asyncio.Event()
        spawn = asyncio.create_subprocess_exec
        child = None

        async def delayed_start(*args, **kwargs):
            nonlocal child
            child = await spawn(*args, **kwargs)
            started.set()
            await release.wait()  # The process exists before the caller gets its handle.
            return child

        with patch.object(asyncio, "create_subprocess_exec", delayed_start):
            task = asyncio.create_task(_run_trial(
                [sys.executable, "-EBS", "-c", "import time; time.sleep(30)"], cwd=None,
            ))
            try:
                async with asyncio.timeout(10):
                    await started.wait()
                    self.assertIsNone(child.returncode)
                    task.cancel("first")
                    await asyncio.sleep(0)
                    task.cancel("again")
                    release.set()
                    with self.assertRaises(asyncio.CancelledError) as caught:
                        await task
                    self.assertEqual(caught.exception.args, ("first",))
                    self.assertIsNotNone(child.returncode)
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task
                if child is not None and child.returncode is None:
                    with suppress(ProcessLookupError):
                        child.kill()
                    await child.wait()
