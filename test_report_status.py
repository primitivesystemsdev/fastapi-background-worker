"""Synthetic payments, a real temporary queue. No browser, listener or network."""

import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import Depends, FastAPI, HTTPException, Request
from httpx import ASGITransport, AsyncClient

from handoff import ReportHandoff
from report_csv import report_csv
from report_jobs.jobs import REVISION, Jobs
from report_status import LIMIT, report_status

OWNER, OTHER = 1, 2
MATCH = {"invoices": [50, 75], "payment": 125}
NO_MATCH = {"invoices": [50, 75], "payment": 60}
URL = "/payments/march/report"


class ReportStatusTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "reports.sqlite"
        self.jobs = Jobs(self.path)
        self.jobs.init()
        self.user = OWNER  # Stands in for the host's authenticated session.
        self.records = {
            (OWNER, "march"): (REVISION, MATCH),
            (OWNER, "april"): (REVISION, NO_MATCH),
            (OTHER, "march"): (REVISION, MATCH),
        }
        reports = ReportHandoff(self.path, lambda owner, *work: owner == OWNER)
        self.download_csv = False
        self.app = app = FastAPI()

        def payment(key: str):
            record = self.records.get((self.user, key))
            if record is None:
                raise HTTPException(404, headers={"Cache-Control": "no-store"})
            return self.user, key, *record

        @app.post("/api/payments/{key}/match")
        def queue(record=Depends(payment)):
            return reports.submit(*record)

        @app.get("/payments/{key}/report")
        def report(request: Request, record=Depends(payment)):
            return report_status(
                reports, *record, request.url.query,
                prefix=request.scope.get("root_path", ""), download_csv=self.download_csv,
            )

        @app.get("/payments/{key}/report.csv")
        def download(record=Depends(payment)):
            return report_csv(reports, *record)

        self.api = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.api.aclose)
        for key in ("march", "april"):  # Saved, but the browser loses both replies.
            reply = await self.api.post(f"/api/payments/{key}/match")
            self.assertEqual(reply.status_code, 202)

    async def get(self, url, status=200):
        reply = await self.api.get(url)
        self.assertEqual(reply.status_code, status, url)
        self.assertEqual(reply.headers["cache-control"], "no-store")
        if status == 200:
            self.assertTrue(reply.headers["content-type"].startswith("text/html"))
            self.assertIn('hx-history="false"', reply.text)
            self.assertNotIn(REVISION, reply.text)
        else:
            self.assertNotIn("hx-", reply.text)
        return reply.text

    async def test_pending_stops_then_worker_finishes(self):
        for check in range(LIMIT + 1):
            page = await self.get(URL + (f"?check={check}" if check else ""))
            self.assertIn("Waiting for the worker.", page)
            self.assertIn(f'<a href="{URL}" hx-boost="false">', page)
            following = [f"{URL}?check={check + 1}"] if check < LIMIT else []
            self.assertEqual(re.findall(r'hx-get="([^"]*)"', page), following)
            self.assertEqual(page.count("hx-trigger="), len(following))
        self.assertIn("Automatic checks have stopped.", page)

        self.assertTrue(self.jobs.work_one())
        self.assertTrue(self.jobs.work_one())
        for url, text in [
            (URL, "at least 2 invoices"),
            (URL + "?check=1", "at least 2 invoices"),
            ("/payments/april/report", "No combination"),
        ]:
            page = await self.get(url)
            self.assertIn(text, page)
            self.assertNotIn("hx-get", page)
            self.assertNotIn("hx-trigger", page)
            self.assertNotIn("Download CSV", page)

    async def test_mounted_app_recovers_then_downloads(self):
        host = FastAPI()
        host.mount("/saas/ledger", self.app)
        self.download_csv = True
        url = "/saas/ledger" + URL
        async with AsyncClient(transport=ASGITransport(app=host), base_url="http://test") as api:
            waiting = await api.get(url)
            self.assertNotIn(".csv", waiting.text)
            for attr, expected in [("href", url), ("hx-get", url + "?check=1")]:
                (path,) = re.findall(rf'{attr}="([^"]+)"', waiting.text)
                self.assertEqual(path, expected)
                self.assertIn("Waiting", (await api.get(path)).text)

            self.assertTrue(self.jobs.work_request(OWNER, "march"))
            ready = await api.get(url)
            (path,) = re.findall(r'href="([^"]+)"', ready.text)
            self.assertEqual(path, url + ".csv")
            self.assertNotIn("hx-get", ready.text)
            saved = await api.get(path)
            self.assertEqual(saved.headers["cache-control"], "no-store")
            self.assertEqual(saved.content, b"payment_cents,matched,minimum_invoices\r\n125,yes,2\r\n")
            self.user = OTHER
            self.assertEqual((await api.get(path)).status_code, 404)

    async def test_one_invoice_and_revoked_access(self):
        self.records[OWNER, "may"] = REVISION, {"invoices": [125], "payment": 125}
        response = await self.api.post("/api/payments/may/match")
        self.assertEqual(response.status_code, 202)
        for _ in range(3):  # March, April and May are all approved in this queue.
            self.assertTrue(self.jobs.work_one())
        self.assertFalse(self.jobs.work_one())
        route = "/payments/may/report"
        self.assertIn("One invoice matches", await self.get(route))
        del self.records[OWNER, "may"]
        self.assertNotIn("invoice", await self.get(route, 404))

    async def test_other_owner_and_conflicts(self):
        self.user = OTHER  # Same key and snapshot, but this owner has no receipt.
        await self.get(URL, 404)
        self.user = OWNER
        for changed in [("0" * 64, MATCH), (REVISION, {**MATCH, "invoices": [75, 50]})]:
            self.records[OWNER, "march"] = changed
            await self.get(URL, 409)

    async def test_untrusted_input(self):
        for query in ["check=", "check=0", "check=01", "check=-1", f"check={LIMIT + 1}",
                      "check=1&check=2", "check=1&next=https://example.invalid"]:
            await self.get(f"{URL}?{query}", 422)
        self.records[OWNER, 'a"b'] = REVISION, MATCH
        await self.get("/payments/a%22b/report", 422)

    async def test_bad_result_and_missing_queue(self):
        for result in ["broken", "null", "{}", '{"minimumInvoices":true}',
                       '{"minimumInvoices":0}', '{"minimumInvoices":3}',
                       '{"minimumInvoices":2,"extra":1}']:
            with self.jobs.connect() as db, db:
                db.execute("UPDATE app_jobs SET result=? WHERE request_id='march'", (result,))
            await self.get(URL, 500)
        self.path.rename(self.path.with_suffix(".moved"))
        await self.get(URL, 503)
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
