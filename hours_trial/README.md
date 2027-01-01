# Reopen a FastAPI report after the page closes

A team logs 10, 31 and 42 minutes. Round each entry up to the next
15-minute unit. The answer should be 1 + 3 + 3 = 7 units.

Use a fresh private folder, Python 3.11+ with SQLite, FastAPI and
Pydantic 2. The trial uses your Python environment. If you need the
tested versions, install `fastapi==0.168.3` and `pydantic==2.14.4`
in a separate virtual environment. Installation may download packages.

**Starting from the source checkout?** From its root, run
`python3 -ISB hours_trial/build.py new-output` to build `fastapi-hours.zip`.
Skip this step if you already have the ZIP.

## Run one request

Extract the ZIP and open Bash or Zsh inside `fastapi-hours/`.
Review [the synthetic approval](approved.json), `report_jobs/calculation.py`
and [the route](hours.py). Run one line at a time. Stop on errors.

```sh
python3 -EB hours.py save
python3 -EBS finish_report.py "$PWD/.hours/queue.sqlite" --work < approved.json
python3 -EB hours.py read
```

1. POST `/hours/week-1` saves the request. The simulated page closes
   at the 202 headers, before it gets the body. That Python process exits.
2. The separate worker checks the original approval and runs only that
   request. Expect `succeeded`.
3. A new FastAPI process handles GET on the same URL. Expect
   `week-1 succeeded` and `{"units": 7}`.

Lost a reply? Run only the last line. Before pickup it prints
`week-1 pending`. Keep the original folder, approval and private
`.hours/` queue together. On a mismatch, restore the original files
and read again. Never create another queue to recover a result.

## Try your function

In a **fresh extraction**, bill the whole week as one block. In
`report_jobs/calculation.py`, replace only the return line.

```python
    return {"units": (sum(batch["minutes"]) + unit - 1) // unit}
```

Review the new function. Run `shasum -a 256 report_jobs/calculation.py`
or `sha256sum report_jobs/calculation.py`. Copy the 64-character digest
into `revision` in this fresh `approved.json` only. Repeat the three
commands. Expect 6 units for 83 minutes. Keep your calculation pure,
self-contained and limited to the standard library.

This local trial simulates sign-in and a browser in memory. It opens no
port and ignores `REPORT_DB`. Keep real data out. For your own app,
keep your authentication and server-side approval policy. Load a committed
snapshot by signed-in owner and key on every request. Use the two
`ReportHandoff` calls in `hours.py` with one persistent private queue
shared by your app and worker. Run one worker at a time.
