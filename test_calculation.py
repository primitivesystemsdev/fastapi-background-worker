"""Check this starter's calculation with a synthetic request and a known answer."""

import asyncio
import hashlib
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from report_jobs.jobs import Jobs, encode
from report_jobs.routes import Batch, reports

# In a disposable copy, pair your request model with the edited calculation.py.
MODEL = Batch
REQUEST = {"invoices": [50, 75], "payment": 125}
EXPECTED = {"minimumInvoices": 2}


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

        await asyncio.to_thread(
            subprocess.run,
            [sys.executable, "-EBS", "-m", "report_jobs", "work", str(database)],
            cwd=root, check=True, timeout=120,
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
