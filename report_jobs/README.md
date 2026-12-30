# Add a calculation to an existing FastAPI app

How few invoices could explain a payment of 125 cents? With invoices for
50 and 75 cents, the answer is two. Add an invoice for 125 cents and the
answer is one. Each request can supply a different batch. The API saves
the approved inputs to SQLite. A second process does the search.
Both run locally. You can test this with synthetic data and no account.

## Try two owners offline

From the directory containing this package, use Python 3.11+ with SQLite,
FastAPI, Pydantic 2 and HTTPX for the tests. These commands assume the
package name is `report_jobs`. Pick a name distinct from your app and installed
packages. Run this test in a compatible project environment or in isolation
with uv. Setup may download packages.

```sh
uv run --isolated --no-project --with fastapi==0.168.3 --with httpx==0.29.0 \
  python -EB -m unittest -v report_jobs.test_jobs
```

Expect six passing tests. One submits different batches for two
synthetic owners (`1` and `UUID(int=1)`) using the same request ID.
It drops the approval grants and reads the results after two separate
worker processes finish. Another runs a sales report from a temporary copy.
The others check request pickup and verify that replacement code, even
with only new line endings, leaves old work
pending and reports it. None opens a port or uses a real account.

## Connect your existing app

Review these files before using them. Keep a private directory on one
persistent local disk outside the application releases. Supply the **same
absolute path** in `REPORT_DB` to the API and worker through trusted
deployment configuration. Initialize the file once, never on startup.
For a new private directory on a development machine, run this from
the parent of `report_jobs` and use the same path in both terminals.

Already have a queue or lost a reply? Skip setup. Restore the original
`REPORT_DB` and check the receipt as the same owner.

Use Python 3.11+ in both terminals. The Bash and Zsh examples use
`python3`. If you ran the starter with uv, you can use
`./.venv/bin/python` from the project root instead. Running `uv run`
doesn’t activate that environment in your shell.

```sh
if [[ -n ${REPORT_DB:-} ]]; then
  echo 'REPORT_DB is already set. Check the original queue.' >&2
else
  python3 -ISB -c 'import sqlite3, sys
if sys.version_info < (3, 11): raise SystemExit("Use Python 3.11 or later.")' &&
    mkdir -m 700 "$HOME/.report-jobs" &&
    export REPORT_DB="$HOME/.report-jobs/reports.sqlite" &&
    python3 -EBS -m report_jobs init "$REPORT_DB"
fi
```

Wait for `Created the queue.` Set the same absolute `REPORT_DB` in the
other terminal. Stop on any error. If an earlier command created the
directory but couldn’t find Python, confirm the directory is new and
empty and the path is unchanged. Then run just the corrected `init` line.
If the worker cannot open it, check the absolute path, disk mount and
permissions in both terminals. Keep the original queue. Running `init` at
a new path would leave the old requests behind.

Mount the router in your existing FastAPI app. Here `current_owner` is
your app's authentication dependency. It must check access on every read
and submission. Return a stable `int` from 1 through `2**63 - 1` or a
`uuid.UUID` object. For an authenticated record with a UUID string,
convert it inside that dependency with `uuid.UUID(current_user.user_id)`.
Strings and booleans are rejected. Keep owner IDs and their types stable.
Never reassign them. Keep your normal request size limits, permissions
and CSRF controls.

SQLite stores tagged text so `1` and `uuid.UUID(int=1)` have separate
receipts. The approval function receives the original typed ID. Initialize
a fresh database for this queue. Leave any stock forecast database in place.

```python
import os
from report_jobs.routes import reports

app.include_router(
    reports(os.environ["REPORT_DB"], current_owner, approved),
    prefix="/api",
)
```

Supply a synchronous `approved(owner, key, revision, batch)` function.
Return `True` only for an existing, explicit operator approval of **all
four values**. Check trusted server records. Neither a user field nor
possession of the URL grants permission. The revision is the SHA-256 of
the reviewed `calculation.py` bytes. A batch is a validated dictionary
with whole cents. Acceptance authorizes later work even if the grant is
removed. Removing the grant blocks another POST, even for an exact replay.
See `test_jobs.py` for a synthetic policy.

1. Save a unique ID before sending anything. After approval, POST
   `{"invoices":[50,75],"payment":125}` to `/api/reports/march`.
   Expect 202 while pending. Use a fresh ID for each different request.
2. If the reply is lost, GET that same path with the same signed-in
   owner. Match the revision and `inputSha256` to the approved values.
   Compute the latter with `hashlib.sha256(encode(batch).encode()).hexdigest()`
   using `encode` from `report_jobs.jobs`. A missing or mismatched
   receipt needs investigation. Never grant another approval to recover.
3. To run the oldest pending job for this revision, even with the app stopped,
   run `python3 -EBS -m report_jobs work "$REPORT_DB"` from the same release.
   Run once per job. Restart the app if needed and GET the original path.
   Expect `succeeded` and `{"minimumInvoices":2}` in `result`.

A matching, still-approved POST replays the pending or completed receipt
(202 or 200). Changed data or revision under an already used owner and
ID returns 409 after authorization. Another owner sees 404 until they have
a receipt of their own. A receipt survives redeploys as long as the file
survives. Restore the original reviewed release to finish its pending work.

A 503 means the queue could not confirm the save or lookup. A POST may
have committed. Check the original disk and `REPORT_DB`, then GET the same
ID as the same owner. Never repeat the POST or initialize a replacement
queue to recover a reply.

Receipt lookup and worker pickup normally read the queue in read-only
mode. If SQLite needs to roll back an interrupted write, they retry once
with write access to the existing file. Keep the journal in place and
allow writes to the file and its directory for recovery. Neither operation
creates a missing queue.

## Recover work left by an upgrade

`work` exits with status 1 if it finds no job for its own revision but
approved work is pending under another. An empty or fully completed queue
exits with 0. This check is read-only and runs only when no job was saved.

Changing only the line endings of `calculation.py` also changes its revision.
Use the release that accepted the original work.

1. Keep the queue file. Do not run `init`, edit rows or approve again.
2. Restore the original reviewed release and its Python environment in a
   separate directory. Keep the package name and exact file bytes.
3. GET a pending receipt as its owner. From the restored package's parent,
   compare its `revision` with the output of this command. Stop if they differ.

   ```sh
   python3 -ISB -c 'import hashlib, pathlib
   print(hashlib.sha256(pathlib.Path("report_jobs/calculation.py").read_bytes()).hexdigest())'
   ```

4. From that same directory, run
   `python3 -EBS -m report_jobs work "$REPORT_DB"` once per job, using the
   original absolute path. Then return to the new release.

Older releases can report no work and exit successfully while jobs for a
different revision remain pending. Check the saved receipts again. Run
newer work from its own reviewed release.

## Adapt the calculation

Have a request model already? Keep it in your app. Use the same owner
and approval dependencies as above. Pass the Pydantic class when mounting
the router. Leave out `batch_model` for invoices.

```python
import os
from pydantic import BaseModel, ConfigDict, Field
from report_jobs.routes import reports


class Sales(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    amounts: list[int] = Field(min_length=1, max_length=100)
    fee: int = 0


app.include_router(
    reports(os.environ["REPORT_DB"], current_owner, approved, batch_model=Sales),
    prefix="/api",
)
```

Use this **instead of** the earlier mount. For a new sales queue, replace
`calculation.py` in a separate copy before starting the API or worker.

```python
def calculate(batch):
    return {"total": sum(batch["amounts"]) - batch["fee"]}
```

For example, the POST body `{"amounts":[17,23]}` becomes
`{"amounts":[17,23],"fee":0}`. Approve that validated `model_dump()`
with the original owner, key and new revision. Keep defaults deterministic
so the same request gives the same input digest. Follow the same save,
GET and pickup steps above with `/api/reports/may`. Expect `{"total":40}`.
Keep the invoice demo and its queue on the original code.

Return a nonempty JSON object. Each encoded input and output must fit
in 64 KiB. The default invoice model accepts up
to 100 invoices and amounts up to 250,000 cents. No exact match returns
`{"minimumInvoices":null}`. The worker command uses `-S`, which skips
site-packages. Keep this example self-contained with the standard library.

Only `calculation.py` is hashed. Keep each release immutable, including
its Python runtime. A changed helper or dependency with unchanged
`calculation.py` can run an old request under new behavior. For any such
change, update a revision comment in `calculation.py` before starting
the new API or worker. Keep the original environment to finish old work.

Use one trusted worker at a time. An interruption can repeat work. A
failure leaves the job pending and can block later jobs of that revision.
Investigate before retrying. Keep irreversible effects out of the function.
Inputs and results stay on disk until you retire the file. This example
has no automatic cleanup, scheduler, quotas or multi-host coordination.
