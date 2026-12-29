"""Optional htmx status fragment for an existing authorized, synchronous handler.

    @app.get("/payments/{key}/report")
    def report(request: Request, record=Depends(payment)):
        return report_status(reports, *record, request.url.query,
                             prefix=request.scope.get("root_path", ""))

Here `payment` authenticates the owner and loads the immutable server-side
(owner, key, revision, batch). Pass "" as the query to embed the first fragment.
"""

import json
import re

from fastapi import HTTPException
from fastapi.responses import HTMLResponse

LIMIT = 5  # Automatic refreshes per page load.
_CHECKS = {"": 0, **{f"check={n}": n for n in range(1, LIMIT + 1)}}
_PRIVATE = {"Cache-Control": "no-store"}


def _conclusion(saved, invoices):
    """Return None while pending, a fixed sentence when done, or raise."""
    if saved["state"] == "pending":
        return None
    result = saved.get("result")
    if (saved["state"] != "succeeded" or type(result) is not dict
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


def report_status(reports, owner, key, revision, batch, query, *, prefix="", download_csv=False):
    """Render one verified receipt. Errors propagate and never schedule a refresh."""
    if not isinstance(prefix, str) or not re.fullmatch(r"(?:/[a-zA-Z0-9_-]+)*", prefix):
        raise ValueError("Use an empty prefix or a mount path such as /app/billing.")
    check = _CHECKS.get(query)
    if check is None:
        raise HTTPException(422, "Invalid refresh counter.", headers=_PRIVATE)
    try:
        saved = json.loads(reports.receipt(owner, key, revision, batch).body)
        text = _conclusion(saved, len(batch["invoices"]))
    except ValueError:
        raise HTTPException(500, "Saved result is unreadable.", headers=_PRIVATE) from None

    url = f"{prefix}/payments/{key}/report"  # receipt() has validated the key.
    poll = link = ""
    if text is None:
        link = f' <a href="{url}" hx-boost="false">Refresh status</a>'
        text = "Waiting for the worker."
        if check < LIMIT:
            # Replace only this fragment and leave the page URL alone.
            poll = (f' hx-get="{url}?check={check + 1}" hx-trigger="load delay:5s"'
                    ' hx-swap="outerHTML" hx-target="this" hx-params="none"'
                    ' hx-push-url="false"')
        else:
            text += " Automatic checks have stopped."
    elif download_csv:
        link = f' <a href="{url}.csv" hx-boost="false">Download CSV</a>'
    # hx-history="false" keeps the page containing this out of htmx's local cache.
    return HTMLResponse(
        f'<section hx-history="false"{poll}><p role="status">{text}{link}</p></section>',
        headers=_PRIVATE,
    )
