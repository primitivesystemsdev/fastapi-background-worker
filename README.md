# A FastAPI starter for your first background worker

How few invoices could explain a 125-cent payment? FastAPI saves an approved
batch and returns a receipt. You can stop the app, run the calculation in
another process, then read the result from a fresh app. Both processes use
one SQLite file on the same machine.

Keep quick calculations in the request. For a short callback that can be
lost when the app stops, try [FastAPI BackgroundTasks](https://fastapi.tiangolo.com/tutorial/background-tasks/).
Choose this worker when you need to pick up a saved job after the app exits.
The example uses tiny amounts so you can see the handoff in seconds.

Already using the [Full Stack FastAPI Template](https://github.com/primitivesystemsdev/examples/blob/main/python/first_worker/full-stack-fastapi.md)?
Keep its sign-in and add the report router to the backend. The guide
includes a restart test with two users and a temporary queue.

## Try a restart

Choose **Use this template** on GitHub or download the files. Open a terminal
at the repository root.
With Python 3.11+ and uv, run this synthetic test. The first run may download
dependencies. It needs no account, credentials, server or open port.

```sh
uv run --locked --group demo python -B test_restart.py
```

Look for `pending`, then `succeeded` and `{"minimumInvoices": 2}`. The test
discards the POST response body and exits that process. It checks the receipt
by GET, runs a separate worker, checks the result and confirms a second worker
has nothing to do. The temporary queue is removed when the test ends.

## Keep your own queue

From Bash or Zsh, review [the calculation](report_jobs/calculation.py) and the
two [synthetic batches](demo.py). To approve just `march` (50 and 75 cents),
initialize a new private queue once and save the path it prints.

```sh
state=$(mktemp -d "$HOME/invoice-demo.XXXXXX") &&
  export REPORT_DB="$state/jobs.sqlite" &&
  printf '%s\n' "$REPORT_DB" &&
  uv run --locked --group demo python -EBS -m report_jobs init "$REPORT_DB" &&
  uv run --locked --group demo python -B demo.py approve march
```

The app has now stopped. Even if you missed the reply, **check the original
receipt**. In a fresh shell, export `REPORT_DB` with the saved absolute
path first. This checks the ID, calculation revision and input digest.

```sh
uv run --locked --group demo python -B demo.py receipt march
```

If the receipt is pending, run the worker once, then read again. If already
complete, keep the result. Stop if the receipt is missing or mismatched.

```sh
uv run --locked --group demo python -EBS -m report_jobs work "$REPORT_DB" &&
  uv run --locked --group demo python -B demo.py receipt march
```

After an edit to `calculation.py`, the new worker skips older jobs.
For a pending job, use the original release with the same `REPORT_DB`.
Review the new calculation before changing `REVIEWED` in `demo.py` for
new requests. Once you change that pin, check old receipts from the
original release too.

Try `april` with the same queue and a new approval. Start at `approve april`,
then use `receipt april` around the worker step. The extra 125-cent invoice
brings the answer down to one. Use a new key for each new batch.
If a lookup fails, check the path and restore the original queue. Never
initialize a replacement just to check an earlier request.

## Bring your own app

- [app.py](app.py) builds the FastAPI app with `POST /reports/{key}` and
  `GET /reports/{key}`. Supply an authenticated owner dependency and a
  server-side approval check for the exact owner, key, revision and payload.
  The [router guide](report_jobs/README.md#connect-your-existing-app) shows
  how to mount it in an existing app with an optional `/api` prefix.
- [demo.py](demo.py) uses HTTPX in process. It assumes one fictional owner
  and grants approval only during the explicit local POST. Keep that policy
  out of a real server. HTTPX belongs to the `demo` dependency group.
- Change the [input model](report_jobs/routes.py) and pure calculation
  together. A worker handles the oldest pending job for its revision.
  Keep one worker, one private persistent disk and the original code for
  outstanding work. A crash can repeat work. Use this for bounded JSON
  calculations, never for charging a card or sending an email.

## Source

This starter includes the app, demo, tests, worker and [coding agent guide](AGENTS.md).
The worker files and [MIT license](LICENSE) come from the Primitive Systems
[FastAPI example](https://github.com/primitivesystemsdev/examples/tree/78f37bb746fa1b322c924fa1c5f9df520a7dbfd5/python/first_worker/app_jobs)
in [release 0.0.3](https://github.com/primitivesystemsdev/examples/releases/tag/python-worker-78f37bb7).
[Original file digests](worker.sha256) let you check the starting copy.
