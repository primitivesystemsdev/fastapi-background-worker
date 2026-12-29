"""Expose only an app's existing invoice matches to an OpenAPI client."""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path
from fastapi.security import HTTPBearer

if __package__:
    from .handoff import ReportHandoff
    from .report_jobs.jobs import owner_key
    from .report_jobs.routes import Key, Pending, Succeeded
else:
    from handoff import ReportHandoff
    from report_jobs.jobs import owner_key
    from report_jobs.routes import Key, Pending, Succeeded


def invoice_tools(database, owner_for_token, payment_for, *, approved=None):
    """Authenticate the caller and load a permitted, immutable payment on every call.

    owner_for_token verifies the bearer and returns an owner ID or None.
    payment_for(owner, key) returns a row with revision and batch, or None.
    Omit approved to publish only the reader.
    """
    api = FastAPI(title="Invoice matches", docs_url=None, redoc_url=None)
    reports = ReportHandoff(database, approved)
    bearer = HTTPBearer()
    private = {"Cache-Control": "no-store"}

    def snapshot(
        key: Annotated[Key, Path(description="Existing payment ID, such as march.")],
        authorization=Depends(bearer),
    ):
        owner = owner_for_token(authorization.credentials)
        try:
            owner_key(owner)
        except ValueError:
            raise HTTPException(403, "Access required.", headers=private) from None
        row = payment_for(owner, key)
        if row is None:
            raise HTTPException(404, "Payment unavailable.", headers=private)
        return owner, key, row.revision, row.batch

    @api.get(
        "/matches/{key}", operation_id="read_invoice_match", response_model=Pending | Succeeded,
    )
    def read(record=Depends(snapshot)):
        """Read an existing match after a missed reply or restart. If pending, check later."""
        return reports.receipt(*record)

    if approved is not None:
        @api.post(
            "/matches/{key}", operation_id="queue_invoice_match",
            responses={202: {"model": Pending}, 200: {"model": Succeeded}},
        )
        def queue(record=Depends(snapshot)):
            """Queue a previously approved invoice match. For a lost reply, use read_invoice_match."""
            return reports.submit(*record)

    return api
