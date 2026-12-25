"""Optional saved PDF for one completed report in an existing FastAPI app.

After reports.jobs.work_request(owner, key), the operator runs the build step:

    build_report_pdf(reports, owner, key, revision, batch)

An existing authorized, synchronous handler only returns the saved bytes:

    @app.get("/payments/{key}/report.pdf")
    def download(record=Depends(payment)):
        return report_pdf(reports, *record)

Here `reports` is a handoff.ReportHandoff, and `payment` authenticates the owner
and loads the immutable server-side (owner, key, revision, batch).
"""

import hashlib
import json
import sqlite3
from io import BytesIO

from fastapi import HTTPException
from fastapi.responses import JSONResponse, Response

if __spec__ is not None and __spec__.parent:
    from .report_jobs.jobs import owner_key
else:
    from report_jobs.jobs import owner_key

_PRIVATE = {"Cache-Control": "no-store"}


def _unreadable():
    return HTTPException(500, "Saved report is unreadable.", headers=_PRIVATE)


def _unavailable():
    return HTTPException(503, "Report storage is unavailable.", headers=_PRIVATE)


def _conclusion(receipt, invoices):
    """Return None while pending, a fixed sentence when done, or raise."""
    if receipt["state"] == "pending":
        return None
    result = receipt["result"]
    if (receipt["state"] != "succeeded" or type(result) is not dict
            or set(result) != {"minimumInvoices"}):
        raise ValueError
    count = result["minimumInvoices"]
    if count is None:
        return "No combination of these invoices matches the payment exactly."
    if type(count) is not int or not 1 <= count <= invoices:
        raise ValueError
    if count == 1:
        return "One invoice matches this payment."
    return f"This payment takes at least {count} invoices to match."


def _verified(reports, owner, key, revision, batch):
    """Return the matching receipt and its conclusion. Its HTTP errors propagate."""
    try:
        receipt = json.loads(reports.receipt(owner, key, revision, batch).body)
        return receipt, _conclusion(receipt, len(batch["invoices"]))
    except (AttributeError, KeyError, RecursionError, TypeError, ValueError):
        raise _unreadable() from None


def _binding(owner, receipt):
    """Tie a document to the owner, revision, input and complete receipt."""
    data = json.dumps(
        [owner_key(owner), receipt], sort_keys=True, allow_nan=False, separators=(",", ":")
    )
    digest = hashlib.sha256(data.encode()).hexdigest()
    return receipt["revision"], receipt["inputSha256"], digest


def _load(reports, owner, receipt):
    """Return verified (sha256, pdf) from a read-only connection, or None."""
    try:
        with reports.jobs.connect("ro") as db:
            # The first build creates the table, so its absence is not an error.
            if db.execute("""
                SELECT 1 FROM sqlite_master WHERE type='table' AND name='report_pdfs'
            """).fetchone() is None:
                return None
            row = db.execute("""
                SELECT revision, input_sha256, receipt_sha256, sha256, pdf
                FROM report_pdfs WHERE owner=? AND request_id=?
            """, (owner_key(owner), receipt["id"])).fetchone()
    except sqlite3.Error:
        raise _unavailable() from None
    if row is None:
        return None
    *binding, digest, pdf = row
    if (tuple(binding) != _binding(owner, receipt) or type(pdf) is not bytes
            or not pdf.startswith(b"%PDF-")
            or hashlib.sha256(pdf).hexdigest() != digest):
        raise _unreadable()
    return digest, pdf


def _render(key, payment, conclusion):
    """Draw plain strings on one page. No markup, images or remote resources."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen.canvas import Canvas

    output = BytesIO()
    canvas = Canvas(output, pagesize=A4, pageCompression=0, invariant=1)
    canvas.setTitle("Invoice report")
    canvas.setFont("Helvetica-Bold", 16)
    canvas.drawString(56, 770, "Invoice report")
    # At this fixed width, even a 64-character request ID fits on one line.
    canvas.setFont("Courier", 10)
    canvas.drawString(56, 735, f"Request ID: {key}")
    canvas.drawString(56, 715, f"Payment: {payment} cents")
    canvas.drawString(56, 695, conclusion)
    canvas.showPage()
    canvas.save()
    return output.getvalue()


def _save(reports, owner, receipt, pdf):
    """Commit the first document for this owner and key. Never replace one."""
    try:
        with reports.jobs.connect("rw") as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS report_pdfs (
                    owner TEXT NOT NULL, request_id TEXT NOT NULL,
                    revision TEXT NOT NULL, input_sha256 TEXT NOT NULL,
                    receipt_sha256 TEXT NOT NULL, sha256 TEXT NOT NULL,
                    pdf BLOB NOT NULL,
                    UNIQUE(owner, request_id)
                )
            """)
            db.execute("""
                INSERT INTO report_pdfs (owner, request_id, revision, input_sha256,
                                         receipt_sha256, sha256, pdf)
                VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(owner, request_id) DO NOTHING
            """, (owner_key(owner), receipt["id"], *_binding(owner, receipt),
                  hashlib.sha256(pdf).hexdigest(), pdf))
    except sqlite3.Error:
        raise _unavailable() from None


def build_report_pdf(reports, owner, key, revision, batch):
    """Save one PDF and return its stored SHA-256, or None while pending.

    Safe to repeat. An existing document is verified, never rebuilt.
    """
    receipt, conclusion = _verified(reports, owner, key, revision, batch)
    if conclusion is None:
        return None
    saved = _load(reports, owner, receipt)
    if saved is None:
        # No connection is open while rendering, so check the receipt again after.
        pdf = _render(receipt["id"], batch["payment"], conclusion)
        if _verified(reports, owner, key, revision, batch) != (receipt, conclusion):
            raise _unreadable()
        _save(reports, owner, receipt, pdf)
        # Another build may have won. Only report what is actually stored.
        saved = _load(reports, owner, receipt)
        if saved is None:
            raise _unreadable()
    return saved[0]


def report_pdf(reports, owner, key, revision, batch):
    """Return the verified saved bytes, or 202 until they exist. Never renders."""
    receipt, conclusion = _verified(reports, owner, key, revision, batch)
    if conclusion is None:
        return JSONResponse({"state": "pending"}, status_code=202, headers=_PRIVATE)
    saved = _load(reports, owner, receipt)
    if saved is None:
        return JSONResponse({"state": "awaiting_pdf"}, status_code=202, headers=_PRIVATE)
    digest, pdf = saved
    return Response(pdf, media_type="application/pdf", headers={
        **_PRIVATE,
        "Content-Disposition": 'attachment; filename="invoice-report.pdf"',
        "ETag": f'"{digest}"',
        "X-Content-Type-Options": "nosniff",
    })
