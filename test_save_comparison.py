"""Save the validated input and the completed GET for just one owner."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from httpx import ASGITransport, AsyncClient

from app import create_app
from demo import REVIEWED
from report_jobs.jobs import Jobs
from report_jobs.routes import Batch
from save_comparison import save_comparison


class ComparisonTest(unittest.IsolatedAsyncioTestCase):
    async def test_export_one_completed_report(self):
        work = Path(self.enterContext(TemporaryDirectory())).resolve()
        database, folder = work / "queue.sqlite", work / "comparison"
        jobs = Jobs(database)
        jobs.init()
        batch = Batch(invoices=[9780, 1520, 5945, 7500], payment=11300).model_dump()
        other = UUID(int=7)
        grant = dict(owner=7, key="may", revision=REVIEWED, batch=batch)

        def save(**changes):
            return save_comparison(folder, database=database, **(grant | changes))

        def client(owner):
            def approved(user, key, revision, data):
                return (user, key, revision, data) == (7, "may", REVIEWED, batch)

            app = create_app(database, lambda: owner, approved)
            return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

        async with client(7) as api:
            response = await api.post("/reports/may", json=batch)
            self.assertEqual(response.status_code, 202)
        with self.assertRaises(ValueError):
            save()
        self.assertFalse(folder.exists())
        self.assertTrue(jobs.work_request(7, "may"))
        async with client(other) as api:
            self.assertEqual((await api.get("/reports/may")).status_code, 404)
        async with client(7) as api:
            response = await api.get("/reports/may")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["result"], {"minimumInvoices": 2})

        original = database.read_bytes()
        for change in (dict(owner=other), dict(key="june"), dict(revision="changed"),
                       dict(batch={**batch, "payment": 11301})):
            with self.assertRaises(ValueError):
                save(**change)
            self.assertFalse(folder.exists())
        self.assertEqual(save(), folder)
        with self.assertRaises(FileExistsError):
            save()
        self.assertEqual(json.loads((folder / "sample.json").read_bytes()), batch)
        self.assertEqual(json.loads((folder / "receipt.json").read_bytes()), response.json())
        self.assertEqual(database.read_bytes(), original)

    def test_unmatched_payment_has_no_integer_total(self):
        work = Path(self.enterContext(TemporaryDirectory())).resolve()
        jobs = Jobs(work / "queue.sqlite")
        jobs.init()
        batch = Batch(invoices=[975, 1520], payment=999).model_dump()
        jobs.submit(7, "unmatched", batch)
        self.assertTrue(jobs.work_request(7, "unmatched"))
        with self.assertRaisesRegex(ValueError, "integer totals"):
            save_comparison(work / "export", database=jobs.path, owner=7, key="unmatched",
                            revision=REVIEWED, batch=batch)
        self.assertFalse((work / "export").exists())


if __name__ == "__main__":
    unittest.main()
