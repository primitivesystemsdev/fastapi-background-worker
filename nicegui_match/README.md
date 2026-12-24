# Reopen an invoice match after NiceGUI stops

Two customers have a payment called `close`. One needs two invoices to
explain it. The other needs one. Stop the UI server, run the worker and
open the same page again. Each customer should see only their own answer.

Use [NiceGUI’s global worker](https://github.com/zauberzeug/nicegui/tree/main/examples/global_worker)
for shared progress during an app run. This panel reads a saved receipt
when a customer returns, even after the server exits.

## Try it without a browser

From a full starter checkout, use Python 3.11+ and uv. The first run may
download packages. Copier omits this optional directory.

```sh
uv run --locked --group demo --with nicegui==4.2.0 --with pytest==9.1.1 \
  python -B -m nicegui_match.check
```

[The check](check.py) uses NiceGUI’s test user, synthetic payments and a
temporary queue. Three fresh UI processes queue the matches, recover the
pending receipts and read the results. Only the first has approval.
Two worker runs happen while the UI is down. Look for `Fewest invoices: 2`,
`Fewest invoices: 1` and a final idle worker. No listener or account is needed.

## In your authenticated payment page

Use [the starter’s handoff](../README.md#already-have-the-invoices-on-your-server)
with NiceGUI 4.2.0. The panel only needs NiceGUI in addition to the starter.
Your app supplies the session, payment lookup and approval policy below.

```python
from fastapi import Depends
from nicegui import ui
from handoff import ReportHandoff
from nicegui_match.panel import match_panel

reports = ReportHandoff(database, approved)


@ui.page("/payments/{key}")
async def payment(key: str, session=Depends(current_session)):
    def load_payment():
        owner = require_active_owner(session)
        row = payments.for_owner(owner, key)
        return owner, key, row.revision, row.batch

    await match_panel(reports, load_payment)
```

- Pass a server-side session reference. Recheck it and the customer’s
  access on every lookup. Return the original committed snapshot or raise
  `HTTPException`. Use thread-safe synchronous lookups with fresh database
  connections. [The panel](panel.py) calls them through `run.io_bound`.
  A successful lookup checks the payment again before showing the result.
  Keep the lookup read-only and disconnect the page when its session ends.
- Opening the page and clicking **Check receipt** only read the saved job.
  For a new, explicitly approved match, pass `new_request=True` to offer
  **Queue approved match**. Only the click submits. Your server must still
  verify the owner, key, revision and exact batch. Never infer permission
  from a missing receipt.
- For a pending receipt, run `python -EBS -m report_jobs work "$REPORT_DB"`
  from the same starter version. Use the same absolute database path on
  private local disk. One worker takes the oldest pending match for that
  revision. A crash can repeat the pure calculation.
- If a reply is lost, reopen in the default read-only mode. Stop on an
  absent or mismatched receipt and check the original queue. A result
  counts invoices and never authorizes a payment.
