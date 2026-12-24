"""Mount inside an authenticated NiceGUI payment page."""

import json
from copy import deepcopy

from fastapi import HTTPException
from nicegui import run, ui

from handoff import ReportHandoff


async def match_panel(reports: ReportHandoff, load_payment, *, new_request=False):
    """Reload the authorized (owner, key, revision, batch) on each interaction."""
    client = ui.context.client
    status = ui.label("Checking receipt…")
    original = None

    def exchange(send):
        nonlocal original
        try:
            current = deepcopy(load_payment())
        except HTTPException:
            return "Payment unavailable. Reopen the page.", False
        if original is None:
            original = current
        if current != original:
            return "Payment changed. Reopen the page.", False
        try:
            action = reports.submit if send else reports.receipt
            saved = json.loads(action(*current).body)
        except HTTPException as exc:
            if not send and exc.status_code == 404:
                return "No receipt for this payment.", True
            if exc.status_code == 409:
                return "Receipt mismatch. Check the original payment.", False
            if exc.status_code == 503:
                return "Status unknown. Check the original queue.", False
            return "Check access and the approved payment.", False
        # The session may have changed while the database was busy.
        try:
            if load_payment() != original:
                return "Payment changed. Reopen the page.", False
        except HTTPException:
            return "Payment unavailable. Reopen the page.", False
        if saved["state"] == "pending":
            return "Pending. You can close this page.", False
        count = saved["result"]["minimumInvoices"]
        return ("No exact match." if count is None else f"Fewest invoices: {count}"), False

    async def update(*, send=False):
        nonlocal new_request
        if not check.enabled or (send and not submit.visible):
            return
        check.disable()
        if send:
            new_request = False
        submit.set_visibility(False)
        status.set_text("Checking receipt…")
        try:
            message, missing = await run.io_bound(exchange, send)
        finally:
            if not client.is_deleted:
                check.enable()
        if not client.is_deleted:
            status.set_text(message)
            new_request = new_request and missing
            submit.set_visibility(new_request)

    async def request():
        await update(send=True)

    submit = ui.button("Queue approved match", on_click=request).set_visibility(False)
    check = ui.button("Check receipt", on_click=update)
    await update()
