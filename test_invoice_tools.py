"""Call the two tools in process, with synthetic owners, payments and permissions."""

import asyncio
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from demo import REVIEWED
from invoice_tools import invoice_tools
from report_jobs.jobs import Jobs, encode


class InvoiceToolsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = Path(self.enterContext(TemporaryDirectory())) / "reports.sqlite"
        Jobs(self.db).init()
        self.row = SimpleNamespace(revision=REVIEWED, batch={"invoices": [50, 75], "payment": 125})
        self.rows = {(7, "march"): self.row, (8, "march"): self.row}
        self.grant = (7, "march", REVIEWED, self.row.batch)
        self.prefix = "/invoice-tools"

    def client(self, *, queue=False):
        def approved(owner, key, revision, batch):
            return (owner, key, revision, batch) == self.grant

        tools = invoice_tools(
            self.db,
            {"fixture-a": 7, "fixture-b": 8}.get,
            lambda owner, key: self.rows.get((owner, key)),
            approved=approved if queue else None,
        )
        app = FastAPI()
        app.mount(self.prefix, tools)
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

    async def discover(self, api):
        spec = (await api.get(self.prefix + "/openapi.json")).json()
        self.assertEqual(spec["components"]["securitySchemes"]["HTTPBearer"]["scheme"], "bearer")
        operations = {}
        for path, methods in spec["paths"].items():
            for method, op in methods.items():
                self.assertEqual(op["security"], [{"HTTPBearer": []}])
                self.assertNotIn("requestBody", op)
                self.assertTrue(op["description"])
                self.assertEqual(
                    [(p["name"], p["in"], p["required"]) for p in op["parameters"]],
                    [("key", "path", True)],
                )
                operations[op["operationId"]] = method, self.prefix + path
        return operations

    async def test_lost_reply_then_read_from_a_new_app(self):
        async with self.client(queue=True) as api:
            tools = await self.discover(api)
            self.assertEqual(set(tools), {"queue_invoice_match", "read_invoice_match"})
            method, path = tools["queue_invoice_match"]
            headers = {"Authorization": "Bearer fixture-a"}
            # Open WebUI sends an empty JSON object on POST for this path-only tool.
            response = await api.request(
                method, path.format(key="march"), headers=headers, json={},
            )
            self.assertEqual(response.status_code, 202)  # Ignore the body and close the app.

        self.grant = None  # Reading must not need another grant to submit.
        async with self.client() as api:
            tools = await self.discover(api)
            self.assertEqual(set(tools), {"read_invoice_match"})
            method, path = tools["read_invoice_match"]
            url = path.format(key="march")
            self.assertEqual((await api.post(url, headers=headers)).status_code, 405)
            other = await api.request(method, url, headers={"Authorization": "Bearer fixture-b"})
            self.assertEqual(other.status_code, 404)
            pending = (await api.request(method, url, headers=headers)).json()
            self.assertEqual(pending, {
                "id": "march", "state": "pending", "revision": REVIEWED,
                "inputSha256": hashlib.sha256(encode(self.row.batch).encode()).hexdigest(),
            })

        # Use the operator's original approval, never a snapshot supplied by a tool.
        approval = {"owner": 7, "id": "march", "revision": REVIEWED, "batch": self.row.batch}
        worker = Path(__file__).with_name("finish_report.py")
        finished = await asyncio.to_thread(
            subprocess.run,
            [sys.executable, "-EBS", worker, self.db, "--work"],
            input=json.dumps(approval), text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stdout.strip(), "succeeded")

        before = self.db.read_bytes()
        async with self.client() as api:
            result = await api.request(method, url, headers=headers)
            self.assertEqual(result.headers["Cache-Control"], "no-store")
            self.assertEqual(result.json(), pending | {
                "state": "succeeded", "result": {"minimumInvoices": 2},
            })
            del self.rows[7, "march"]
            self.assertEqual((await api.request(method, url, headers=headers)).status_code, 404)
        self.assertEqual(self.db.read_bytes(), before)
        count = result.json()["result"]["minimumInvoices"]
        print(f"march: pending after a lost reply, then succeeded with {count} invoices")

    async def test_only_the_approved_payment_can_be_queued(self):
        url = self.prefix + "/matches/march"
        async with self.client(queue=True) as api:
            self.assertEqual((await api.post(url)).status_code, 401)
            for user in ("unknown", "fixture-b"):
                response = await api.post(url, headers={"Authorization": "Bearer " + user})
                self.assertEqual(response.status_code, 403)
            self.assertIsNone(Jobs(self.db).read(8, "march"))
            headers = {"Authorization": "Bearer fixture-a"}
            first = await api.post(url, headers=headers)
            self.assertEqual(first.status_code, 202)
            self.assertEqual((await api.post(url, headers=headers)).json(), first.json())
            with Jobs(self.db).connect("ro") as db:
                self.assertEqual(db.execute("SELECT count(*) FROM app_jobs").fetchone()[0], 1)
            self.rows[7, "march"] = SimpleNamespace(revision="changed", batch=self.row.batch)
            self.assertEqual((await api.post(url, headers=headers)).status_code, 403)
            self.assertEqual((await api.get(url, headers=headers)).status_code, 409)


if __name__ == "__main__":
    unittest.main()
