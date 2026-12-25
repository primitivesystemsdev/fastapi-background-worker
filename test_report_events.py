"""Real ASGI app and temporary queue, fake clock. No browser, listener or network."""

import asyncio
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import get_ident
from unittest.mock import Mock, patch

from fastapi import Depends, FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from handoff import ReportHandoff
from report_events import report_events
from report_jobs.jobs import REVISION, Jobs

OWNER, OTHER = 1, 2
MATCH = {"invoices": [50, 75], "payment": 125}
URL = "/payments/march/events"
PENDING, SUCCEEDED, EXPIRED, UNAVAILABLE = (
    b"event: report\ndata: " + state + b"\n\n"
    for state in (b"pending", b"succeeded", b"expired", b"unavailable")
)


class ReportEventsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "reports.sqlite"
        self.jobs = Jobs(self.path)
        self.jobs.init()
        # Saved before the restart. The app below uses a new handoff.
        self.before = ReportHandoff(self.path, lambda *_: True)
        self.before.submit(OWNER, "march", REVISION, MATCH)

        self.user = OWNER  # Stands in for the host's authenticated session.
        self.records = {(user, "march"): (REVISION, MATCH) for user in (OWNER, OTHER)}
        self.approved = Mock(return_value=False)
        reports = ReportHandoff(self.path, self.approved)
        receipt = reports.receipt
        self.reads, self.threads, self.naps = [], set(), []
        self.clock = self.read_time = 0
        self.on_nap = lambda: None

        def spy(*record):
            self.reads.append(record)
            self.threads.add(get_ident())
            self.clock += self.read_time
            return receipt(*record)

        async def nap(seconds):
            self.naps.append(seconds)
            self.clock += seconds
            self.on_nap()

        reports.receipt = spy
        self.enterContext(patch("report_events.sleep", nap))
        self.enterContext(patch("report_events.monotonic", lambda: self.clock))

        self.app = FastAPI()

        def payment(key: str):
            record = self.records.get((self.user, key))
            if record is None:
                raise HTTPException(404)
            return self.user, key, *record

        @self.app.get("/payments/{key}/events")
        async def events(record=Depends(payment)):
            return await report_events(reports, *record)

        self.api = AsyncClient(transport=ASGITransport(app=self.app), base_url="http://test")
        self.addAsyncCleanup(self.api.aclose)

    def sql(self, statement, *params):
        with self.jobs.connect() as db, db:
            db.execute(statement, params)

    async def get(self, status=200, url=URL):
        self.reads.clear()
        self.naps.clear()
        reply = await self.api.get(url)
        self.assertEqual(reply.status_code, status)
        if status == 200:
            self.assertEqual(reply.headers["content-type"], "text/event-stream; charset=utf-8")
            self.assertEqual(reply.headers["cache-control"], "private, no-store")
            self.assertEqual(reply.headers["x-accel-buffering"], "no")
        else:  # Failed on the first read, before any stream started.
            self.assertEqual(reply.headers["content-type"], "application/json")
            self.assertIn("no-store", reply.headers["cache-control"])
            self.assertEqual((len(self.reads), self.naps), (1, []))
        return reply.content

    async def test_already_succeeded(self):
        self.assertTrue(self.jobs.work_one())
        self.assertEqual(await self.get(), SUCCEEDED)
        self.assertEqual((len(self.reads), self.naps), (1, []))

    async def test_pending_then_succeeded(self):
        def work():
            if len(self.naps) == 2:
                self.assertTrue(self.jobs.work_one())

        self.on_nap = work
        self.assertEqual(await self.get(), PENDING * 2 + SUCCEEDED)
        self.assertEqual(len(self.reads), 3)

    async def test_expiry_is_bounded_and_read_only(self):
        saved = self.path.read_bytes()
        self.assertEqual(await self.get(), PENDING * 5 + EXPIRED)
        self.assertEqual(self.naps, [2] * 5)
        self.assertEqual(self.reads, [(OWNER, "march", REVISION, MATCH)] * 6)
        self.assertNotIn(get_ident(), self.threads)  # Never on the event loop.
        self.assertEqual(self.path.read_bytes(), saved)
        self.approved.assert_not_called()

    async def test_slow_reads_stop_at_the_window(self):
        self.read_time = 3
        self.assertEqual(await self.get(), PENDING * 2 + EXPIRED)
        self.assertEqual(len(self.reads), 3)

    async def test_owners_are_isolated(self):
        self.user = OTHER  # Same key and snapshot, but no receipt yet.
        await self.get(404)
        self.before.submit(OTHER, "march", REVISION, MATCH)
        self.assertTrue(self.jobs.work_request(OTHER, "march"))
        self.assertEqual(await self.get(), SUCCEEDED)
        self.user = OWNER  # Still pending, whatever the client claims.
        self.assertEqual(await self.get(url=f"{URL}?owner={OTHER}"), PENDING * 5 + EXPIRED)

    async def test_first_read_errors_keep_their_status(self):
        for changed in [("0" * 64, MATCH), (REVISION, {**MATCH, "invoices": [75, 50]})]:
            self.records[OWNER, "march"] = changed
            await self.get(409)
        self.records[OWNER, "march"] = REVISION, MATCH
        self.user = 0
        self.records[0, "march"] = REVISION, MATCH
        await self.get(403)
        self.user = OWNER
        self.sql("UPDATE app_jobs SET result='broken'")
        await self.get(500)
        self.path.rename(self.path.with_suffix(".moved"))
        await self.get(503)
        self.assertFalse(self.path.exists())

    async def test_failure_after_start_ends_once(self):
        for name, fail in [
            ("unreadable", lambda: self.sql("UPDATE app_jobs SET result='broken'")),
            ("mismatch", lambda: self.sql("UPDATE app_jobs SET revision='changed'")),
            ("missing", lambda: self.path.rename(self.path.with_suffix(".moved"))),
        ]:
            with self.subTest(name):
                self.sql("UPDATE app_jobs SET result=NULL, revision=?", REVISION)
                self.on_nap = fail
                self.assertEqual(await self.get(), PENDING + UNAVAILABLE)
                self.assertEqual(len(self.reads), 2)
        self.assertFalse(self.path.exists())

    async def test_disconnect_cancels_the_wait(self):
        waiting, sent = asyncio.Event(), []

        async def hang(_):
            waiting.set()
            await asyncio.Event().wait()

        async def receive():
            await waiting.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)

        scope = {
            "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1", "method": "GET", "scheme": "http", "path": URL,
            "raw_path": URL.encode(), "query_string": b"", "root_path": "", "headers": [],
            "client": ("test", 1), "server": ("test", 80),
        }
        with patch("report_events.sleep", hang):
            async with asyncio.timeout(5):  # Only reached if cancellation breaks.
                await self.app(scope, receive, send)
        self.assertEqual(b"".join(m.get("body", b"") for m in sent), PENDING)
        self.assertEqual(len(self.reads), 1)


if __name__ == "__main__":
    unittest.main()
