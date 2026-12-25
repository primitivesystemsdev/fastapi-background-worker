"""Synthetic invoices, a real temporary queue. Process restarts are tested separately."""

import asyncio
import hashlib
import importlib
import re
import sqlite3
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated
from unittest.mock import patch
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException
from httpx import ASGITransport, AsyncClient
from pypdf import PdfReader

from handoff import ReportHandoff
from demo import REVIEWED
from report_jobs.jobs import Jobs
from report_pdf import build_report_pdf, report_pdf

# The same number as two ID types must stay two different owners.
OWNER, OTHER = 987654321, UUID(int=987654321)
SESSIONS = {"Bearer owner": OWNER, "Bearer other": OTHER}
KEY = "march_report-a"
MATCH = {"invoices": [1234] * 7 + [9000], "payment": 8638}  # Needs seven of eight.
NO_MATCH = {"invoices": [5000, 75], "payment": 4321}
NO_STORE = {"Cache-Control": "no-store"}
MALFORMED = ["broken", "null", "[]", "{}", '{"minimumInvoices":true}',
             '{"minimumInvoices":"7"}', '{"minimumInvoices":0}', '{"minimumInvoices":9}',
             '{"minimumInvoices":NaN}', '{"minimumInvoices":7,"extra":1}']


def without_reportlab():
    """Make every ReportLab import fail, including modules already loaded."""
    loaded = [name for name in sys.modules if name.startswith("reportlab.")]
    return patch.dict(sys.modules, dict.fromkeys(["reportlab", *loaded]))


class ReportPdfTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "reports.sqlite"
        Jobs(self.path).init()
        self.records = {(OWNER, KEY): (REVIEWED, MATCH), (OTHER, KEY): (REVIEWED, NO_MATCH)}
        self.restart()
        self.submit(OWNER)

    def restart(self):
        """Use a fresh app and handoff. Neither may consult approvals again."""
        def approved(*work):
            raise AssertionError("PDF work must not consult approvals.")

        self.reports = reports = ReportHandoff(self.path, approved)
        app = FastAPI()

        def current_owner(authorization: Annotated[str, Header()] = ""):
            if authorization not in SESSIONS:
                raise HTTPException(401, headers=NO_STORE)
            return SESSIONS[authorization]

        def payment(key: str, owner=Depends(current_owner)):
            if (owner, key) not in self.records:
                raise HTTPException(404, headers=NO_STORE)
            return owner, key, *self.records[owner, key]

        @app.get("/payments/{key}/report.pdf")
        def download(record=Depends(payment)):
            return report_pdf(reports, *record)

        self.app = app

    def record(self, owner=OWNER):
        return owner, KEY, *self.records[owner, KEY]

    def submit(self, owner):
        record = self.record(owner)
        reports = ReportHandoff(self.path, lambda *work: work == record)
        self.assertEqual(reports.submit(*record).status_code, 202)

    def work(self, owner=OWNER):
        self.assertTrue(self.reports.jobs.work_request(owner, KEY))

    def build(self, owner=OWNER):
        return build_report_pdf(self.reports, *self.record(owner))

    def sql(self, statement, values=()):
        with self.reports.jobs.connect() as db, db:
            return db.execute(statement, values).fetchall()

    def files(self):
        return {path.name: path.read_bytes() for path in self.path.parent.iterdir()}

    def get(self, status=200, session="owner"):
        """Every GET must leave the database and its directory untouched."""
        before = self.files()

        async def request():
            transport = ASGITransport(app=self.app)
            async with AsyncClient(transport=transport, base_url="http://test.invalid") as api:
                return await api.get(
                    f"/payments/{KEY}/report.pdf", headers={"Authorization": f"Bearer {session}"}
                )

        reply = asyncio.run(request())
        self.assertEqual(reply.status_code, status, reply.text[:200])
        self.assertEqual(reply.headers["cache-control"], "no-store")
        self.assertEqual(self.files(), before)
        if status == 200:
            digest = hashlib.sha256(reply.content).hexdigest()
            self.assertEqual(reply.headers["content-type"], "application/pdf")
            self.assertEqual(reply.headers["content-disposition"],
                             'attachment; filename="invoice-report.pdf"')
            self.assertEqual(reply.headers["etag"], f'"{digest}"')
            self.assertEqual(reply.headers["x-content-type-options"], "nosniff")
        elif status >= 500:
            self.assert_generic(reply.text)
        return reply

    def assert_generic(self, message):
        for private in (str(self.path), str(OWNER), KEY, "sqlite", "minimumInvoices", "Traceback"):
            self.assertNotIn(private, message)

    def assert_raises(self, status, call, *record):
        with self.assertRaises(HTTPException) as caught:
            call(self.reports, *record)
        self.assertEqual(caught.exception.status_code, status)
        self.assertEqual((caught.exception.headers or {}).get("Cache-Control"), "no-store")
        if status >= 500:
            self.assert_generic(str(caught.exception.detail))

    def assert_both_fail(self, status):
        self.get(status)
        self.assert_raises(status, build_report_pdf, *self.record())

    def assert_state(self, state, session="owner"):
        self.assertEqual(self.get(202, session).json(), {"state": state})

    def pdf_text(self, content):
        reader = PdfReader(BytesIO(content))
        self.assertEqual(len(reader.pages), 1)
        text = reader.pages[0].extract_text()
        exposed = re.sub(r"\s", "", f"{text}{reader.metadata}")
        for owner in (str(OWNER), str(OTHER), OTHER.hex):
            self.assertNotIn(owner, exposed)
        self.assertIn(KEY, re.sub(r"\s", "", text))  # Allow a wrapped line.
        return text

    def test_pending_build_then_saved_download(self):
        self.assert_state("pending")
        self.assertIsNone(self.build())
        self.assert_state("pending")
        self.work()
        self.assert_state("awaiting_pdf")
        jobs = self.sql("SELECT * FROM app_jobs")
        with patch("report_jobs.calculation.calculate") as calculate:
            digest = self.build()
            self.assertRegex(digest, r"\A[0-9a-f]{64}\Z")
            first = self.get()
            self.assertEqual(first.headers["etag"], f'"{digest}"')
            self.restart()
            self.assertEqual(self.build(), digest)
            self.assertEqual(self.get().content, first.content)
        calculate.assert_not_called()
        self.assertEqual(self.sql("SELECT sha256, pdf FROM report_pdfs"),
                         [(digest, first.content)])
        self.assertEqual(self.sql("SELECT * FROM app_jobs"), jobs)
        self.assertEqual(list(self.files()), [self.path.name])

    def test_download_and_import_without_reportlab(self):
        self.work()
        self.build()
        original = self.get().content
        with without_reportlab():
            self.assertEqual(self.get().content, original)
            del sys.modules["report_pdf"]
            importlib.import_module("report_pdf")

    def test_revoked_access_stops_downloads(self):
        self.work()
        self.build()
        self.get()
        self.get(401, "expired")
        del self.records[OWNER, KEY]
        self.get(404)

    def test_render_interrupted_before_save(self):
        self.work()
        with patch("report_pdf._render", side_effect=RuntimeError("stopped")):
            with self.assertRaises(RuntimeError):
                self.build()
        self.assert_state("awaiting_pdf")
        self.assertFalse(self.reports.jobs.work_request(OWNER, KEY))
        self.assertEqual(self.build(), hashlib.sha256(self.get().content).hexdigest())

    def test_concurrent_builds_keep_one_document(self):
        self.work()
        with ThreadPoolExecutor(4) as pool:
            digests = {task.result() for task in [pool.submit(self.build) for _ in range(4)]}
        self.assertEqual(digests, {hashlib.sha256(self.get().content).hexdigest()})
        self.assertEqual(self.sql("SELECT count(*) FROM report_pdfs"), [(1,)])

    def test_owners_sharing_a_key_get_their_own_document(self):
        self.work()
        self.build()
        mine = self.get().content
        self.get(404, "other")  # Snapshot exists, but this owner submitted nothing.
        self.assert_raises(404, build_report_pdf, *self.record(OTHER))
        self.submit(OTHER)
        self.assert_state("pending", "other")
        self.work(OTHER)
        self.assert_state("awaiting_pdf", "other")
        self.build(OTHER)
        theirs = self.get(session="other").content
        self.assertEqual(self.get().content, mine)

        match, no_match = self.pdf_text(mine), self.pdf_text(theirs)
        # Accept cents or dollars, and a digit or word for the count.
        amounts = [re.sub(r"[\s.,]", "", text) for text in (match, no_match)]
        self.assertIn("8638", amounts[0])
        self.assertNotIn("4321", amounts[0])
        self.assertIn("4321", amounts[1])
        self.assertNotIn("8638", amounts[1])
        self.assertRegex(match, r"(?i)\b(7|seven)\b")
        self.assertRegex(no_match, r"(?i)\b(no|not|cannot)\b")

    def test_changed_snapshot_and_invalid_identity(self):
        self.work()
        self.build()
        original = self.get().content
        for changed in [("0" * 64, MATCH), (REVIEWED, {**MATCH, "payment": 1234})]:
            self.records[OWNER, KEY] = changed
            self.assert_both_fail(409)
        self.records[OWNER, KEY] = REVIEWED, MATCH
        for call in (build_report_pdf, report_pdf):
            self.assert_raises(403, call, 0, KEY, REVIEWED, MATCH)
            self.assert_raises(422, call, OWNER, "../march", REVIEWED, MATCH)
        self.assertEqual(self.get().content, original)

    def test_bad_results_fail_closed(self):
        self.work()
        [(good,)] = self.sql("SELECT result FROM app_jobs")
        for result in MALFORMED:
            with self.subTest(result=result, built=False):
                self.sql("UPDATE app_jobs SET result=?", (result,))
                self.assert_both_fail(500)
        self.sql("UPDATE app_jobs SET result=?", (good,))
        self.assert_state("awaiting_pdf")
        self.build()
        original = self.get().content
        # Well-formed results that differ from the one the PDF was built from also fail.
        for result in [*MALFORMED, '{"minimumInvoices":6}', '{"minimumInvoices":null}']:
            with self.subTest(result=result, built=True):
                self.sql("UPDATE app_jobs SET result=?", (result,))
                self.assert_both_fail(500)
        self.sql("UPDATE app_jobs SET result=?", (good,))
        self.assertEqual(self.get().content, original)

    def test_damaged_document_is_never_rebuilt(self):
        self.work()
        digest = self.build()
        original = self.get().content
        for sha256, pdf in [(digest, b"not a pdf"), (digest, original[:-1]),
                            (digest, original + b"x"), ("0" * 64, original)]:
            with self.subTest(sha256=sha256, size=len(pdf)):
                self.sql("UPDATE report_pdfs SET pdf=?", (pdf,))
                self.sql("UPDATE report_pdfs SET sha256=?", (sha256,))
                self.assert_both_fail(500)
                self.assertEqual(self.sql("SELECT sha256, pdf FROM report_pdfs"), [(sha256, pdf)])

    def test_locked_database_can_be_retried(self):
        self.work()
        connect = sqlite3.connect

        def impatient(*args, **kwargs):
            return connect(*args, **{**kwargs, "timeout": 0.05})

        with closing(connect(self.path, isolation_level=None)) as writer:
            writer.execute("BEGIN IMMEDIATE")  # Receipts stay readable, saves do not.
            with patch("sqlite3.connect", impatient):
                self.assert_raises(503, build_report_pdf, *self.record())
            writer.execute("ROLLBACK")
        self.assert_state("awaiting_pdf")
        self.assertEqual(self.build(), hashlib.sha256(self.get().content).hexdigest())

    def test_missing_database_is_not_recreated(self):
        self.work()
        self.build()
        original = self.get().content
        moved = self.path.with_suffix(".moved")
        self.path.rename(moved)
        self.assert_both_fail(503)
        self.assertEqual(list(self.files()), [moved.name])
        moved.rename(self.path)
        self.assertEqual(self.get().content, original)


if __name__ == "__main__":
    unittest.main()
