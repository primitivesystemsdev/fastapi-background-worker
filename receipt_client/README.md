# Read a saved FastAPI report after losing the 202

The payment handler saved March’s invoice match, but your client missed
the reply. Start a new client with the original approval and check the
same URL. A pending GET and a completed GET both return 200.

## Try it without a server

From a full checkout of this starter, use Python 3.11+, uv, Node 24.24+
on 24.x or 26.15.1+ on 26.x, and npm 11. Review [the capture](capture.py),
[the script](package.json) and [locked packages](package-lock.json) first. Setup can download dependencies.
In Bash or Zsh, run from the repository root.

```sh
umask 077
trial=$(mktemp -d) &&
uv run --locked --group demo python -EB -m receipt_client.capture "$trial/client" &&
cd "$trial/client" &&
npm ci --workspaces=false --ignore-scripts --include=dev --no-audit --no-fund &&
npm --workspaces=false --ignore-scripts run demo
```

Expect `One POST, lost 202, pending GET, other owner 404, succeeded GET, minimumInvoices=2`.

Python calls [the existing payment app](../test_payment_commit.py) in
process with temporary databases and synthetic owners. It withdraws
permission for another submission and runs one worker in a separate
process. The TypeScript demo generates types from that app’s OpenAPI,
then replays the recorded HTTP exchanges through `openapi-fetch`.
It drops the POST reply. It uses a temporary SQLite queue and opens no listener.
To repeat just the replay, rerun the last command in the same folder.

## Use the reader in your app

Keep [the response maps on your existing handlers](../README.md#already-have-the-invoices-on-your-server).
Install the versions in [package.json](package.json) and generate
`payment.d.ts` from your own schema with `openapi-typescript openapi.json -o payment.d.ts`. Copy [read-match.mts](read-match.mts)
beside it and adjust the route if your app uses a prefix. Pass your
authenticated client and the original approved ID, revision, input digest
and invoice count. Never derive the approval from the response.

```ts
import { readMatch } from "./read-match.mts";

const receipt = await readMatch(client, approval);
if (receipt.state === "succeeded") {
  console.log(receipt.result.minimumInvoices); // null means no exact match
}
```

The reader sends one GET. Check again later if pending. On error,
check the original account, payment and queue. Never POST to check
acceptance. Authorize each read on the server and discard in-flight
replies when the signed-in account changes. Keep the synthetic transport
and test identities in the demo.
