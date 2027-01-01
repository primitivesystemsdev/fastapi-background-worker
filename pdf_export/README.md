# Download a PDF after the client leaves

A user requests an invoice report and closes the tab. An operator finishes
it while the web app is stopped. On the next signed-in visit, the user
downloads the saved PDF.

## Keep the PDF you downloaded

In a private checkout on macOS or Linux, run this from the repository
root. Use Python 3.11+ and uv. Setup can download packages.

```sh
uv run --locked --group demo --with reportlab==5.2.0 --with pypdf==7.4.2 python -B -m pdf_export.try_report
```

Open `march-sample.pdf`. For the sample payment of 125 cents, the report
should say it takes at least two invoices. The worker saved the PDF before
the app restarted. The command verifies the next download against the first
one, prints the SHA-256 and keeps the file the app served.

This uses a temporary SQLite database and synthetic data. No server listens
on a port. The command accepts no arguments. It needs a directory that
supports hard links and stops if `march-sample.pdf` already exists. Move
that file before starting a new trial. A new trial starts with an empty queue.

### Run the check without keeping the file

```sh
uv run --locked --group demo --with reportlab==5.2.0 --with pypdf==7.4.2 python -B -m pdf_export.test_restart
```

The test matches a synthetic March payment of 125 cents to two invoices,
using separate processes. It removes its files when it ends. Setup can
download packages. ReportLab and pypdf are optional and outside `uv.lock`.
Both trials use pypdf to read the text the app served.

## Add the route

Keep your existing POST handler. Reuse [`reports`](../README.md#already-have-the-invoices-on-your-server)
and the [`payment` dependency](../README.md#stream-a-saved-report-with-fastapi)
from the parent README, then add this route. Include
[`report_pdf.py`](../report_pdf.py) next to `handoff.py`. The download
process doesn't need ReportLab.

```python
from fastapi import Depends
from report_pdf import report_pdf


@app.get("/payments/{key}/report.pdf")
def download_report(record=Depends(payment)):
    return report_pdf(reports, *record)
```

`payment` checks access and loads the approved snapshot with its original
revision. The GET only reads. It returns 202 with `pending` before the
calculation finishes, 202 with `awaiting_pdf` before the PDF is saved, and
200 with the file after that.

## Finish one report

Run this in an operator script from the repository root, with ReportLab
installed. Load `owner`, `key` and `row` from your trusted payment record.
Check operator approval for that exact snapshot and make sure no worker is active.
Keep [finish_report.py](../finish_report.py) and [run_worker.py](../run_worker.py)
beside the handoff. The operator needs a private queue file (mode 600).
Keep the owner's original `int` or `UUID` type, and use the app's absolute
`database` path.

```python
import json

from finish_report import run
from handoff import ReportHandoff
from report_pdf import build_report_pdf

reports = ReportHandoff(database, lambda *_: False)
record = (owner, key, row.revision, row.batch)

receipt = json.loads(reports.receipt(*record).body)
if receipt["state"] == "pending":
    snapshot = (owner, key, receipt["revision"], receipt["inputSha256"])
    run(database, snapshot, work=True)
digest = build_report_pdf(reports, *record)
```

`reports.receipt` verifies the revision and input digest against your
original payment record. The [approved pickup](../README.md#finish-one-approved-report)
checks them again on the row selected for this owner and key. On a mismatch,
stop and check the original record and queue. Never approve a replacement.

`build_report_pdf` checks the receipt, renders the saved result and stores
the file. It returns the PDF's SHA-256, or `None` if the calculation is
still pending.

## Resume safely

Make sure no other worker is active, then rerun the script with the same
database, key and snapshot. A finished calculation is left alone. If a PDF
is already saved, the build returns its existing hash.

If rendering stops, retry the build after fixing the cause. If the build
returns `None`, compare `row.revision` with
`reports.jobs.revision`. When they differ, [restore the original worker](../report_jobs/README.md#recover-work-left-by-an-upgrade).
Never swap in the current revision or approve the request again.

Stop on a 404 or 409 and check the original record. On 503, check the
database path and disk. For a 500, check the stored data. Keep
the database for inspection, since the helper won't rebuild a damaged PDF.

## Limits

- The app and operator script share one SQLite file on one host's local disk.
- Someone has to run the PDF step. The existing worker commands won't do it.
- PDFs are stored in SQLite, so keep them small. The template is fixed.
- The database holds invoice data and readable PDFs. Keep it and its backups
  private, outside the repository and any served folder.
- The PDF prints the request ID. Keep personal details out of that ID.

For the other tests, including two owners using the same key, run

```sh
uv run --locked --group demo --with reportlab==5.2.0 --with pypdf==7.4.2 python -B -m unittest -v pdf_export.test_report_pdf
```
