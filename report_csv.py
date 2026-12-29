"""Return a small CSV from a verified invoice match. Never queue or run work."""

import json

from fastapi import HTTPException
from fastapi.responses import JSONResponse, Response

_PRIVATE = {"Cache-Control": "no-store"}

CSV_RESPONSES = {
    200: {"description": "Completed match", "content": {"text/csv": {}}},
    202: {"description": "Still pending", "content": {"application/json": {}}},
}


def report_csv(reports, owner, key, revision, batch):
    """Pass the original server-side snapshot after checking access on this GET."""
    try:
        saved = json.loads(reports.receipt(owner, key, revision, batch).body)
        if saved["state"] == "pending":
            return JSONResponse({"state": "pending"}, status_code=202, headers=_PRIVATE)
        result = saved["result"]
        if (saved["state"] != "succeeded" or type(result) is not dict
                or set(result) != {"minimumInvoices"}):
            raise ValueError
        if type(batch["payment"]) is not int:
            raise ValueError
        count = result["minimumInvoices"]
        if count is not None and (type(count) is not int or not 1 <= count <= len(batch["invoices"])):
            raise ValueError
    except (KeyError, RecursionError, TypeError, ValueError):
        raise HTTPException(500, "Saved match is unreadable.", headers=_PRIVATE) from None

    # Only validated numbers and fixed labels. No invoice list, owner or request key.
    match = "no," if count is None else f"yes,{count}"
    return Response(
        f"payment_cents,matched,minimum_invoices\r\n{batch['payment']},{match}\r\n",
        media_type="text/csv",
        headers={**_PRIVATE, "Content-Disposition": 'attachment; filename="invoice-match.csv"'},
    )
