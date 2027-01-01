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
- **Bringing your own calculation?** [Try a total without FastAPI](README.md#try-your-own-total-with-copier)
  or [test this starter’s edited worker through FastAPI](README.md#check-your-edited-worker)
  in a disposable copy. The sales test in `report_jobs.test_jobs` writes
  its own calculation. For a separate wheel, [use its check](#check-a-new-calculation).
  Keep existing queues on their original code.
- In the standalone sample, edit `app.py` for wiring, `report_jobs/routes.py`
  for validated inputs and `report_jobs/calculation.py` for the pure function.
  Keep the function self-contained with the standard library. Update synthetic
  batches and expected results with any intentional contract change.
- **Already have a slow FastAPI endpoint?** [Keep your route](#keep-an-existing-route).
  Keep the approved input and reviewed revision on the server.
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

## Keep an existing route

On one host with no queue, skip `app.py` and `demo.py`. In a fresh copy,
put your pure standard-library function in `report_jobs/calculation.py`
as `calculate(batch)`. [Test it](README.md#check-your-edited-worker) with
your Pydantic model, synthetic input and known answer in `test_calculation.py`.

Copy `report_jobs/`, `handoff.py`, `finish_report.py` and `run_worker.py`
into `app/` without overwriting files. Retain `LICENSE`. From `app/`,
[initialize once](report_jobs/README.md#connect-your-existing-app).
Share one absolute `REPORT_DB` path. Skip the sample router.

Keep your [existing synchronous handlers](README.md#already-have-the-invoices-on-your-server).
Use your server’s approval check and the same queue path.

```python
from app.handoff import ReportHandoff

reports = ReportHandoff(database, approved, batch_model=YourModel)
```

Load the committed `row` by signed-in owner and key on each request.
Return `reports.submit(owner, key, row.revision, row.batch)` from POST
and `reports.receipt(owner, key, row.revision, row.batch)` from GET.
After a lost reply, GET and stop.

With separate permission, [finish just that request](README.md#finish-one-approved-report)
from `app/` using its original approval. GET again and read `result` only
when `state` is `succeeded`.

## Check a new calculation

For a separate local SQLite trial, get permission before downloading, editing or running
code. Leave the starter and app untouched. Review the [source](https://github.com/primitivesystemsdev/examples/tree/python-worker-1d814551/python)
and save the [0.0.15 wheel](https://github.com/primitivesystemsdev/examples/releases/download/python-worker-1d814551/primitive_fastapi_forecast_demo-0.0.15-py3-none-any.whl)
in an empty private folder outside both. Run there in Bash or Zsh with
`shasum`, CPython 3.11+, SQLite, FastAPI, Pydantic 2 and HTTPX.

```sh
wheel=primitive_fastapi_forecast_demo-0.0.15-py3-none-any.whl
printf '%s  %s\n' '9814e2fb9664769cce2234b2c0383c844ff5b0301ebc3c2bc00a6d50e0f91c35' "$wheel" |
  shasum -a 256 -c - &&
  env -u PYTHONHOME PYTHONPATH="./$wheel" python3 -BPS -c 'from first_worker.scaffold import main; main()' report_jobs --app-jobs &&
  python3 -EB -m unittest -v report_jobs.test_jobs
```

Stop on error. Expect eight tests before editing. Their sales test uses
its own function. To check yours, follow **Adapt the calculation** in
the generated `report_jobs/README.md`. Give `check_calculation` your
request model, synthetic input and an independently known answer. With
the sales adapter, try `{"amounts":[17,-5,23]}` and expect `{"total":35}`
after the refund. For slow calculations, use the timeout in the generated
guide. It stops the direct worker only. Cleanup can take longer.

Check that owner 7 reads the expected result after restart and owner 8
gets 404. This uses simulated sign-in. Stop before wiring a real app.
Keep imported helpers with the reviewed release. Only `calculation.py`
is hashed for the revision.
