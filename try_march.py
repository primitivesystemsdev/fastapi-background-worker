"""Approve one synthetic March match in a fresh private folder and keep its CSV."""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="new absolute directory outside the project")
    folder = parser.parse_args().folder
    if "REPORT_DB" in os.environ:
        parser.error("REPORT_DB is set. Check the original receipt instead.")
    root = Path(__file__).resolve().parent
    if not folder.is_absolute() or folder.resolve().is_relative_to(root):
        parser.error("Choose a new absolute directory outside the project.")

    from demo import BATCHES, REVIEWED
    from report_jobs.jobs import REVISION

    if REVISION != REVIEWED or BATCHES["march"] != {"invoices": [50, 75], "payment": 125}:
        sys.exit("Use the original reviewed calculation and March batch for this example.")
    try:
        folder.mkdir(mode=0o700)
    except FileExistsError:
        sys.exit("Folder already exists. Keep it and check the original receipt.")
    except OSError:
        sys.exit("Cannot create the sample folder. Check the parent directory and permissions.")

    database = str(folder / "jobs.sqlite")
    csv = database + ".march.csv"

    def run(*args):
        subprocess.run(
            [sys.executable, *args], cwd=root,
            env={**os.environ, "REPORT_DB": database}, check=True,
        )

    try:
        run("-EBS", "-m", "report_jobs", "init", database)
        run("-B", "demo.py", "approve", "march")
        run("-B", "demo.py", "receipt", "march")
        run("-EBS", "demo.py", "finish", "march")
        run("-B", "demo.py", "receipt", "march", "--save-csv", csv)
        run("-B", "demo.py", "receipt", "march", "--check-csv", csv)
    except (OSError, subprocess.CalledProcessError, KeyboardInterrupt):
        sys.exit("Stop. Keep the folder and check the original receipt. Do not approve again.")


if __name__ == "__main__":
    main()
