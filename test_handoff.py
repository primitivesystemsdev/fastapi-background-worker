"""An existing app owns both the payment and its approval. No listener."""

import asyncio
import hashlib
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Response
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from demo import REVIEWED
from handoff import RECEIPT_RESPONSES, SUBMIT_RESPONSES, ReportHandoff
from report_csv import CSV_RESPONSES, report_csv
from report_jobs.jobs import Jobs, encode


class HandoffTest(unittest.IsolatedAsyncioTestCase):
    def test_handoff_inside_existing_package(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        (root / "report_jobs.py").touch()  # The host already uses this name.
        package = root / "app"
        (package / "report_jobs").mkdir(parents=True)
        (package / "__init__.py").touch()
        source = Path(__file__).resolve().parent
        shutil.copyfile(source / "handoff.py", package / "handoff.py")
        for name in ("__init__.py", "jobs.py", "routes.py", "calculation.py"):
            shutil.copyfile(source / "report_jobs" / name, package / "report_jobs" / name)
        subprocess.run(
            [sys.executable, "-EB", "-c", "from app.handoff import ReportHandoff"],
            cwd=root, check=True, timeout=15,
        )

    def test_custom_snapshot_must_already_be_normalized(self):
        class Sales(BaseModel):
            amounts: list[int]
            fee: int = 0

        path = Path(self.enterContext(TemporaryDirectory())) / "sales.sqlite"
        Jobs(path).init()
        batch = {"amounts": [17, 23], "fee": 0}
        record = (7, "may", Jobs(path).revision, batch)

        def approve(*args):
            self.assertEqual(args, record)
            args[-1]["amounts"].clear()  # Cannot change the committed snapshot.
            return True

        invoices = ReportHandoff(path, approve)
        with self.assertRaises(HTTPException) as invalid:
            invoices.submit(*record)
        self.assertEqual(invalid.exception.status_code, 422)
        sales = ReportHandoff(path, approve, batch_model=Sales)
        for changed in ({"amounts": [17, 23]}, {**batch, "fee": False}, {**batch, "extra": 1}):
            with self.assertRaises(HTTPException) as invalid:
                sales.submit(*record[:3], changed)
            self.assertEqual(invalid.exception.status_code, 422)
        self.assertIsNone(sales.jobs.read(7, "may"))
        self.assertEqual(sales.submit(*record).status_code, 202)
        reader = ReportHandoff(path, self.fail, batch_model=Sales)
        saved = json.loads(reader.receipt(*record).body)
        self.assertEqual(saved["inputSha256"], hashlib.sha256(encode(batch).encode()).hexdigest())
        with self.assertRaises(HTTPException) as mismatch:
            reader.receipt(*record[:3], {**batch, "fee": 1})
        self.assertEqual(mismatch.exception.status_code, 409)

    def test_csv_without_an_exact_match(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "reports.sqlite"
        record = (1, "march", REVIEWED, {"invoices": [50], "payment": 125})
        reports = ReportHandoff(path, lambda *args: args == record)
        reports.jobs.init()
        reports.submit(*record)
        self.assertTrue(reports.jobs.work_request(1, "march"))
        self.assertEqual(report_csv(reports, *record).body,
                         b"payment_cents,matched,minimum_invoices\r\n125,no,\r\n")
        with reports.jobs.connect() as db, db:
            db.execute("UPDATE app_jobs SET result=?", ('{"minimumInvoices":true}',))
        with self.assertRaises(HTTPException) as unreadable:
            report_csv(reports, *record)
        self.assertEqual(unreadable.exception.status_code, 500)

    async def test_server_side_batch(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "reports.sqlite"
        Jobs(path).init()
        batch = {"invoices": [50, 75], "payment": 125}
        owner, other = UUID(int=1), 1
        records = {(owner, "march"): (REVIEWED, batch), (other, "march"): (REVIEWED, batch)}
        download = "/payments/march/report.csv"
        grants = []
        refreshes = []
        url = "/api/payments/march/match"

        def client(identity, *, cache_down=False):
            app = FastAPI()

            def approved(user, key, revision, data):
                return (user, key, revision, data) in grants

            reports = ReportHandoff(path, approved)

            def current_owner():
                return identity

            def payment(key: str, user=Depends(current_owner)):
                record = records.get((user, key))
                if record is None:
                    raise HTTPException(404)
                return user, key, *record

            def refresh_cache(user, key):
                refreshes.append((user, key))
                if cache_down:
                    raise RuntimeError("Cache offline")

            @app.post("/api/payments/{key}/match", responses=SUBMIT_RESPONSES)
            def queue(tasks: BackgroundTasks, record=Depends(payment)):
                response = reports.submit(*record)
                tasks.add_task(refresh_cache, record[0], record[1])
                return response

            @app.get("/api/payments/{key}/match", responses=RECEIPT_RESPONSES)
            def read(record=Depends(payment)):
                return reports.receipt(*record)

            @app.get("/payments/{key}/report.csv", response_class=Response, responses=CSV_RESPONSES)
            def download_report(record=Depends(payment)):
                return report_csv(reports, *record)

            paths = app.openapi()["paths"]
            self.assertEqual(list(paths), ["/api/payments/{key}/match", "/payments/{key}/report.csv"])
            endpoint = paths["/payments/{key}/report.csv"]
            self.assertEqual(list(endpoint), ["get"])
            responses = endpoint["get"]["responses"]
            self.assertEqual(list(responses["200"]["content"]), ["text/csv"])
            self.assertEqual(list(responses["202"]["content"]), ["application/json"])
            match = paths["/api/payments/{key}/match"]
            self.assertNotIn("requestBody", match["post"])
            submit = match["post"]["responses"]
            read = match["get"]["responses"]
            for contract in (submit, read):
                self.assertLessEqual({"403", "404", "409", "503"}, contract.keys())

            def schema(response):
                return response["content"]["application/json"]["schema"]

            pending, done = schema(submit["202"]), schema(submit["200"])
            self.assertTrue(pending["$ref"].endswith("/Pending"))
            self.assertTrue(done["$ref"].endswith("/Succeeded"))
            self.assertCountEqual(schema(read["200"])["anyOf"], [pending, done])
            # Observe the response already sent before the simulated callback failure.
            transport = ASGITransport(app=app, raise_app_exceptions=not cache_down)
            return AsyncClient(transport=transport, base_url="http://test")

        async with client(owner) as api:
            self.assertEqual((await api.post(url)).status_code, 403)
            grants.append((owner, "march", REVIEWED, batch))
            records[owner, "march"] = REVIEWED, {**batch, "payment": 125.0}
            self.assertEqual((await api.post(url)).status_code, 422)
            records[owner, "march"] = REVIEWED, batch
            self.assertEqual((await api.get(url)).status_code, 404)
        self.assertEqual(refreshes, [])
        async with client(owner, cache_down=True) as api:
            self.assertEqual((await api.post(url)).status_code, 202)  # Drop the reply.
        self.assertEqual(refreshes, [(owner, "march")])

        grants.clear()
        async with client(other) as api:
            self.assertEqual((await api.get(download)).status_code, 404)
            self.assertEqual((await api.get(url)).status_code, 404)
        async with client(owner) as api:
            self.assertEqual((await api.post(url)).status_code, 403)
            waiting = await api.get(download)
            self.assertEqual(waiting.status_code, 202)
            self.assertEqual(waiting.json(), {"state": "pending"})
            self.assertNotIn("content-disposition", waiting.headers)
            receipt = (await api.get(url)).json()
            self.assertEqual(receipt["state"], "pending")
            expected = hashlib.sha256(encode(batch).encode()).hexdigest()
            self.assertEqual(receipt["inputSha256"], expected)
            for changed in [("0" * 64, batch), (REVIEWED, {**batch, "invoices": [75, 50]})]:
                records[owner, "march"] = changed
                self.assertEqual((await api.get(url)).status_code, 409)
                self.assertEqual((await api.get(download)).status_code, 409)

        await asyncio.to_thread(
            subprocess.run, [sys.executable, "-EBS", "-m", "report_jobs", "work", str(path)],
            cwd=Path(__file__).resolve().parent, check=True, timeout=15,
        )
        records[owner, "march"] = REVIEWED, batch
        async with client(owner) as api:
            csv = await api.get(download)
            self.assertEqual(csv.status_code, 200)
            self.assertEqual(csv.headers["cache-control"], "no-store")
            self.assertEqual(csv.headers["content-disposition"], 'attachment; filename="invoice-match.csv"')
            self.assertEqual(csv.content, b"payment_cents,matched,minimum_invoices\r\n125,yes,2\r\n")
            result = await api.get(url)
            self.assertEqual(result.headers["cache-control"], "no-store")
            self.assertEqual(result.json(), {
                **receipt, "state": "succeeded", "result": {"minimumInvoices": 2}
            })
            self.assertEqual(refreshes, [(owner, "march")])
            grants.append((owner, "march", REVIEWED, batch))
            self.assertEqual((await api.post(url)).status_code, 200)
            changed = {**batch, "invoices": [75, 50]}
            records[owner, "march"] = REVIEWED, changed
            grants.append((owner, "march", REVIEWED, changed))
            self.assertEqual((await api.post(url)).status_code, 409)
        self.assertEqual(refreshes, [(owner, "march")] * 2)
        self.assertFalse(Jobs(path).work_one())


if __name__ == "__main__":
    unittest.main()
