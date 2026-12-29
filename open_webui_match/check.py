"""Exercise the OpenAPI contract in process with disposable payments and clients."""

import asyncio
import hashlib
import json
import subprocess
import sys
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from demo import BATCHES, REVIEWED
from invoice_tools import invoice_tools
from report_jobs.jobs import Jobs, encode
from .reader import saved_match_reader


class ReopenMatch(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = Path(self.enterContext(TemporaryDirectory())) / "reports.sqlite"
        self.jobs = Jobs(self.db)
        self.jobs.init()
        self.match = {"owner": 7, "id": "march", "revision": REVIEWED, "batch": BATCHES["march"]}
        self.snapshot = json.dumps(self.match).encode()
        self.rows = {}
        for owner, key in [(8, "march"), (7, "april"), (7, "march")]:
            batch = BATCHES[key]
            self.rows[owner, key] = SimpleNamespace(revision=REVIEWED, batch=batch)
            if (owner, key) != (7, "march"):
                self.jobs.submit(owner, key, batch)  # Two earlier approvals, still pending.

    @staticmethod
    def client(api):
        app = FastAPI()
        app.mount("/invoice-tools", api)
        return AsyncClient(
            transport=ASGITransport(app=app), base_url="http://demo.invalid/invoice-tools/",
            headers={"Authorization": "Bearer fixture-a"},
        )

    def reader(self, snapshot):
        return self.client(saved_match_reader(
            self.db, {"fixture-a": 7, "fixture-b": 8}.get,
            lambda owner, key: self.rows.get((owner, key)), BytesIO(snapshot),
        ))

    async def test_reopen_only_the_selected_match(self):
        def approved(owner, key, revision, batch):
            return dict(owner=owner, id=key, revision=revision, batch=batch) == self.match

        tools = invoice_tools(
            self.db, {"fixture-a": 7}.get,
            lambda owner, key: self.rows.get((owner, key)), approved=approved,
        )
        async with self.client(tools) as submitter:
            reply = await submitter.post("matches/march", json={})
            self.assertEqual(reply.status_code, 202)  # Close without using the receipt.

        before = self.db.read_bytes()
        async with self.reader(self.snapshot) as reader:
            paths = (await reader.get("openapi.json")).json()["paths"]
            self.assertEqual(list(paths), ["/matches/{key}"])
            self.assertEqual(list(paths["/matches/{key}"]), ["get"])
            operation = paths["/matches/{key}"]["get"]
            self.assertEqual(operation["operationId"], "read_invoice_match")
            self.assertEqual([p["name"] for p in operation["parameters"]], ["key"])
            self.assertEqual((await reader.get("matches/april")).status_code, 404)
            other = await reader.get("matches/march", headers={"Authorization": "Bearer fixture-b"})
            self.assertEqual(other.status_code, 404)
            pending = (await reader.get("matches/march")).json()
            self.assertEqual(pending, {
                "id": "march", "state": "pending", "revision": REVIEWED,
                "inputSha256": hashlib.sha256(encode(self.match["batch"]).encode()).hexdigest(),
            })
        self.assertEqual(self.db.read_bytes(), before)

        worker = Path(__file__).resolve().parents[1] / "finish_report.py"
        await asyncio.to_thread(
            subprocess.run, [sys.executable, "-EBS", worker, self.db, "--work"],
            input=self.snapshot, capture_output=True, timeout=15, check=True,
        )
        before = self.db.read_bytes()
        async with self.reader(self.snapshot) as reopened:
            result = await reopened.get("matches/march")
            self.assertEqual(result.json(), pending | {
                "state": "succeeded", "result": {"minimumInvoices": 2},
            })
            del self.rows[7, "march"]
            self.assertEqual((await reopened.get("matches/march")).status_code, 404)
        self.assertEqual(self.jobs.read(7, "april")["state"], "pending")
        self.assertEqual(self.jobs.read(8, "march")["state"], "pending")
        self.assertEqual(self.db.read_bytes(), before)
        print("march: pending after a lost reply, then 2 invoices. Both other requests stayed pending.")

    async def test_same_key_and_answer_do_not_identify_the_approved_batch(self):
        # Even if the current payment and queue agree, require the original invoice order.
        reordered = {"payment": 125, "invoices": [75, 50]}
        self.rows[7, "march"].batch = reordered
        self.jobs.submit(7, "march", reordered)
        self.assertTrue(self.jobs.work_request(7, "march"))
        self.assertEqual(self.jobs.read(7, "march")["result"], {"minimumInvoices": 2})
        async with self.reader(self.snapshot) as reader:
            self.assertEqual((await reader.get("matches/march")).status_code, 404)

    async def test_snapshot_required_before_mounting(self):
        with self.assertRaisesRegex(ValueError, "original approval"):
            self.reader(b"{}")


if __name__ == "__main__":
    unittest.main()
