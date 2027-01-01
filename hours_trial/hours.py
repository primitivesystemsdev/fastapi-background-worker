"""Exercise one saved work log in-process. Synthetic sign-in, no listener."""
import argparse
import asyncio
import json
from io import BytesIO
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from finish_report import MAX_SNAPSHOT, approval
from handoff import ReportHandoff
from report_jobs.jobs import Jobs
from report_jobs.routes import Key

ROOT = Path(__file__).resolve().parent
DATABASE = ROOT / ".hours" / "queue.sqlite"


class WorkLog(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    minutes: list[Annotated[int, Field(gt=0, le=1440)]] = Field(min_length=1, max_length=30)
    quantum: int = Field(gt=0, le=60)


def current_owner():
    raise HTTPException(401)  # Only the local trial supplies a signed-in owner.


def make_app(row):
    app = FastAPI()

    def check_access(owner, key):
        if type(owner) is not int or owner != row["owner"] or key != row["id"]:
            raise HTTPException(404)

    def approved(owner, key, revision, batch):
        return row == dict(owner=owner, id=key, revision=revision, batch=batch)

    reports = ReportHandoff(DATABASE, approved, batch_model=WorkLog)

    @app.post("/hours/{key}")
    def request_hours(key: Key, owner=Depends(current_owner)):
        check_access(owner, key)
        return reports.submit(owner, key, row["revision"], row["batch"])

    @app.get("/hours/{key}")
    def read_hours(key: Key, owner=Depends(current_owner)):
        check_access(owner, key)
        return reports.receipt(owner, key, row["revision"], row["batch"])

    return app


class PageClosed(Exception):
    pass


async def trial(save):
    try:
        with (ROOT / "approved.json").open("rb") as f:
            data = f.read(MAX_SNAPSHOT + 1)
        approval(BytesIO(data))  # The worker checks the same snapshot format.
        row = json.loads(data)
        WorkLog.model_validate(row["batch"])
    except (OSError, ValueError, TypeError, RecursionError):
        raise SystemExit("Check the original synthetic approval.") from None

    app = make_app(row)
    app.dependency_overrides[current_owner] = lambda: 7
    if DATABASE.parent.is_symlink() or DATABASE.is_symlink():
        raise SystemExit("Use the original private directory and queue.")
    if save:
        jobs = Jobs(DATABASE)
        if row["revision"] != jobs.revision:
            raise SystemExit("Calculation changed. Check the reviewed revision.")
        if (row["owner"], row["id"]) != (7, "week-1"):
            raise SystemExit("Restore the approved owner and key.")
        try:
            DATABASE.parent.mkdir(mode=0o700)
            jobs.init()
        except FileExistsError:
            raise SystemExit("Keep the existing queue. Use read to check the receipt.") from None

    # Simulate a browser closing immediately after the response headers.
    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        if message["type"] == "http.response.start":
            status = message["status"]
            if save and status == 202:
                raise PageClosed
            if status != 200 or save:
                raise SystemExit(f"HTTP {status}. Stop and check the original files.")
        elif message["type"] == "http.response.body":
            receipt = json.loads(message["body"])
            print(receipt["id"], receipt["state"])
            if receipt["state"] == "succeeded":
                print(json.dumps(receipt["result"]))

    scope = {
        "type": "http", "method": "POST" if save else "GET",
        "path": "/hours/week-1", "headers": [], "query_string": b"",
    }
    try:
        await app(scope, receive, send)
    except PageClosed:
        print("POST /hours/week-1 returned 202. Page closed before the body.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["save", "read"])
    asyncio.run(trial(parser.parse_args().action == "save"))
