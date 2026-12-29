# Reopen one invoice match in Open WebUI

The same account can read both March and April. A new chat only needs
the March answer. Give it [a reader for one saved approval](reader.py).
It keeps the existing `read_invoice_match` tool and its single `key`
argument. It exposes no queue or worker command.

## Lost the queue reply?

Use the original app and owner. Skip setup and submission. With the
read-only connection enabled, give the new chat the exact payment ID
your app saved. For the synthetic March payment, ask

> Call `read_invoice_match` once with `key` set to `march`. Show the
> receipt and stop.

Missing the original response? From the starter root, an operator can
read just the comparison fields from the [private approval JSON](../README.md#finish-one-approved-report).
Set `APPROVAL` to its original path. Keep the file out of chat.

```sh
python3 -EBS -c '
import json, sys
from finish_report import approval
_, key, revision, digest = approval(sys.stdin.buffer)
print(json.dumps(dict(id=key, revision=revision, inputSha256=digest)))
' < "$APPROVAL"
```

Compare all three fields with the actual tool receipt. Verify the account
separately. Two owners can have the same key and input. On any error,
missing receipt or mismatch, stop. Never guess another ID or resubmit.

For `pending`, check with the operator. Only an authorized operator with
no active pickup should [finish the selected request](../README.md#finish-one-approved-report)
outside chat. Read the same key again. Use the verified app receipt for
the `succeeded` result.

## Give a connection access to one report

From a full starter checkout, use the [existing Open WebUI setup](../README.md#ask-for-an-invoice-match-in-open-webui)
with this mount in place of the general tools. Select the original database
and approval file on your server. Set `approval_path` to the file’s
`pathlib.Path`.

```python
from open_webui_match.reader import saved_match_reader

with approval_path.open("rb") as snapshot:
    reader = saved_match_reader(database, owner_for_token, payments.for_owner, snapshot)
app.mount("/invoice-tools", reader)
```

The reader loads one selection at startup. Your callbacks still verify
the caller and current payment access on every matching read. Another owner or key,
a revoked payment, changed revision or reordered invoices cannot return
the saved answer. If the snapshot fails to load, stop.

Keep the connection restricted to the intended operator. A shared app
key still represents one owner. Enable only this reader in the new chat
and share only IDs, receipt metadata and results the model may see.

## Try it without a model

From the starter root with Python 3.11+ and uv, run the [check](check.py).
The first run may download packages. Copier omits this optional directory.

```sh
uv run --locked --group demo python -B -m open_webui_match.check
```

The check uses in-process OpenAPI clients, a temporary SQLite file and a
separate worker. It drops the queue response body and reopens the same
`march` request from a new reader. Expect two invoices. The other owner's
`march` and this owner's `april` stay pending. No listener, account or
Open WebUI installation is needed.
