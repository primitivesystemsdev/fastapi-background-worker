# A FastAPI starter for your first background worker

How few invoices could explain a 125-cent payment? FastAPI saves an approved
batch and returns a receipt. You can stop the app, run the calculation in
another process, then read the result from a fresh app. Both processes use
one SQLite file on the same machine.

**No shared disk?** [Try a new invoice match with PostgreSQL on separate hosts](#use-postgresql-on-separate-hosts).

Keep quick calculations in the request. For a short callback that can be
lost when the app stops, try [FastAPI BackgroundTasks](https://fastapi.tiangolo.com/tutorial/background-tasks/).
Choose this worker when you need to pick up a saved job after the app exits.
[Try a restart with just Python and SQLite](#try-a-restart) or
[compare both paths in a simulated stock forecast](https://primitivesystemsdev.github.io/examples/fastapi/).

Need the job to finish while this machine is offline? [Compare the saved
March result with TypeScript](#compare-the-completed-march-match) before considering a hosted run.
The Python invoice worker stays local. The [separate Primitive stock forecast](https://github.com/primitivesystemsdev/examples/blob/main/python/README.md#connect-a-development-project)
sends a stock count, seed and trial count to a different TypeScript job.

Have a Python function? [Try a saved report without a checkout](#reopen-a-report-without-a-checkout),
[check your edited worker through FastAPI](#check-your-edited-worker)
or [try your own total with Copier](#try-your-own-total-with-copier).

Already have a FastAPI app? [Use your request model in this starter](report_jobs/README.md#adapt-the-calculation),
[generate a router without a checkout](#add-report-routes-without-a-checkout)
or keep your [sales](#keep-an-existing-sales-endpoint) or [payment handlers](#already-have-the-invoices-on-your-server).
[Check a TypeScript port against your saved totals](#compare-a-completed-report-with-a-typescript-port).

The starter includes [instructions for coding agents](AGENTS.md). The
[FastAPI guide](https://primitivesystemsdev.github.io/examples/skills/#first-fastapi-worker)
is optional. GitHub CLI 2.94.0 installs project skills at the Git root,
which may be above your app. Outside Git it uses the current directory.

Already using the [Full Stack FastAPI Template](https://github.com/primitivesystemsdev/examples/blob/main/python/first_worker/full-stack-fastapi.md)?
Keep its sign-in and add the report router to the backend. The guide
includes a restart test with two users and a temporary queue.

Using a server-rendered form? [Read an approved invoice match after closing
the tab](#did-the-match-start-before-i-closed-the-tab).

Using an AI assistant? [Queue a match and read it from a later chat](#ask-for-an-invoice-match-in-open-webui)
with Open WebUI. The app keeps the invoice amounts and approval.

Want the worker to wait for the next request? [Start it before the API submits anything](#start-the-worker-before-the-request).

For a live update, [stream the saved report’s status](#stream-a-saved-report-with-fastapi).
After the tab closes, [download the saved match as CSV](#download-a-saved-match-as-csv)
or [save a PDF on the worker](#download-an-invoice-report-as-a-pdf).

## Try a restart

Choose **Use this template** on GitHub, download the files or [start with
Copier](#start-with-copier). Open a terminal at the project root.
With Python 3.11+, run `python3 -B demo.py --help` to see which command
submits a job and which checks a receipt. Help needs no packages or queue.

**Just the queue.** With Python and SQLite, try two interruptions without
installing packages or starting FastAPI.

```sh
python3 -EBS test_restart.py QueueRestartTest
```

Each trial uses its own temporary queue and ignores `REPORT_DB`. The first
process exits just before SQLite commits. No receipt exists. The second
exits just after commit, before sending a reply. Its report is `pending`.
A separate worker finishes it. The reader gets `{"minimumInvoices": 2}`
without submitting again.

Moving from `BackgroundTasks`? [Save the request in your handler](#already-have-the-invoices-on-your-server)
before sending 202. A callback may never run.

**Include the FastAPI routes.** Run the full synthetic restart test with uv.
The first run may download dependencies. It needs no account or open port.

```sh
uv run --locked --group demo python -B test_restart.py
```

Look for `pending`, then `succeeded` and `{"minimumInvoices": 2}`. The test
discards the POST response body and exits that process. It checks the receipt
by GET, runs a separate worker, checks the result and confirms a second worker
has nothing to do. The temporary queue is removed when the test ends.

**Keep your first CSV.** In a fresh checkout or Copier project, review
[the March sample](try_march.py) and [calculation](report_jobs/calculation.py).
If you approve matching 125 cents against 50 and 75, run this once in
Bash or Zsh. Use a new folder outside the project with `REPORT_DB` unset.

```sh
uv run --locked --group demo python -B try_march.py "$HOME/march-report"
```

The submitter exits before a separate worker finishes the report.
Look for `Verified CSV`, then open `$HOME/march-report/jobs.sqlite.march.csv`.
The row `125,yes,2` means both invoices are needed. The queue stays beside it.

Already started or lost a reply? Keep the folder. For this sample, set
`export REPORT_DB="$HOME/march-report/jobs.sqlite"` and
[check the receipt](#check-the-original-receipt). Stop after the read.
For an uncertain file save, [check the original CSV](#download-a-saved-match-as-csv).
To approve each step separately on a new queue, [use the manual setup](#keep-your-own-queue).

**Using PyCharm 2026.3?** Open the starter as a new project outside other
workspaces. In its terminal run `uv sync --locked --group demo`, then select
the project's `.venv` interpreter. Choose
[FastAPI worker recovery](.run/fastapi-worker.run.xml) and click **Run**.
It checks the restart, owner isolation and payment handoff in temporary
databases. If a plain `uv sync` removes `httpx`, repeat the sync with
`--group demo`.

## Keep your own queue

**Already approved `march` or lost the reply?** [Check the original receipt](#check-the-original-receipt).
Skip setup and approval.

For a new demo, run this once at the project root in Bash or Zsh.
It creates an empty private queue without approving a request.

```sh
if [[ -n ${REPORT_DB:-} ]]; then
  echo 'REPORT_DB is already set. Check the original receipt.'
else
  state=$(mktemp -d "$HOME/invoice-demo.XXXXXX") &&
    export REPORT_DB="$state/jobs.sqlite" &&
    uv run --locked --group demo python -EBS -m report_jobs init "$REPORT_DB" &&
    printf 'export REPORT_DB=%q\n' "$REPORT_DB"
fi
```

Continue only after `Created the queue.` Save the printed `export` line.
Run it first in each new shell, including separate coding agent commands.

Review [the calculation](report_jobs/calculation.py) and [the synthetic batches](demo.py).
Only if you approve matching a 125-cent payment against 50 and 75 cents,
run this once.

```sh
uv run --locked --group demo python -B demo.py approve march
```

If the demo prints `No POST sent`, this attempt stopped before approval.
Check the original queue path and file permissions. A restored file can
be readable by other users even if SQLite can open it. The demo leaves
the file unchanged. If an earlier reply went missing, check the receipt
below before doing anything else.

### Check the original receipt

From the same project root, restore the original `REPORT_DB` with your
saved `export` line. This GET checks the ID, calculation revision and
input digest without another POST.

```sh
uv run --locked --group demo python -B demo.py receipt march
```

If you lost a reply, stop after this check. Keep a completed result.
For a missing or mismatched receipt, check the original project and queue.

For `pending`, only with permission to finish this report and no worker
active, run the matching calculation in a separate process. `finish` checks
the demo owner, key, revision and input. It leaves older jobs alone.

```sh
uv run --locked --group demo python -EBS demo.py finish march &&
  uv run --locked --group demo python -B demo.py receipt march
```

Expect `GET /reports/march succeeded` and `{"minimumInvoices": 2}`.
You can now [download the saved match](#download-a-saved-match-as-csv).
On any error, stop. Don't switch to `report_jobs work`. It can take an
earlier job for another owner. If the calculation changed, even just the
line endings, [restore the reviewed worker](report_jobs/README.md#recover-work-left-by-an-upgrade)
and use the same `REPORT_DB`. Check the receipt there before and after
pickup. Keep the queue intact and leave the original approval in place.

Review the new calculation before changing `REVIEWED` in `demo.py` for
new requests. Once you change that pin, check old receipts from the
original release too.

Try `april` with the same queue and a new approval. Start at `approve april`,
then use `receipt april` before and after `finish april`. The extra 125-cent invoice
brings the answer down to one. Use a new key for each new batch.
If a lookup fails, check the path and restore the original queue. Never
initialize a replacement just to check an earlier request.

### Compare the completed March match

This two-invoice match can stay local. Before moving a larger calculation,
check that a TypeScript version gives the same answer.

After `march` succeeds, confirm the original private `REPORT_DB` path. Save
the full GET response alongside the queue. It includes the request ID,
calculation revision and input digest that the terminal summary leaves out.

```sh
uv run --locked --group demo python -B demo.py receipt march --save-receipt "$REPORT_DB.march.json"
```

This GET never starts work. It refuses a pending receipt or an existing
file. For a local comparison, use the printed path with
[the comparison ZIP](https://github.com/primitivesystemsdev/examples/blob/f8c49df029cd3edd535abbae40024cd32e7842aa/examples/fastapi-match/README.md#download-the-march-example)
under **Check a saved receipt**. The starter’s `GET /reports/march` returns
the same JSON as the template for this synthetic batch. The file identifies
neither the owner nor the database.
Expect `"matchesSavedResult":true`. Skip the new demo.

For a [local bundle and credit preview](https://github.com/primitivesystemsdev/examples/blob/f8c49df029cd3edd535abbae40024cd32e7842aa/examples/fastapi-match/README.md#already-have-the-125-cent-march-receipt),
use the examples checkout with the same file instead of the ZIP. Review the
TypeScript job and estimate before separately approving any upload or spend.

## Start the worker before the request

If you want FastAPI to return immediately and a separate process to pick up
approved work as it arrives, start [the foreground worker](run_worker.py).
It checks the existing SQLite file about once a second while idle. It uses
only Python and the standard library.

**Choose who can use this queue first.** This process can take current and
future approved requests from **every owner** in that file. It does not grant
approval. Run one worker per queue on the same machine as the app. Keep the
file in a private directory on persistent disk. On Unix, use owner-only
permissions. Keep the path and release stable while the worker is running.

If permission covers one specific request,
[select that report](#finish-one-approved-report) instead.

### Try a single pickup

For a new demo, follow [queue setup](#keep-your-own-queue) through
`Created the queue.` Stop before `approve`. Use an empty demo queue.
For a previous request, [check its receipt](#check-the-original-receipt)
instead of repeating these steps.

In terminal A, from this project's root with the original `REPORT_DB` set,
run

```sh
uv run --locked --group demo python -EBS run_worker.py "$REPORT_DB" --max-jobs 1
```

Wait for `Ready for approved jobs.` The worker waits for one job, even if
none has arrived yet. There's no time limit on that wait.

In terminal B, open the same project and paste the saved `export REPORT_DB=…`
line. Review [the synthetic payment](demo.py) and [the calculation](report_jobs/calculation.py).
If you approve this batch, send it once.

```sh
uv run --locked --group demo python -B demo.py approve march
```

The request process can exit right away. After terminal A exits successfully,
check the saved result from terminal B.

```sh
uv run --locked --group demo python -B demo.py receipt march
```

Expect `GET /reports/march succeeded` and `{"minimumInvoices": 2}`.
You can now [download the saved match](#download-a-saved-match-as-csv).
A lost POST reply is fine. The GET uses the same owner, key, revision and
input digest. If the answer is still pending, check the worker terminal
before doing anything else.

### Keep taking approved jobs

If the operator wants to process all approved work in this queue, use this
command in place of the bounded one.

```sh
uv run --locked --group demo python -EBS run_worker.py "$REPORT_DB" --until-stopped
```

Press Ctrl+C or send SIGTERM to the Python process to stop after the current
calculation. Wait for it to exit before starting another. There's no lock to
prevent a second worker from doing the same calculation. Keep it pure and
safe to repeat after a crash.

The worker stops on an error. If only jobs from another calculation revision
remain, it exits with a warning and a nonzero status. Keep the original
database and journal, [check the receipt](#check-the-original-receipt)
and [restore the matching code](report_jobs/README.md#recover-work-left-by-an-upgrade).
Never initialize a fresh queue to recover work. The file check detects common
path mistakes. It assumes the directory is trusted and cannot protect against
a concurrent file swap.

## Bring your own app

- [app.py](app.py) builds the FastAPI app with `POST /reports/{key}` and
  `GET /reports/{key}`. Supply an authenticated owner dependency and a
  server-side approval check for the exact owner, key, revision and payload.
  The [router guide](report_jobs/README.md#connect-your-existing-app) shows
  how to mount it in an existing app with an optional `/api` prefix.
- [demo.py](demo.py) uses HTTPX in process. It assumes one fictional owner
  and grants approval only during the explicit local POST. Keep that policy
  out of a real server. HTTPX belongs to the `demo` dependency group.
- Pair [your request model](report_jobs/README.md#adapt-the-calculation)
  with its pure calculation. By default the worker picks the oldest pending
  job for its revision.
  Keep one worker, one private persistent disk and the original code for
  outstanding work. A crash can repeat work. Use this for bounded JSON
  calculations, never for charging a card or sending an email.

### Reopen a report without a checkout

**Lost a reply?** Keep or restore the original `fastapi-hours/` folder,
including `approved.json`, the reviewed code and hidden `.hours/` queue.
From that folder, run only `python3 -EB hours.py read`. Stop even if
it says `pending`. A fresh ZIP has no saved requests.

For a new trial with Python 3.11+, SQLite, FastAPI and Pydantic 2, save
[fastapi-hours.zip](https://github.com/primitivesystemsdev/fastapi-background-worker/releases/download/fastapi-hours-v1/fastapi-hours.zip)
in a new private folder. From there in Bash or Zsh, verify and extract it.

```sh
printf '%s  %s\n' 'e038efec3f71f4de2b5c1f006f25bc194fc406a20296bbb7fc00b42adcbe1271' fastapi-hours.zip |
  shasum -a 256 -c - &&
  mkdir -m 700 trial &&
  python3 -ISB -m zipfile -e fastapi-hours.zip trial
```

On success, follow the three commands in `trial/fastapi-hours/README.md`.
The simulated page closes at 202. A separate worker rounds three time
entries. GET `/hours/week-1` returns `{"units": 7}`. The trial runs offline
with synthetic sign-in.

### Check your edited worker

The sales test in `report_jobs.test_jobs` writes its own calculation.
[test_calculation.py](test_calculation.py) runs your copy of
[calculation.py](report_jobs/calculation.py). In a fresh starter with
Python 3.11+ and uv, try the invoice sample first. Run from the project
root. Setup may download packages.

```sh
uv run --locked --group demo python -EB -m unittest -v test_calculation
```

Expect two passing tests. A fresh FastAPI app recovers the pending request
without the POST response body. After a separate worker finishes, owner 7
gets the answer and owner 8 gets 404. Owner 9’s earlier request with the
same ID and input stays pending. The test uses simulated sign-in and a
temporary SQLite file. The other test cancels a worker during startup
and checks that it exits.

To try the [sales example](report_jobs/README.md#adapt-the-calculation),
copy the `Sales` class and Pydantic imports into `test_calculation.py`
above `MODEL`. Skip the router mount. In this copy only, replace
`report_jobs/calculation.py` with the sales `calculate` function.
Set these three values in the test.

```python
MODEL = Sales
REQUEST = {"amounts": [17, -5, 23]}
EXPECTED = {"total": 35}
```

Run the same command again. Use small synthetic inputs and an answer
you worked out independently. Use only the standard library in the worker.
After two minutes or on cancellation, the trial stops its direct worker
and waits for it to exit. Cleanup can take longer. This cannot stop
descendant processes or undo side effects. Keep existing queues with
their original code.

### Try your own total with Copier

From a reviewed starter checkout or Copier project, run this in Bash or
Zsh with Python 3.11+ and SQLite. Replace `total` below with your own
self-contained, repeatable function using only the standard library.
Use synthetic inputs. This tries the queue directly, without FastAPI or
another download.

```sh
(
  set -eu
  trial=$(mktemp -d "$HOME/sales-worker.XXXXXX")
  printf 'Private trial: %s\n' "$trial"
  mkdir "$trial/report_jobs"
  cp LICENSE "$trial/"
  cp report_jobs/{__init__.py,__main__.py,jobs.py} "$trial/report_jobs/"
  cd "$trial"
  cat > report_jobs/calculation.py <<'PY'
def total(amounts):
    return sum(amounts)

def calculate(batch):
    return {"total": total(batch["amounts"])}
PY
  python3 -EBS - <<'PY'
from pathlib import Path
from report_jobs.jobs import Jobs

jobs = Jobs(Path.cwd() / "sales.sqlite")
jobs.init()
print(jobs.submit(7, "may", {"amounts": [17, 23]})["state"])
PY
  python3 -EBS -m report_jobs work "$PWD/sales.sqlite"
  python3 -EBS - <<'PY'
from pathlib import Path
from report_jobs.jobs import Jobs

jobs = Jobs(Path.cwd() / "sales.sqlite")
assert jobs.read(8, "may") is None
receipt = jobs.read(7, "may")
assert receipt["revision"] == jobs.revision
print(receipt["state"], receipt["result"])
PY
)
```

With the sample, expect `pending`, `Saved a result.` and
`succeeded {'total': 40}`. Each step uses a fresh process. To check again,
run only the last Python command from the printed directory. The files
stay there. The original invoice package and `REPORT_DB` are untouched.

`Jobs.submit` assumes the app already validated and approved the batch.
To try the [sales router](report_jobs/README.md#adapt-the-calculation)
from the original starter root, run
`uv run --locked --group demo python -B -m unittest report_jobs.test_jobs.ReportsTest.test_custom_report`.
This may download dependencies. It checks a lost 202 and a separate
worker in a temporary copy. Keep the queue-only trial above separate.

### Add report routes without a checkout

For a **new** queue on one machine, try a sales total before editing your
app. The generator copies just `report_jobs/`.

This starter's router supports `batch_model` but its queue lacks
`Jobs.work_approved`. Wheels through 0.0.7 lack both.
[Wheel 0.0.8](https://github.com/primitivesystemsdev/fastapi-background-worker/blob/92a86a35bb904be774c8a0673e15d91d4fb309ba/README.md#add-report-routes-without-a-checkout)
supports `batch_model` only. Keep existing projects and queues with their
original code. Generate a separate copy for this exercise.

Review the [generator](https://github.com/primitivesystemsdev/examples/blob/dda84d396db470d98535420c7660cadd59888095/python/first_worker/scaffold.py)
and save the [0.0.9 wheel](https://github.com/primitivesystemsdev/examples/releases/download/python-worker-dda84d39/primitive_fastapi_forecast_demo-0.0.9-py3-none-any.whl)
in a new private folder outside your app. Use Bash or Zsh, `shasum` and
Python 3.11+ with SQLite, FastAPI, Pydantic 2 and HTTPX for the test.
Run this in that folder. It leaves your app and its dependencies alone.

```sh
wheel=primitive_fastapi_forecast_demo-0.0.9-py3-none-any.whl
printf '%s  %s\n' 'ef20c40d1915a79ab63ad71df936b08eede47fc42442bbebcb63c66ddafc4e33' "$wheel" |
  shasum -a 256 -c - &&
  env -u PYTHONHOME PYTHONPATH="./$wheel" python3 -BPS -c 'from first_worker.scaffold import main; main()' report_jobs --app-jobs &&
  python3 -EB -m unittest -v \
    report_jobs.test_jobs.ReportsTest.test_custom_report \
    report_jobs.test_jobs.ReportsTest.test_pickup_by_owner_and_request_preserves_fifo
```

Expect two passing tests. The first ignores the POST reply and checks
`{"total":40}` for owner 7 from a fresh app. Owner 8’s earlier `may` report
stays pending until ordinary pickup. The second checks queue order.
Both use temporary SQLite files. If a dependency is missing after
generation, activate your test environment and rerun just the
`python3 -EB -m unittest` command with both test names.

Check that `report_jobs` is unused in your app and environment. Copy just
that folder, including its license, into your app's import root. Open
**Connect your existing app** in the generated `report_jobs/README.md` to
wire authentication, server-side approval and a private queue. To
[try the sales example](https://github.com/primitivesystemsdev/examples/blob/dda84d396db470d98535420c7660cadd59888095/python/first_worker/app_jobs/README.md#adapt-the-calculation),
pass `batch_model=Sales` to `reports` and wrap your function in
`calculation.py`. Approve the validated `model_dump()` including defaults.

**Lost a reply?** GET the original URL as the same owner and stop. Match
the ID, revision and input digest to the original server-side approval.

**Separate permission to finish just that pending report?** Stop other
workers. The ordinary `work` command can take another owner’s job.
In a separate process with the same private absolute database path,
[pass the original approval](https://github.com/primitivesystemsdev/examples/blob/dda84d396db470d98535420c7660cadd59888095/python/first_worker/app_jobs/README.md#finish-just-this-owners-report)
to the 0.0.9 worker. Use the typed owner, key, revision and ordered,
validated batch from the server. Never rebuild them from the queue or browser.

```python
from report_jobs.jobs import Jobs

def finish_one(database, owner, key, revision, batch):
    return Jobs(database).work_approved(owner, key, revision, batch)
```

`True` means saved. `False` means already saved. On conflict or error,
stop and check the original approval, queue and code. Read the receipt
again as the same owner. Never submit again to recover the result.

### Keep an existing sales endpoint

Using FastCRUD? [Read one shop’s paid orders across two pages](https://github.com/primitivesystemsdev/examples/tree/b7f6a1e494c5a3fa4663392fbcc7060cc2015c46/python/fastcrud_sales)
and check that a later edit leaves the saved total unchanged.

Already store the approved amounts? Keep the handler and its sign-in checks.
In a fresh starter or Copier project, [check the sales calculation](#check-your-edited-worker).
Put the same `Sales` class and Pydantic imports in `sales_request.py`. Copy it
into your app alongside [handoff.py](handoff.py), the edited `report_jobs/`,
`finish_report.py`, `run_worker.py` and the license. [Set up a new queue](report_jobs/README.md#connect-your-existing-app)
and stop before mounting the router. Use this handoff in your existing app.

```python
from handoff import ReportHandoff
from sales_request import Sales

reports = ReportHandoff(database, approved, batch_model=Sales)
```

Use the [existing POST and GET handlers](#already-have-the-invoices-on-your-server)
with this `reports` instance and your committed sales record. Replace the
slow `BackgroundTasks` callback with `reports.submit` before returning 202.
Store and approve the validated `model_dump()` with field names and defaults.
The model must read those keys back unchanged. If the reply is lost, GET
as the original owner and stop. Investigate a missing or mismatched receipt.

For example, a request for `{"amounts":[17,-5,23]}` saves
`{"amounts":[17,-5,23],"fee":0}`. With permission to [finish just that report](#finish-one-approved-report),
include the saved `fee` in the snapshot. Expect `{"total":35}`
in the next GET. You can also [download the saved total](#download-the-saved-sales-total).

Starting without a checkout? [Check your own calculation with wheel 0.0.15](https://github.com/primitivesystemsdev/examples/blob/2b45eeea6f2f2b1d3fb5215d68dfe7caf66eb110/python/first_worker/README.md#check-your-own-calculation-from-a-wheel)
in a separate directory. Copy `handoff.py` and the license beside the sales
model and generated package. Use the [wheel’s targeted pickup](#add-report-routes-without-a-checkout).

### Download the saved sales total

If the download stops, keep the original key. Sign in as the same owner
and repeat only the GET. Do not submit the report again.

In the [sales app](#keep-an-existing-sales-endpoint), copy
[report_csv.py](report_csv.py) beside `handoff.py`. Use your existing
`reports`, `current_owner`, `Key` and server-side sales lookup.

```python
from fastapi import Depends, HTTPException, Response
from report_csv import SALES_CSV_RESPONSES, sales_csv


@app.get("/sales/{key}/total.csv", response_class=Response, responses=SALES_CSV_RESPONSES)
def download_total(key: Key, owner=Depends(current_owner)):
    row = sales.for_owner(owner, key)  # Check access on every GET.
    if row is None:
        raise HTTPException(404, headers={"Cache-Control": "no-store"})
    return sales_csv(reports, owner, key, row.revision, row.batch)
```

A 202 is pending JSON. Save only a 200 `text/csv` response to a new
private file. For the May example, expect `total` and `35` on separate
lines. The GET reads the saved answer without running your calculation.
Stop on a 404 or 409 and check the original account and approval.

For a client that saves files, send `Accept-Encoding: identity`. Base64-encode
the SHA-256 digest of the exact response bytes. Keep the file only if
`Content-Digest` matches `sha-256=:<encoded digest>:`. Discard partial bytes.
The digest checks the transfer. The app checks access on each GET.

Try a fresh app and a separate worker with synthetic sales in a temporary
directory. Setup can download dependencies.

```sh
uv run --locked --group demo python -B -m unittest test_handoff.HandoffTest.test_reopen_sales_csv
```

### Compare a completed report with a TypeScript port

**Lost a reply?** GET the original receipt as the same owner and stop.

**No receipt yet?** At the root of the [examples checkout](https://github.com/primitivesystemsdev/examples/tree/abbb21437d34c3818038036086f1f45433e652b3),
run `python3 -ISB examples/fastapi-match/test_sales_pair.py` and stop.
It checks 17 + 23 and rejects a changed input or answer. The TypeScript
steps need macOS or Linux, Python 3.11+ and Node 24.24+ on 24.x or 26.15.1+
on 26.x. The March ZIP only handles the invoice example.

**Have a completed report?** Use only an approved synthetic example with
integer amounts. A POST body can omit a default fee or use an alias like
`amountCents`. The worker saved the validated field names and defaults.

In the starter checkout or a Copier project, test the export with
`uv run --locked --group demo python -B test_save_comparison.py`.
The test removes its temporary queue and files. It may download dependencies.

The `--app-jobs` command above creates only `report_jobs/`. Copy
[save_comparison.py](save_comparison.py) from the starter into your app
beside `report_jobs/`.
In a trusted local script, check the session's access and load the approval
by owner and key. Use the original absolute database path, saved
`model_dump()` dictionary and reviewed revision. Set `private_folder` to
a new absolute path outside the app.

```python
from save_comparison import save_comparison

save_comparison(
    private_folder, database=database, owner=session.user_id, key=approval.key,
    revision=approval.revision, batch=approval.batch,
)
```

This reads the same receipt as GET. It checks the input and calculation
revision, then writes `sample.json` and `receipt.json` without rerunning the
job. Existing folders are refused. Stop on any error. Keep the files private.
The receipt doesn't identify the owner or database.

Switch to the root of the examples checkout linked above. Set `app` to the
export folder and `calc` to the approved Python source. Replace the first
shell block in
[Check your own totals](https://github.com/primitivesystemsdev/examples/blob/abbb21437d34c3818038036086f1f45433e652b3/examples/fastapi-match/README.md#check-your-own-totals)
with this one so you keep the exported sample. Stop if a check fails.

```sh
umask 077
ex="$PWD/examples"
bring="$ex/bring-a-job"
app='/absolute/path/to/the/new/folder'
receipt="$app/receipt.json"
calc='/absolute/path/to/report_jobs/calculation.py'
test -f "$ex/fastapi-match/check_port.py" &&
  cd "$app" && test -f sample.json && test -f "$receipt" && test -f "$calc"
```

Stay in that shell and continue where the guide saves `total.mts`.
Keep `sample.json` unchanged. Adapt `total.mts` and replace `may` with the
original request key in the final check. A match covers one input.

### Already have the invoices on your server?

Keep your existing handlers. [ReportHandoff](handoff.py) registers no routes.
It applies the starter's strict batch validation and approval check before
saving. The lower-level `Jobs.submit` expects those checks to be done already.

Use synchronous handlers with your existing authentication, access checks
and CSRF protection. In this example `payments.for_owner` loads a committed,
immutable snapshot by authenticated owner and key, or raises 404. Keep the
original approved revision and ordered batch with that snapshot. Keep
`approved` as the [server-side policy](report_jobs/README.md#connect-your-existing-app).

```python
from fastapi import Depends
from handoff import RECEIPT_RESPONSES, SUBMIT_RESPONSES, ReportHandoff
from report_jobs.routes import Key

reports = ReportHandoff(database, approved)


# Your existing POST handler
@app.post("/payments/{key}/match", responses=SUBMIT_RESPONSES)
def request_match(key: Key, owner=Depends(current_owner)):
    row = payments.for_owner(owner, key)
    return reports.submit(owner, key, row.revision, row.batch)


# Your existing GET handler
@app.get("/payments/{key}/match", responses=RECEIPT_RESPONSES)
def read_match(key: Key, owner=Depends(current_owner)):
    row = payments.for_owner(owner, key)
    return reports.receipt(owner, key, row.revision, row.batch)
```

Keep your existing URLs and add `responses` to their decorators. Clients
using `openapi.json` can now distinguish a 202 pending POST from a 200
completed replay. GET returns 200 for both states. Read `state` before
using `result`. [Recover a lost 202 from TypeScript](https://github.com/primitivesystemsdev/fastapi-background-worker/tree/main/receipt_client)
with the original approval and one GET.

**Already using `BackgroundTasks`?** Remove the slow calculation from the
callback list, but keep short work like refreshing your app's cache. Replace
the POST handler above with this version only if `refresh_cache` is safe
to lose or repeat. A successful POST replay runs it again.

```python
from fastapi import BackgroundTasks


@app.post("/payments/{key}/match", responses=SUBMIT_RESPONSES)
def request_match(key: Key, tasks: BackgroundTasks, owner=Depends(current_owner)):
    row = payments.for_owner(owner, key)
    response = reports.submit(owner, key, row.revision, row.batch)
    tasks.add_task(refresh_cache, owner, key)
    return response
```

Call `reports.submit` in the handler so the receipt exists before FastAPI
sends 202. If you schedule the save with `add_task`, an earlier callback
[can fail and skip the save](https://www.starlette.dev/background/#backgroundtasks).

If you use [FastAPI’s multi-file layout](https://fastapi.tiangolo.com/tutorial/bigger-applications/),
copy `handoff.py` and `report_jobs/` together into `app/` and retain the license.
Import the two response maps and `ReportHandoff` from `app.handoff` and
`from app.report_jobs.routes import Key` above. Run the
[queue commands](report_jobs/README.md#connect-your-existing-app) from
inside `app/` so the worker can start without importing your web app.
Give both processes the same absolute path to the private queue. A relative
path can point at a different file when you change directories.

Pass the batch as a dictionary. Keep the same private queue path as the
worker. A pending submission returns 202. A completed replay or a matching
read returns 200. Both handlers return JSON with no-store caching.

The two databases commit separately. If the POST reply goes missing,
call the read handler with the original key. It verifies the revision and
input digest without requiring another grant. Stop on a missing receipt,
mismatch or unavailable queue. Never grant approval to recover an answer.

[Run the existing-handler test](test_handoff.py) with synthetic records,
two owners and a separate worker. It fails the cache refresh after 202,
then recovers the match by GET. It needs no listening port.

```sh
uv run --locked --group demo python -B test_handoff.py
```

If your handler records a request in your own database, **finish that
transaction before calling `reports.submit`**. Even a `return` expression
inside `with db:` runs before SQLite commits. A failed commit could leave
a job in the queue for a request your app rolled back.

[Try the payment transaction test](test_payment_commit.py). It uses a
saved snapshot, integer owners and two disposable SQLite files. It forces
a failed commit, then interrupts access to the queue after a successful
commit. The test checks the original queue before retrying under the same
grant. Your app's request flag alone cannot confirm acceptance.

```sh
uv run --locked --group demo python -B test_payment_commit.py
```

### Finish one approved report

A limit of one job still lets the worker take another owner's request.
To try [one exact pickup](finish_report.py), run this test in the starter.
Two owners have the same ID and batch. The API exits without keeping the
202 body. Only the selected report finishes.

```sh
uv run --locked --group demo python -B test_finish_report.py
```

For a real request, have your app supply the **original approved snapshot**
from its private store. Use these four JSON fields from the handler above.

```python
snapshot = {
    "owner": owner if type(owner) is int else str(owner),
    "id": key,
    "revision": row.revision,
    "batch": row.batch,
}
```

Keep the authenticated owner's ID as an integer or a lowercase dashed UUID
string. Preserve the validated field names, defaults and list order. Use a trusted source.
The command compares the record with the saved request. Your app remains
responsible for authentication and approval.
Never fill in missing fields from a caller, a queue search or today's code.

From the starter root, set `APPROVAL` to the path of that private JSON
record outside the project, or pipe the JSON on stdin. With the original
absolute `REPORT_DB`, check the receipt without picking up work.

```sh
python3 -EBS finish_report.py "$REPORT_DB" < "$APPROVAL"
```

If you're recovering a lost reply, stop after the check. For `pending`,
only if the operator authorizes this exact calculation and no other worker
is running, use the matching release and the same snapshot.

```sh
python3 -EBS finish_report.py "$REPORT_DB" --work < "$APPROVAL"
```

A completed report prints `succeeded` without running again. Read the
result through the original authenticated GET. On any error, stop and
check the original receipt. Never switch to a queue-wide worker to retry
one specific ID.

### Ask for an invoice match in Open WebUI

Give the agent a payment ID like `march`. Your app looks up the approved
amounts. The queue tool saves the request and returns a receipt. A later
chat can read the result without starting the job again.

Try the [two tools](invoice_tools.py) from the starter root with Python 3.11+
and uv. The first run may download dependencies. The [test](test_invoice_tools.py)
uses a temporary queue, synthetic records and an in-process OpenAPI client.
It needs no account, model, listener or Open WebUI installation.

```sh
uv run --locked --group demo python -B test_invoice_tools.py
```

Expect `march: pending after a lost reply, then succeeded with 2 invoices`.
The test discovers the tools by name, discards the first response body,
checks the receipt from a fresh app and runs a separate worker.

If the next chat should see only one saved payment, use the
[read-only match example](https://github.com/primitivesystemsdev/fastapi-background-worker/tree/37b550b61fda02fc78ec4908b1321593be4b66f4/open_webui_match)
in the full starter checkout. Copier leaves out that optional directory.

**Connect your own app.** Start with the [server-side payment snapshot](#already-have-the-invoices-on-your-server).
Mount a separate FastAPI app with its own schema and authentication.
Use your existing private queue and two synchronous functions.

- `owner_for_token(token)` verifies a bearer token for this service and
  returns the authorized owner's positive integer ID or UUID, or `None`.
- `payments.for_owner(owner, key)` checks access on every call and loads
  the immutable row with `revision` and `batch`. Return `None` or raise
  404 when access is unavailable.

```python
from invoice_tools import invoice_tools

app.mount(
    "/invoice-tools",
    invoice_tools(database, owner_for_token, payments.for_owner),
)
```

This publishes only `read_invoice_match`. To also offer `queue_invoice_match`,
pass `approved=approved` to `invoice_tools`. Keep approval outside the chat.
Your policy must check the exact owner, payment ID, revision and ordered
batch. Neither tool can approve a payment or run the worker.

**Connect one operator.** Start with the reader and an existing synthetic
payment. Use a dedicated app key for that owner. An Open WebUI login or
a browser session in your app doesn't supply this key. Keep credentials
out of chat and leave cookie forwarding off.

- **From the Open WebUI backend**, open the admin **Settings → Integrations**
  and [add an OpenAPI connection](https://docs.openwebui.com/features/tools/openapi-servers/)
  under Tools. Use the mounted URL, such as `https://app.example/invoice-tools`,
  with the default `openapi.json` path. Select Bearer and restrict Access
  before saving. Everyone allowed to use that connection acts as the same
  app owner. Check which administrators can use it too.
- **From your own computer**, if you already use [Open WebUI Tether](https://docs.openwebui.com/ecosystem/tether/),
  check its license and the WebUIs signed in on that device. Enabled tools
  are shared with all those connections. In Tether **Settings → Integrations**,
  add an OpenAPI tool server with the mounted URL reachable from that computer
  and the app key. Enable it only if you trust every connected instance with
  that access. Find it under **+ → Tools → Your devices** in chat.

Choose one path. Leave the server read-only until you've checked the result
against the original receipt. For multiple owners, each caller needs an
identity your app can verify. A shared key can't distinguish them. Only
share payment IDs, receipt metadata and results the model may see.

Enable the connection under **+ → Tools** in chat. For a saved payment
with key `march`, ask “Read the invoice match for march.”
For a new approved report, call `queue_invoice_match` once. A pending
receipt still needs an [authorized worker](#finish-one-approved-report).
Once the worker finishes, use `read_invoice_match` to get the result.
Check the original receipt before acting on a chat summary.
After a lost reply, read the same key as the same owner. If the receipt is
missing or different, stop and check the original approval and queue.

### Did the match start before I closed the tab?

Check the original request without another POST.
Use [report_status](report_status.py) to add a read-only HTML page beside the
handlers above, with the same `reports`, `payments` and `current_owner`.

```python
from fastapi import Depends, Request
from fastapi.responses import HTMLResponse
from report_jobs.routes import Key
from report_status import report_status


@app.get("/payments/{key}/report", response_class=HTMLResponse)
def match_status(key: Key, request: Request, owner=Depends(current_owner)):
    row = payments.for_owner(owner, key)
    return report_status(
        reports, owner, key, row.revision, row.batch, request.url.query,
        prefix=request.scope.get("root_path", ""),
    )
```

Every check repeats your access and snapshot lookups. Take no amounts from
the browser. Pass the original query string. The handler accepts an empty
query or `check=1` through `check=5`. In the `app/` layout, copy `report_status.py` too and
import from `app.report_status`.

Open `/payments/march/report` to check a pending request without JavaScript.
If you mount this app at `/saas/ledger`, open `/saas/ledger/payments/march/report`.
The example keeps refresh links inside that mount. For an `APIRouter` prefix,
include the router path too, for example `prefix="/saas/ledger/api"`.
Use the app’s configured path with letters, digits, underscores or hyphens in
each segment and no trailing slash. The default empty prefix works at `/`.

If you also mount the [authenticated CSV route](#download-a-saved-match-as-csv)
beside the status handler, pass `download_csv=True` to `report_status`. A
completed report then shows **Download CSV**. The download checks access again.

If your existing page already loads a trusted copy of htmx, you can load the
status into a panel. Render the original key and mount path on the server.
This example uses the site root.

```html
<div id="match-status">
  <a href="/payments/march/report" hx-get="/payments/march/report"
     hx-target="#match-status">Check saved match</a>
</div>
```

A pending reply schedules the [next GET after five seconds](https://htmx.org/attributes/hx-trigger/),
up to five times. If checks stop or the panel stalls, open the manual link. A
404 means there is no visible receipt. On 409 check the original input and
revision. On 503 check the queue mount. Keep the original ID in all three
cases. The fragment [disables htmx history caching](https://htmx.org/attributes/hx-history/).

[Try the handler offline](test_report_status.py) with synthetic payments and
a temporary queue. The test exercises the HTTP responses directly. Setup
can download dependencies.

```sh
uv run --locked --group demo python -B test_report_status.py
```

### Stream a saved report with FastAPI

If you just want to know whether a job finished, [check the receipt](#did-the-match-start-before-i-closed-the-tab).
For a page that’s already open, use [server-sent events](report_events.py)
to tell the page when to read the result. The worker can finish even if
the tab or the stream closes.

Here’s the GET route for the app above. Use your existing sign-in and
payment lookup. Load the original immutable snapshot, including the
reviewed revision, and release any database session before returning it.
Only return a payment that belongs to this user.

```python
from fastapi import Depends
from fastapi.responses import StreamingResponse
from report_jobs.routes import Key
from report_events import report_events


def payment(key: Key, owner=Depends(current_owner)):
    row = payments.for_owner(owner, key)
    return owner, key, row.revision, row.batch


@app.get("/payments/{key}/events", response_class=StreamingResponse)
async def events(record=Depends(payment)):
    return await report_events(reports, *record)
```

The first read happens before the HTTP response starts. A missing receipt,
changed snapshot or unavailable queue returns 404, 409 or 503. During a
stream, a failed read sends `unavailable` and ends the connection.
The stream sends only a state. It never submits or runs a job.

On a same-origin page with cookie authentication, run this once when the
user chooses to watch. Replace `march` with the original payment key and
keep a link to its receipt on the page. The demo CLI has no listening
server. This snippet is for the route in your own app.

```js
const stream = new EventSource("/payments/march/events");
stream.addEventListener("report", ({ data }) => {
  if (data === "pending") return;
  stream.close();
  if (data === "succeeded") {
    console.log("Read the original receipt to check the result.");
  } else {
    console.log("Watch ended. Check the original receipt.");
  }
});
stream.onerror = () => {
  stream.close();
  console.log("Connection lost. Check the original receipt.");
};
window.addEventListener("pagehide", () => stream.close(), { once: true });
```

Close the stream on errors and terminal events to stop the browser from
reconnecting. `expired` means the page stopped waiting. The job can still
finish. After a restart, open the same GET again. A completed job sends
`succeeded` immediately. Verify the receipt before displaying the result.

The asyncio handler checks access at connection time. It makes at most six
receipt reads, waiting two seconds between them for about ten seconds in
total. Slow reads can extend that time. If access must be checked again
for every update, use the individual GETs above. Check that your reverse
proxy passes each event through as it arrives.

[Try the stream](test_report_events.py) in a temporary queue with a simulated
clock. This exercises the ASGI app without a browser or a listening server.

```sh
uv run --locked --group demo python -B test_report_events.py
```

### Download a saved match as CSV

After a lost 202 reply, [read the original receipt](#check-the-original-receipt)
and stop. After success you can ask a coding agent for the file.

> Download my completed March match to a new private CSV beside the queue.
> Use the original project and REPORT_DB. Only read the saved result.
> Stop if anything is missing or the file already exists.

In the [local demo](#keep-your-own-queue), restore the original `REPORT_DB`
in this shell. With permission to save the file, run this at the project root.

```sh
uv run --locked --group demo python -B demo.py receipt march \
  --save-csv "${REPORT_DB:?Restore the original REPORT_DB}.march.csv"
```

**Lost the file save reply?** Keep the original folder, queue and filename.
Check the existing file instead of repeating the save.

```sh
uv run --locked --group demo python -B demo.py receipt march \
  --check-csv "${REPORT_DB:?Restore the original REPORT_DB}.march.csv"
```

Only `Verified CSV` confirms that every byte matches the completed report.
A missing or different file stays unconfirmed. Stop and keep the originals.

After a confirmed save or check, expect
`payment_cents,matched,minimum_invoices` and `125,yes,2`. A payment with
no exact match has `no` and an empty count. A pending report writes no file.
This GET runs in process. It never approves a request or starts a worker.

For your app, reuse [the authenticated payment lookup](#stream-a-saved-report-with-fastapi)
and the original [report handoff](#already-have-the-invoices-on-your-server).
Add a GET for the signed-in owner. Keep the invoice list on the server.

```python
from fastapi import Depends, Response
from report_csv import CSV_RESPONSES, report_csv


@app.get("/payments/{key}/report.csv", response_class=Response, responses=CSV_RESPONSES)
def download_report(record=Depends(payment)):
    return report_csv(reports, *record)
```

[The route](report_csv.py) checks the original owner, key, revision and
batch on every GET. Offer a download only on 200 with `text/csv`. A 202
returns pending JSON. On 404 or 409 check the original account and
payment instead of posting again. The app formats the saved answer on
each read. Keep the downloaded copy if you need those exact bytes later.

### Download an invoice report as a PDF

The app can stop as soon as the payment is saved. Run the calculation,
then render one PDF on the worker. On the next visit the signed-in user
can download the same file. [Keep the sample PDF](https://github.com/primitivesystemsdev/fastapi-background-worker/tree/main/pdf_export#keep-the-pdf-you-downloaded)
or add the download route to your app. This optional example lives in the
full checkout. The worker needs ReportLab for the render step.

### Reopen the match in NiceGUI

For a NiceGUI app, [reopen an approved invoice match](https://github.com/primitivesystemsdev/fastapi-background-worker/tree/main/nicegui_match)
after the UI server stops. This optional example lives in the full checkout.

## Use PostgreSQL on separate hosts

For a **new** report, run FastAPI and a Python worker against the same
PostgreSQL primary. Choose this for short, repeatable calculations. The
worker holds a row lock while it works. Already submitted to SQLite?
[Read the original receipt](#check-the-original-receipt) in that project.

With [gh fastapi-worker v1.6.1](https://github.com/primitivesystemsdev/gh-fastapi-worker/tree/v1.6.1#install)
and Python 3.11–3.14, save [fastapi-postgres-worker.zip](https://github.com/primitivesystemsdev/examples/releases/download/fastapi-postgres-worker-e0ca0c25/fastapi-postgres-worker.zip)
unopened in a new, empty private directory. From there, in Bash or Zsh,
verify and extract it.

```sh
report_dir=
gh fastapi-worker init-postgres && report_dir="$PWD/fastapi-postgres-worker"
```

After success, review the extracted code. In the same shell run

```sh
(cd "${report_dir:?Finish setup in this shell first}" && python3 -EBS -m postgres_reports.preview)
```

Expect `{"minimumInvoices":2}`. Two of the five invoices are worth 6,000
cents each and cover the 12,000-cent payment. The preview runs in memory.
It opens no database and saves no job.
To try a saved result, follow the [disposable database test](https://github.com/primitivesystemsdev/examples/blob/2b6bd650f1e11386be8521e772b63d2ce9c513e4/python/postgres_reports/DOWNLOAD.md#test-a-restart-on-a-disposable-database).

## Start with Copier

Use [Copier](https://copier.readthedocs.io/en/stable/generating/) if you
want to bring later changes into your own project. Review a [commit](https://github.com/primitivesystemsdev/fastapi-background-worker/commits/main)
that includes `copier.yml`. For a new project that will
[compare saved totals](#compare-a-completed-report-with-a-typescript-port),
check that the same commit includes `save_comparison.py`. For CSV downloads,
check for `report_csv.py` and `--save-csv` in `demo.py`.
Set `WORKER_SHA` to that starter commit’s full 40-character SHA.
With Git and Copier (tested with 9.19.2), run this in Bash or Zsh outside
existing projects.

```sh
(
  [[ ${WORKER_SHA:-} =~ ^[0-9a-f]{40}$ ]] || {
    echo 'Set WORKER_SHA to the full commit SHA.' >&2
    exit 1
  }
  mkdir -m 700 invoice-app &&
    copier copy --skip-tasks --vcs-ref="$WORKER_SHA" \
      gh:primitivesystemsdev/fastapi-background-worker invoice-app
)
```

Check the commit in `.copier-answers.yml` before running anything. In
`invoice-app`, [try the restart](#try-a-restart). Copying starts no job.

Lost the unmodified demo after approving `march`? Repeat the copy in a
different parent folder with `WORKER_SHA` set to the original answers file’s
`_commit`. Restore the original `REPORT_DB` path and [check the receipt](#check-the-original-receipt)
before running a worker. Skip initialization and approval. If you edited
the calculation, you need your own matching revision.

For updates, commit your edits and the answers file in your own Git repo.
Finish pending work with the original calculation and keep that checkout
and its private queue. On a clean branch, set `WORKER_SHA` to the full
40-character SHA of a newer reviewed commit. Run
`copier update --skip-tasks --vcs-ref="${WORKER_SHA:?}"` from the project root.
Check that `_commit` in `.copier-answers.yml` matches that SHA. Review
`git diff` and [rerun the restart test](#try-a-restart). Copier leaves
your external SQLite queue in place.

## Source

This starter includes the app, demo, tests, worker and [coding agent guide](AGENTS.md).
It adapts the [original SQLite worker](https://github.com/primitivesystemsdev/examples/tree/d06fff98a6e5d243872e8e26aac77d750b4620d1/python/first_worker/app_jobs)
under the [MIT license](LICENSE). Check your starting copy against
[this starter’s file digests](worker.sha256).

In [this version](report_jobs/jobs.py), the POST reads the receipt from
the same transaction that saves the request and returns it after commit.
Earlier copies reopened the queue to build the reply. If that failed,
the job could still be pending. [Check the original receipt](#check-the-original-receipt)
before doing anything else.

The [0.0.3 wheel](https://github.com/primitivesystemsdev/examples/releases/tag/python-worker-78f37bb7)
predates the warning about jobs waiting under another revision.
