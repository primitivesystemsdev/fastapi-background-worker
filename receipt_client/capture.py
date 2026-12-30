"""Use the existing payment handler, synthetic identities and temporary databases."""

import argparse
import asyncio
import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from httpx import ASGITransport, AsyncClient

from report_jobs.jobs import Jobs, encode
from test_payment_commit import payment_app

REVIEWED = "c30f883cd0d825adebbfa73f635be3e89ac3d5fa3bfb42c727e70d6f8bd30407"


async def capture(root):
    queue, payments = root / "queue.sqlite", root / "payments.sqlite"
    jobs = Jobs(queue)
    if jobs.revision != REVIEWED:
        raise RuntimeError("Use the original starter calculation for this example.")
    jobs.init()
    batch = {"invoices": [50, 75], "payment": 125}
    payload = encode(batch)
    approval = {
        "id": "march", "revision": REVIEWED, "invoiceCount": len(batch["invoices"]),
        "inputSha256": hashlib.sha256(payload.encode()).hexdigest(),
    }
    with closing(sqlite3.connect(payments)) as db, db:
        db.execute("""CREATE TABLE payments(
            owner INTEGER, id TEXT, revision TEXT, snapshot TEXT,
            granted INTEGER, requested INTEGER, PRIMARY KEY(owner, id))""")
        db.execute("INSERT INTO payments VALUES(1, 'march', ?, ?, 1, 0)", (REVIEWED, payload))

    def connect():
        return sqlite3.connect(payments.as_uri() + "?mode=rw", uri=True)

    exchanges = []

    async def record(owner, method):
        app = payment_app(connect, queue, lambda: owner)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://synthetic.invalid") as api:
            reply = await api.request(method, "/payments/march/match")
        exchanges.append({
            "owner": owner, "method": method, "url": str(reply.request.url),
            "status": reply.status_code, "mime": reply.headers["content-type"], "body": reply.text,
        })
        return app

    app = await record(1, "POST")
    with closing(connect()) as db, db:
        db.execute("UPDATE payments SET granted=0")  # Remove permission for another POST.
    await record(1, "GET")
    subprocess.run(
        [sys.executable, "-EBS", "-m", "report_jobs", "work", str(queue)],
        check=True, timeout=15,
    )
    await record(2, "GET")
    await record(1, "GET")
    return app.openapi(), {"approval": approval, "exchanges": exchanges}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new private directory for the client")
    output = parser.parse_args().output
    output.mkdir(mode=0o700)
    with TemporaryDirectory() as folder:
        schema, trace = asyncio.run(capture(Path(folder).resolve()))
    for name, data in (("openapi.json", schema), ("trace.json", trace)):
        (output / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    for name in ("demo.mts", "read-match.mts", "package.json", "package-lock.json"):
        shutil.copyfile(Path(__file__).with_name(name), output / name)
