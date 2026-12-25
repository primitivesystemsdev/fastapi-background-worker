"""One synthetic payment. Restart the app and worker between each step."""

import asyncio
import hashlib
import os
import subprocess
import sys
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from demo import BATCHES, REVIEWED
from handoff import ReportHandoff
from report_jobs.jobs import Jobs
from report_pdf import build_report_pdf, report_pdf


def step():
    """Run only in the child processes started by the test below."""
    from fastapi import Depends, FastAPI, HTTPException
    from httpx import ASGITransport, AsyncClient

    action = sys.argv[1]
    reports = ReportHandoff(os.environ["REPORT_DB"], lambda *_: False)
    record = (1, "march", REVIEWED, BATCHES["march"])
    if action == "calculate":
        reports.receipt(*record)
        print(reports.jobs.work_request(*record[:2]))
    elif action == "render":
        print(build_report_pdf(reports, *record))
    elif action == "download":
        app = FastAPI()

        # Test fixture for the approved payment from demo.py. No listener.
        def payment(key: str):
            if key != record[1]:
                raise HTTPException(404)
            return record

        @app.get("/payments/{key}/report.pdf")
        def download(saved=Depends(payment)):
            return report_pdf(reports, *saved)

        async def request():
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test.invalid") as api:
                return await api.get("/payments/march/report.pdf")

        response = asyncio.run(request())
        response.raise_for_status()
        if "reportlab" in sys.modules:
            raise AssertionError("The download must work without the renderer.")
        if response.status_code == 202:
            print(response.json()["state"])
        else:
            sys.stdout.buffer.write(response.content)


class RestartTest(unittest.TestCase):
    def test_download_after_restart(self):
        pdf = self.restarted_pdf(self.enterContext(TemporaryDirectory()))
        digest = hashlib.sha256(pdf).hexdigest()
        print(f"Same PDF after restart, 125 cents, 2 invoices, SHA-256 {digest}", flush=True)

    def restarted_pdf(self, folder):
        """Run every check in this empty folder. Return the PDF the app served."""
        from pypdf import PdfReader

        database = Path(folder).resolve() / "march payment.sqlite"
        Jobs(database).init()

        def run(*args):
            reply = subprocess.run(
                [sys.executable, "-EB", *args],
                cwd=Path(__file__).resolve().parents[1],
                env={**os.environ, "REPORT_DB": str(database)},
                capture_output=True, timeout=30,
            )
            self.assertEqual(reply.returncode, 0, reply.stderr.decode(errors="replace"))
            return reply.stdout

        def restart(action):
            return run("-c", "from pdf_export.test_restart import step; step()", action)

        self.assertIn(b"202", run("demo.py", "approve", "march"))
        self.assertEqual(restart("download").strip(), b"pending")
        print("POST 202, then GET pending", flush=True)
        self.assertEqual(restart("calculate").strip(), b"True")
        self.assertEqual(restart("download").strip(), b"awaiting_pdf")
        print("Calculation finished, GET awaiting_pdf", flush=True)

        # Lose the render acknowledgement. Recover by reading the original key.
        restart("render")
        pdf = restart("download")
        (page,) = PdfReader(BytesIO(pdf)).pages
        self.assertIn("125 cents", page.extract_text())
        self.assertIn("2 invoices", page.extract_text())
        digest = hashlib.sha256(pdf).hexdigest()
        self.assertEqual(restart("calculate").strip(), b"False")
        self.assertEqual(restart("render").decode().strip(), digest)
        self.assertEqual(restart("download"), pdf)
        return pdf


if __name__ == "__main__":
    unittest.main()
