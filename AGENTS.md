# Working on this FastAPI app

- With permission to download any missing dependencies, run `uv run --locked --group demo python -B test_restart.py` from the repository
  root. It uses its own temporary SQLite file and synthetic inputs. Expect
  `pending`, `succeeded`, two invoices, then no pending work. Setup may download
  packages. No account, listener or real data is needed.
- Edit `app.py` for app wiring, `report_jobs/routes.py` for validated inputs
  and `report_jobs/calculation.py` for the pure function. Keep the function
  self-contained with the standard library. Update the synthetic batches and
  expected results with any intentional contract change.
- Keep the demo identity inside `demo.py`. In a real app derive the owner from
  authentication. Check operator approval server-side for the exact owner,
  request ID, input and revision. Never auto-approve a new revision or replace
  the reviewed digest just to make the tests pass.
- Outside disposable tests, stay within the operator’s approval. One worker
  invocation takes the oldest matching job. On a lost reply use
  a GET for the original key and verify both hashes. Preserve the queue,
  journal and matching calculation release. Never initialize over existing
  state, commit private data or expose the demo as a public endpoint.
- Before handing off, run
  `uv run --locked --group demo python -B -m unittest -v test_restart report_jobs.test_jobs`.
  Report untested paths. See [the queue contract](report_jobs/README.md)
  for ownership, revision changes and recovery.
