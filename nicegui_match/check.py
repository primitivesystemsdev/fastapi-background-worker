"""Run as python -m nicegui_match.check. Everything is synthetic and temporary."""

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def test_panel():
    phase = os.environ["MATCH_TEST_PHASE"]
    from demo import BATCHES, REVIEWED
    from fastapi import Depends, HTTPException
    from handoff import ReportHandoff
    from nicegui import ui
    from nicegui.testing import user_simulation

    from nicegui_match.panel import match_panel

    session = {"owner": 1}
    rows = {
        1: (1, "close", REVIEWED, BATCHES["march"]),
        2: (2, "close", REVIEWED, BATCHES["april"]),
    }
    grants = list(rows.values()) if phase == "queue" else []

    def approved(*record):
        assert record in grants, "Unexpected approval request"
        grants.remove(record)
        return True

    reports = ReportHandoff(os.environ["MATCH_TEST_DB"], approved)

    def current_session():
        return session

    async def exercise():
        async with user_simulation() as user:
            @ui.page("/payments/{key}")
            async def payment(key: str, signed_in=Depends(current_session)):
                def load():
                    row = rows[signed_in["owner"]]
                    if row[1] != key:
                        raise HTTPException(404)
                    return row

                await match_panel(reports, load, new_request=phase == "queue")

            for owner in (1, 2):
                session["owner"] = owner
                await user.open(f"/payments/close?owner={3 - owner}")
                if phase == "queue":
                    await user.should_see("No receipt for this payment.")
                    assert rows[owner] in grants
                    user.find("Queue approved match").click()
                expected = "Pending. You can close this page."
                if phase == "results":
                    expected = f"Fewest invoices: {3 - owner}"
                await user.should_see(expected)
                await user.should_not_see("Queue approved match")
                print(f"Owner {owner} — {expected}")
            session["owner"] = 1
            user.find("Check receipt").click()
            await user.should_see("Payment changed. Reopen the page.")
        assert not grants

    asyncio.run(exercise())


def main():
    root = Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as directory:
        db = str(Path(directory).resolve() / "reports.sqlite")

        def worker(action):
            subprocess.run([sys.executable, "-EBS", "-m", "report_jobs", action, db],
                           cwd=root, check=True, timeout=30)

        def simulate(phase):
            print(f"NiceGUI {phase}", flush=True)
            env = dict(os.environ, MATCH_TEST_PHASE=phase, MATCH_TEST_DB=db,
                       NICEGUI_STORAGE_PATH=str(Path(directory) / phase),
                       NICEGUI_REDIS_URL="", PYTEST_ADDOPTS="")
            subprocess.run([sys.executable, "-B", "-m", "pytest", "-qs", "--disable-plugin-autoload",
                            "--noconftest", "-p", "no:cacheprovider", "nicegui_match/check.py"],
                           cwd=root, env=env, check=True, timeout=30)

        worker("init")
        simulate("queue")
        simulate("pending")
        worker("work")
        worker("work")
        simulate("results")
        worker("work")


if __name__ == "__main__":
    main()
