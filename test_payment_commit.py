"""An app transaction and a separate worker queue. All data is disposable."""

import asyncio
import json
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import Depends, FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from handoff import RECEIPT_RESPONSES, SUBMIT_RESPONSES, ReportHandoff
from report_jobs.jobs import Jobs, encode
from report_jobs.routes import Key


def payment_app(open_payments, queue, current_owner):
    """Supply fresh payment connections and an authenticated integer owner."""
    app = FastAPI()

    def approved(owner, key, revision, batch):
        with closing(open_payments()) as db:
            return db.execute(
                """SELECT 1 FROM payments WHERE owner=? AND id=? AND requested=1
                   AND granted=1 AND revision=? AND snapshot=?""",
                (owner, key, revision, encode(batch)),
            ).fetchone() is not None

    reports = ReportHandoff(queue, approved)

    def snapshot(owner, key, *, request=False):
        if type(owner) is not int or not 0 < owner < 2**63:
            raise HTTPException(403)
        with closing(open_payments()) as db, db:
            if request:
                # Record intent once. This flag is never proof of queue acceptance.
                db.execute(
                    """UPDATE payments SET requested=1 WHERE owner=? AND id=?
                       AND granted=1 AND requested=0""",
                    (owner, key),
                )
            row = db.execute(
                "SELECT revision, snapshot, granted, requested FROM payments WHERE owner=? AND id=?",
                (owner, key),
            ).fetchone()
            if row is None:
                raise HTTPException(404)
            revision, payload, granted, requested = row
            if request and (granted != 1 or revision != reports.jobs.revision):
                raise HTTPException(403)
            if requested != 1:
                raise HTTPException(404)
        return owner, key, revision, json.loads(payload)

    @app.post("/payments/{key}/match", responses=SUBMIT_RESPONSES)
    def request_match(key: Key, owner=Depends(current_owner)):
        try:
            saved = snapshot(owner, key, request=True)
            # Outside the transaction. Even a return expression inside "with"
            # runs before the context manager attempts to commit.
            return reports.submit(*saved)
        except sqlite3.Error:
            raise HTTPException(503, "Payment database unavailable.") from None

    @app.get("/payments/{key}/match", responses=RECEIPT_RESPONSES)
    def read_match(key: Key, owner=Depends(current_owner)):
        try:
            return reports.receipt(*snapshot(owner, key))
        except sqlite3.Error:
            raise HTTPException(503, "Payment database unavailable.") from None

    return app


class CommitTest(unittest.IsolatedAsyncioTestCase):
    async def test_commit_before_submit(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        payments, queue = directory / "payments.sqlite", directory / "queue.sqlite"
        reviewed = "c30f883cd0d825adebbfa73f635be3e89ac3d5fa3bfb42c727e70d6f8bd30407"
        batch = {"invoices": [50, 75], "payment": 125}
        with closing(sqlite3.connect(payments)) as db, db:
            db.execute("PRAGMA journal_mode=DELETE")
            db.execute("""CREATE TABLE payments(
                owner INTEGER, id TEXT, revision TEXT, snapshot TEXT,
                granted INTEGER, requested INTEGER, PRIMARY KEY(owner, id))""")
            # Only the operator fixture sets this grant. Never change the snapshot.
            db.execute("INSERT INTO payments VALUES(1, 'march', ?, ?, 1, 0)", (reviewed, encode(batch)))
        jobs = Jobs(queue)
        jobs.init()

        def open_payments():
            # No waiting in the test. A held read lock forces commit to fail.
            return sqlite3.connect(payments.as_uri() + "?mode=rw", uri=True, timeout=0)

        def client(identity):
            def test_owner():
                if identity is None:
                    raise HTTPException(401)
                return identity

            app = payment_app(open_payments, queue, test_owner)
            return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

        url = "/payments/march/match"
        async with client(None) as api:
            self.assertEqual((await api.post(url)).status_code, 401)
        async with client(True) as api:
            self.assertEqual((await api.post(url)).status_code, 403)
        async with client(1) as api:
            with closing(open_payments()) as reader:
                reader.execute("BEGIN")
                reader.execute("SELECT * FROM payments").fetchone()
                self.assertEqual((await api.post(url)).status_code, 503)
            self.assertIsNone(jobs.read(1, "march"))
            with closing(open_payments()) as db:
                self.assertEqual(db.execute("SELECT requested FROM payments").fetchone(), (0,))

            # Simulate an unavailable queue after the business commit.
            offline = queue.rename(directory / "offline.sqlite")
            self.assertEqual((await api.post(url)).status_code, 503)
            self.assertFalse(queue.exists())
            with closing(open_payments()) as db:
                self.assertEqual(db.execute("SELECT requested FROM payments").fetchone(), (1,))
            offline.rename(queue)
            self.assertEqual((await api.get(url)).status_code, 404)
            # Operator verified the original queue and the grant is still active.
            self.assertEqual((await api.post(url)).status_code, 202)  # Lose the reply.

        with closing(open_payments()) as db, db:
            db.execute("UPDATE payments SET granted=0")
        async with client(1) as api:
            self.assertEqual((await api.post(url)).status_code, 403)
            self.assertEqual((await api.get(url)).json()["state"], "pending")
        await asyncio.to_thread(
            subprocess.run, [sys.executable, "-EBS", "-m", "report_jobs", "work", str(queue)],
            cwd=Path(__file__).resolve().parent, check=True, timeout=15,
        )
        async with client(1) as api:
            self.assertEqual((await api.get(url)).json()["result"], {"minimumInvoices": 2})
        async with client(2) as api:
            self.assertEqual((await api.get(url)).status_code, 404)
        self.assertFalse(jobs.work_one())


if __name__ == "__main__":
    unittest.main()
