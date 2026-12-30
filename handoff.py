"""Use a committed snapshot inside existing synchronous FastAPI handlers."""

import hashlib
import json
import sqlite3

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, TypeAdapter

if __spec__ is not None and __spec__.parent:
    from .report_jobs.jobs import Conflict, Jobs, encode, owner_key
    from .report_jobs.routes import Batch, Key, Pending, Succeeded
else:
    from report_jobs.jobs import Conflict, Jobs, encode, owner_key
    from report_jobs.routes import Batch, Key, Pending, Succeeded

_KEY = TypeAdapter(Key)
_PRIVATE = {"Cache-Control": "no-store"}


# FastAPI cannot infer receipt models from a returned JSONResponse. Describe the
# receipts on the host's existing routes without adding a request body.
SUBMIT_RESPONSES = {
    200: {"model": Succeeded, "description": "Previously completed"},
    202: {"model": Pending, "description": "Saved. Read the same ID for the result."},
    403: {"description": "Access or approval required"},
    404: {"description": "Payment unavailable"},
    409: {"description": "ID already used for other work"},
    503: {"description": "Save unconfirmed. Read the original receipt before retrying."},
}
RECEIPT_RESPONSES = {
    200: {"model": Pending | Succeeded},
    403: {"description": "Access required"},
    404: {"description": "Payment or receipt unavailable"},
    409: {"description": "Receipt does not match the saved request"},
    503: {"description": "Check the original queue"},
}


def _validate(owner, key, batch, batch_model):
    try:
        owner_key(owner)
    except ValueError:
        raise HTTPException(403, "Invalid owner.", headers=_PRIVATE) from None
    try:
        _KEY.validate_python(key, strict=True)
        # Approval covers a committed snapshot. Never normalize it again on pickup.
        snapshot = encode(batch)
        data = batch_model.model_validate(json.loads(snapshot), strict=True)
        if encode(data.model_dump()) != snapshot:
            raise ValueError
        return snapshot
    except (TypeError, ValueError, OverflowError, RecursionError):
        raise HTTPException(422, "Invalid saved ID or batch.", headers=_PRIVATE) from None


class ReportHandoff:
    def __init__(self, database, approved, *, batch_model: type[BaseModel] = Batch):
        if (not isinstance(batch_model, type) or batch_model is BaseModel
                or not issubclass(batch_model, BaseModel)):
            raise TypeError("Supply a Pydantic request model class.")
        self.batch_model = batch_model
        self.jobs = Jobs(database)
        self.approved = approved

    def submit(self, owner, key, revision, batch):
        """Only submit the exact reviewed snapshot under the reviewed code."""
        snapshot = _validate(owner, key, batch, self.batch_model)
        if (
            revision != self.jobs.revision
            or self.approved(owner, key, revision, json.loads(snapshot)) is not True
        ):
            raise HTTPException(403, "Approval required.", headers=_PRIVATE)
        try:
            saved = self.jobs.submit(owner, key, json.loads(snapshot))
        except Conflict:
            raise HTTPException(409, "ID already used for other work.", headers=_PRIVATE) from None
        except sqlite3.Error:
            raise HTTPException(
                503, "Save unknown. Check the original receipt.", headers=_PRIVATE,
            ) from None
        status = 202 if saved["state"] == "pending" else 200
        return JSONResponse(saved, status_code=status, headers=_PRIVATE)

    def receipt(self, owner, key, revision, batch):
        """Verify the original snapshot without reapproving or enqueueing."""
        snapshot = _validate(owner, key, batch, self.batch_model)
        try:
            saved = self.jobs.read(owner, key)
        except sqlite3.Error:
            raise HTTPException(503, "Check the original queue.", headers=_PRIVATE) from None
        if saved is None:
            raise HTTPException(404, "No receipt for this owner and ID.", headers=_PRIVATE)
        digest = hashlib.sha256(snapshot.encode()).hexdigest()
        if (saved["revision"], saved["inputSha256"]) != (revision, digest):
            raise HTTPException(409, "Receipt does not match the saved request.", headers=_PRIVATE)
        return JSONResponse(saved, headers=_PRIVATE)
