"""Use a committed snapshot inside existing synchronous FastAPI handlers."""

import hashlib
import sqlite3

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter

if __spec__ is not None and __spec__.parent:
    from .report_jobs.jobs import Conflict, Jobs, encode, owner_key
    from .report_jobs.routes import Batch, Key
else:
    from report_jobs.jobs import Conflict, Jobs, encode, owner_key
    from report_jobs.routes import Batch, Key

_KEY = TypeAdapter(Key)
_PRIVATE = {"Cache-Control": "no-store"}


def _validate(owner, key, batch):
    try:
        owner_key(owner)
    except ValueError:
        raise HTTPException(403, "Invalid owner.", headers=_PRIVATE) from None
    try:
        _KEY.validate_python(key, strict=True)
        if type(batch) is not dict:
            raise ValueError
        return Batch.model_validate(batch)
    except ValueError:
        raise HTTPException(422, "Invalid saved ID or batch.", headers=_PRIVATE) from None


class ReportHandoff:
    def __init__(self, database, approved):
        self.jobs = Jobs(database)
        self.approved = approved

    def submit(self, owner, key, revision, batch):
        """Only submit the exact reviewed snapshot under the reviewed code."""
        data = _validate(owner, key, batch)
        if (
            revision != self.jobs.revision
            or self.approved(owner, key, revision, data.model_dump()) is not True
        ):
            raise HTTPException(403, "Approval required.", headers=_PRIVATE)
        try:
            saved = self.jobs.submit(owner, key, data.model_dump())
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
        data = _validate(owner, key, batch)
        try:
            saved = self.jobs.read(owner, key)
        except sqlite3.Error:
            raise HTTPException(503, "Check the original queue.", headers=_PRIVATE) from None
        if saved is None:
            raise HTTPException(404, "No receipt for this owner and ID.", headers=_PRIVATE)
        digest = hashlib.sha256(encode(data.model_dump()).encode()).hexdigest()
        if (saved["revision"], saved["inputSha256"]) != (revision, digest):
            raise HTTPException(409, "Receipt does not match the saved request.", headers=_PRIVATE)
        return JSONResponse(saved, headers=_PRIVATE)
