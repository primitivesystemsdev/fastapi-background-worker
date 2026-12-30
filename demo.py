"""Exercise one request in process. No network listener or real sign-in."""

import argparse
import asyncio
import hashlib
import json
import os
import stat
from pathlib import Path

# Review calculation.py before changing this pin. Never approve a digest on load.
REVIEWED = "c30f883cd0d825adebbfa73f635be3e89ac3d5fa3bfb42c727e70d6f8bd30407"
BATCHES = {
    "march": {"invoices": [50, 75], "payment": 125},
    "april": {"invoices": [50, 75, 125], "payment": 125},
}


def save_new(path, data, label):
    try:
        with open(path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as file:
            file.write(data)
    except FileExistsError:
        raise SystemExit(f"File already exists. Choose a new path for the {label}.") from None
    except OSError:
        raise SystemExit(f"Could not save the full {label}. Retry the GET with a new path.") from None
    print(f"Saved the completed {label} to {path}")


def check_file(path, expected):
    def read_only(name, flags):
        return os.open(name, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))

    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            raise OSError
        with open(path, "rb", opener=read_only) as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                raise OSError
            if file.read(len(expected) + 1) != expected:
                raise SystemExit("CSV differs from the saved match. Keep the original file.")
    except OSError:
        raise SystemExit("Could not read a regular CSV file. Check the original path.") from None
    print(f"Verified CSV: {len(expected)} bytes, SHA-256 {hashlib.sha256(expected).hexdigest()}")


async def request(action, key, *, save_receipt=None, save_csv=None, check_csv=None):
    if check_csv is not None and action != "receipt":
        raise SystemExit("--check-csv is for a GET only. Nothing submitted or run.")
    if save_csv is not None and action != "receipt":
        raise SystemExit("--save-csv is for a GET only. Nothing submitted or run.")
    if save_receipt is not None and action != "receipt":
        raise SystemExit("--save-receipt is for a GET only. Nothing submitted.")
    database = Path(os.environ.get("REPORT_DB", ""))
    if not database.is_absolute() or not database.is_file():
        raise SystemExit("Set REPORT_DB to the absolute path of your initialized queue.")

    if action == "finish":
        from finish_report import run
        from report_jobs.jobs import encode

        digest = hashlib.sha256(encode(BATCHES[key]).encode()).hexdigest()
        print(run(database, (1, key, REVIEWED, digest), work=True))
        return

    try:
        from httpx import ASGITransport, AsyncClient

        from app import create_app
    except ModuleNotFoundError as exc:
        if exc.name not in ("fastapi", "httpx"):
            raise
        raise SystemExit(
            f"Missing {exc.name}. Use the uv run --locked --group demo commands in README.md."
        ) from None
    from report_jobs.jobs import REVISION, encode

    if action == "approve" and REVISION != REVIEWED:
        raise SystemExit(
            "calculation.py changed. Review the new calculation before updating REVIEWED in demo.py."
        )
    batch = BATCHES[key]

    def demo_owner():
        return 1

    def approved(owner, request_id, revision, payload):
        return (
            action == "approve"
            and (owner, request_id, revision, payload) == (1, key, REVIEWED, batch)
        )

    app = create_app(database, demo_owner, approved)
    path = f"/reports/{key}"
    csv_requested = save_csv is not None or check_csv is not None
    if csv_requested:
        from handoff import ReportHandoff
        from report_csv import report_csv

        reports = ReportHandoff(database, approved)
        path = f"/payments/{key}/report.csv"

        @app.get(path)
        def download():
            return report_csv(reports, demo_owner(), key, REVIEWED, batch)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://demo.invalid") as api:
        if action == "approve":
            # An otherwise writable restored file may be refused by finish.
            from run_worker import QueueError, private_file

            try:
                private_file(database)
            except QueueError as error:
                raise SystemExit(f"No POST sent. {error}") from None
            response = await api.post(path, json=batch)
            if response.status_code == 503:
                raise SystemExit(
                    "POST 503. Save unconfirmed. Check the original REPORT_DB and use "
                    f"demo.py receipt {key}. Do not approve again."
                )
            if response.status_code not in (200, 202):
                raise SystemExit(f"POST {response.status_code}. Stop and check the approval and ID.")
            print(f"POST {path} {response.status_code} (reply body discarded)")
            return

        response = await api.get(path)
        if response.status_code == 202 and csv_requested:
            raise SystemExit(f"GET {path} pending. No file saved. Check this receipt again later.")
        if response.status_code != 200:
            raise SystemExit(
                f"GET {path} {response.status_code}. Stop and check the original REPORT_DB and ID. "
                "Do not approve again."
            )
        if csv_requested:
            if response.headers.get("content-type", "").split(";")[0] != "text/csv":
                raise SystemExit("Expected a CSV download. No file saved.")
            if check_csv is not None:
                check_file(check_csv, response.content)
            else:
                save_new(save_csv, response.content, "CSV")
            return
        receipt = response.json()
        expected = hashlib.sha256(encode(batch).encode()).hexdigest()
        if (receipt["id"], receipt["revision"], receipt["inputSha256"]) != (key, REVIEWED, expected):
            raise SystemExit("Receipt mismatch. Stop and check the original request and release.")
        if receipt["state"] == "pending" and REVISION != receipt["revision"]:
            raise SystemExit(
                f"GET {path} pending. Run the original worker with the same REPORT_DB "
                f"and calculation.py SHA-256 {receipt['revision']}. Do not approve again."
            )
        if save_receipt is not None:
            if receipt["state"] != "succeeded":
                raise SystemExit(f"GET {path} pending. No file saved. Check this receipt again later.")
            save_new(save_receipt, response.content + b"\n", "receipt")
        print(f"GET {path} {receipt['state']}")
        if receipt["state"] == "succeeded":
            print(json.dumps(receipt["result"], sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Lost the POST reply? Use receipt with the original REPORT_DB and key.",
    )
    parser.add_argument(
        "action", choices=("approve", "receipt", "finish"),
        help="approve submits (POST). receipt reads (GET). finish runs only that saved demo job.",
    )
    parser.add_argument("key", choices=BATCHES, help="Synthetic invoice batch from demo.py.")
    output = parser.add_mutually_exclusive_group()
    output.add_argument(
        "--save-csv", metavar="FILE",
        help="With receipt only, download the completed match to a new private CSV file.",
    )
    output.add_argument(
        "--check-csv", metavar="FILE",
        help="With receipt only, compare an existing CSV with the completed match without writing.",
    )
    output.add_argument(
        "--save-receipt", metavar="FILE",
        help="With receipt only, save the completed GET body to a new private JSON file.",
    )
    args = parser.parse_args()
    asyncio.run(request(**vars(args)))
