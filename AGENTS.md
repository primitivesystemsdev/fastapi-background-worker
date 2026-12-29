# Working on this FastAPI app

- **Lost the POST reply?** Skip setup and the restart test. For `demo.py`,
  restore the original `REPORT_DB` and [read the receipt](README.md#check-the-original-receipt)
  in the original project with the same key. In an app using the router,
  GET the original path as the same signed-in owner. Check `id`, `revision`
  and `inputSha256` against the approval. Stop after the read, even if the
  receipt is missing. Never approve again to recover a reply.
- **Lost a CSV save reply?** With the original queue, key and file, use
  [`receipt` with `--check-csv`](README.md#download-a-saved-match-as-csv).
  Only `Verified CSV` confirms a match. Never overwrite the file.
- With separate permission to finish one pending demo report and no active
  worker, use `demo.py finish march` or `demo.py finish april` for the original
  key. Read the receipt again. Keep real app approvals outside this demo.
- For a new app on separate hosts sharing a PostgreSQL primary, use the
  [separate invoice example](README.md#use-postgresql-on-separate-hosts).
  Keep existing queues and receipts in their original project.
- For a fresh queue-only trial with Python 3.11+ and SQLite, run
  `python3 -EBS test_restart.py QueueRestartTest`. It stops two synthetic
  submitters on opposite sides of the commit. Expect no receipt before
  commit and a recoverable two-invoice match after. It skips FastAPI.
- To check the routes too, with permission to download missing dependencies, run
  `uv run --locked --group demo python -B test_restart.py` from the folder
  containing `demo.py`. It uses temporary SQLite and synthetic inputs. Expect
  `pending`, `succeeded`, two invoices, then no pending work. Setup may download
  packages. No account, listener or real data is needed.
- Edit `app.py` for app wiring, `report_jobs/routes.py` for validated inputs
  and `report_jobs/calculation.py` for the pure function. Keep the function
  self-contained with the standard library. Update the synthetic batches and
  expected results with any intentional contract change.
- When the host already owns the approved batch, use `handoff.ReportHandoff`
  inside its synchronous handlers. Load the original snapshot by owner and
  key. Keep amounts and the reviewed revision on the server.
- To [watch a report](README.md#stream-a-saved-report-with-fastapi) without
  saving it again, use the original payment snapshot and close the stream on
  terminal events or errors. Read the receipt before using a result. The
  stream checks access when it opens. Use separate GETs for fresh access checks.
- Keep the demo identity inside `demo.py`. In a real app derive the owner from
  authentication. Check operator approval server-side for the exact owner,
  request ID, input and revision. Never auto-approve a new revision or replace
  the reviewed digest just to make the tests pass.
- Outside disposable tests, stay within the operator’s approval. The
  `report_jobs work` command takes the oldest matching job. For an
  [already running worker](README.md#start-the-worker-before-the-request),
  check the receipt before considering a second process. Only start
  `run_worker.py` if the operator wants pickup across all owners in this queue.
  Choose an explicit job limit or get permission to keep it running.
  Preserve the queue, journal and matching calculation release. Never
  initialize over existing state, commit private data or expose the demo
  as a public endpoint.
- For changes to the foreground worker, run `python -EBS -m unittest -v test_run_worker` with Python 3.11+.
- Before handing off, run
  `uv run --locked --group demo python -B -m unittest -v test_restart test_handoff report_jobs.test_jobs`.
  In a [standalone PyCharm project](README.md#try-a-restart), an approved
  run of `FastAPI worker recovery` covers these tests and the payment
  commit check. Wait for exit code 0 and verify the saved result.
  Report untested paths. See [the queue contract](report_jobs/README.md)
  for ownership, revision changes and recovery.
