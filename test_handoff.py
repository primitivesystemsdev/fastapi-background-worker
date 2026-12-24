"""An existing app owns both the payment and its approval. No listener."""

import asyncio
import hashlib
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from demo import REVIEWED
from handoff import ReportHandoff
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

    async def test_server_side_batch(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "reports.sqlite"
        Jobs(path).init()
        batch = {"invoices": [50, 75], "payment": 125}
        owner, other = UUID(int=1), 1
        records = {(owner, "march"): (REVIEWED, batch), (other, "march"): (REVIEWED, batch)}
        grants = []
        url = "/api/payments/march/match"

        def client(identity):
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

            @app.post("/api/payments/{key}/match")
            def queue(record=Depends(payment)):
                return reports.submit(*record)

            @app.get("/api/payments/{key}/match")
            def read(record=Depends(payment)):
                return reports.receipt(*record)

            paths = app.openapi()["paths"]
            self.assertEqual(list(paths), ["/api/payments/{key}/match"])
            self.assertNotIn("requestBody", paths["/api/payments/{key}/match"]["post"])
            return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

        async with client(owner) as api:
            self.assertEqual((await api.post(url)).status_code, 403)
            grants.append((owner, "march", REVIEWED, batch))
            records[owner, "march"] = REVIEWED, {**batch, "payment": 125.0}
            self.assertEqual((await api.post(url)).status_code, 422)
            records[owner, "march"] = REVIEWED, batch
            self.assertEqual((await api.get(url)).status_code, 404)
            self.assertEqual((await api.post(url)).status_code, 202)  # Drop the reply.

        grants.clear()
        async with client(other) as api:
            self.assertEqual((await api.get(url)).status_code, 404)
        async with client(owner) as api:
            self.assertEqual((await api.post(url)).status_code, 403)
            receipt = (await api.get(url)).json()
            self.assertEqual(receipt["state"], "pending")
            expected = hashlib.sha256(encode(batch).encode()).hexdigest()
            self.assertEqual(receipt["inputSha256"], expected)
            for changed in [("0" * 64, batch), (REVIEWED, {**batch, "invoices": [75, 50]})]:
                records[owner, "march"] = changed
                self.assertEqual((await api.get(url)).status_code, 409)

        await asyncio.to_thread(
            subprocess.run, [sys.executable, "-EBS", "-m", "report_jobs", "work", str(path)],
            cwd=Path(__file__).resolve().parent, check=True, timeout=15,
        )
        records[owner, "march"] = REVIEWED, batch
        async with client(owner) as api:
            result = await api.get(url)
            self.assertEqual(result.headers["cache-control"], "no-store")
            self.assertEqual(result.json(), {
                **receipt, "state": "succeeded", "result": {"minimumInvoices": 2}
            })
            grants.append((owner, "march", REVIEWED, batch))
            self.assertEqual((await api.post(url)).status_code, 200)
            changed = {**batch, "invoices": [75, 50]}
            records[owner, "march"] = REVIEWED, changed
            grants.append((owner, "march", REVIEWED, changed))
            self.assertEqual((await api.post(url)).status_code, 409)
        self.assertFalse(Jobs(path).work_one())


if __name__ == "__main__":
    unittest.main()
