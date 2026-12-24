"""Run offline against a synthetic existing app, without a listening socket."""

import asyncio
import hashlib
import shutil
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, call, patch
from uuid import UUID

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from .jobs import Jobs, encode
from .routes import reports


class ReportsTest(unittest.IsolatedAsyncioTestCase):
    def test_replacement_keeps_old_work_pending(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "private jobs.sqlite"
            jobs = Jobs(path)
            with patch.object(jobs, "connect", wraps=jobs.connect) as connect:
                with self.assertRaises(sqlite3.OperationalError):
                    jobs.work_one()
                connect.assert_called_once_with("ro")
            self.assertFalse(path.exists())
            jobs.init()
            with self.assertRaises(FileExistsError):
                jobs.init()
            pending = jobs.submit(1, "old", {"invoices": [50], "payment": 100})
            package = Path(tmp) / "changed"
            package.mkdir()
            for name in ("__init__.py", "__main__.py", "jobs.py"):
                shutil.copyfile(Path(__file__).with_name(name), package / name)
            (package / "calculation.py").write_text('raise AssertionError("wrong version")')
            subprocess.run(
                [sys.executable, "-EBS", "-m", "changed", "work", str(path)],
                cwd=tmp, check=True, timeout=15,
            )
            with patch.object(jobs, "connect", wraps=jobs.connect) as connect:
                self.assertEqual(jobs.read(1, "old"), pending)
                connect.assert_called_once_with("ro")

            # Simulate SQLite needing to recover a journal on the first read.
            error = sqlite3.OperationalError("rollback required")
            error.sqlite_errorcode = 776  # SQLITE_READONLY_ROLLBACK
            blocked = MagicMock()
            blocked.__enter__.return_value.execute.side_effect = error
            original = jobs.connect

            def interrupted(mode="rw"):
                return blocked if mode == "ro" else original(mode)

            with patch.object(jobs, "connect", side_effect=interrupted) as connect:
                self.assertEqual(jobs.read(1, "old"), pending)
                self.assertEqual(connect.call_args_list, [call("ro"), call("rw")])
                connect.reset_mock()
                self.assertTrue(jobs.work_one())
                self.assertEqual(connect.call_args_list[:2], [call("ro"), call("rw")])
            self.assertEqual(jobs.read(1, "old")["result"], {"minimumInvoices": None})

    async def test_handoff(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "jobs.sqlite"
            jobs = Jobs(path)
            jobs.init()
            first = {"invoices": [50, 75], "payment": 125}
            second = {"invoices": [75, 125], "payment": 125}
            allowed = []

            def client(user):
                app = FastAPI()

                def approved(owner, key, version, batch):
                    return (owner, key, version, batch) in allowed

                app.include_router(reports(path, lambda: user, approved), prefix="/api")
                operations = app.openapi()["paths"]["/api/reports/{key}"]
                self.assertIn("404", operations["get"]["responses"])
                post = operations["post"]["responses"]
                self.assertLessEqual({"200", "202", "403", "409"}, post.keys())
                self.assertTrue(post["202"]["content"]["application/json"]["schema"])
                return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

            url = "/api/reports/march"
            async with client(1) as api:
                self.assertEqual((await api.post(url, json=first)).status_code, 403)
                self.assertEqual((await api.get(url)).status_code, 404)
                allowed.append((1, "march", jobs.revision, first))
                accepted = await api.post(url, json=first)
                self.assertEqual(accepted.status_code, 202)
                self.assertEqual(accepted.headers["location"], "./march")
                self.assertEqual(accepted.json(), {
                    "id": "march", "revision": jobs.revision, "state": "pending",
                    "inputSha256": hashlib.sha256(encode(first).encode()).hexdigest(),
                })
                self.assertEqual((await api.post(url, json=first)).json(), accepted.json())
                self.assertEqual((await api.post(url, json=second)).status_code, 403)
                allowed.append((1, "march", jobs.revision, second))
                self.assertEqual((await api.post(url, json=second)).status_code, 409)
                self.assertEqual((await api.post(url, json={**first, "owner": 2})).status_code, 422)
            other = UUID(int=1)
            for invalid in (True, 0, 2**63, "1", str(other)):
                async with client(invalid) as api:
                    self.assertEqual((await api.get(url)).status_code, 403)
                    self.assertEqual((await api.post(url, json=first)).status_code, 403)
            async with client(other) as api:
                missing = await api.get(url)
                self.assertEqual(missing.status_code, 404)
                self.assertEqual(missing.headers["cache-control"], "no-store")
                allowed.append((other, "march", jobs.revision, second))
                self.assertEqual((await api.post(url, json=second)).status_code, 202)

            with jobs.connect("ro") as db:
                owners = {r[0] for r in db.execute("SELECT owner FROM app_jobs")}
            self.assertEqual(owners, {"int:1", f"uuid:{other}"})
            allowed.clear()
            async with client(1) as api:
                self.assertEqual((await api.post(url, json=first)).status_code, 403)
                receipt = (await api.get(url)).json()
                self.assertEqual(receipt["state"], "pending")
                self.assertEqual(receipt, accepted.json())

            for _ in range(2):
                await asyncio.to_thread(
                    subprocess.run,
                    [sys.executable, "-EBS", "-m", __package__, "work", str(path)],
                    check=True, timeout=15,
                )
            self.assertFalse(jobs.work_one())
            for user, count in [(1, 2), (UUID(int=1), 1)]:
                async with client(user) as api:
                    saved = await api.get(url)
                    self.assertEqual(saved.headers["cache-control"], "no-store")
                    self.assertEqual(saved.json()["state"], "succeeded")
                    self.assertEqual(saved.json()["result"], {"minimumInvoices": count})
                    if user == 1:
                        allowed.append((1, "march", jobs.revision, first))
                        replay = await api.post(url, json=first)
                        self.assertEqual(replay.status_code, 200)
                        self.assertEqual(replay.json(), saved.json())
