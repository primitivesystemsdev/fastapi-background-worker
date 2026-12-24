"""Explicit setup or one approved calculation. Run from the package's parent."""

import argparse
from .jobs import Jobs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("init", "work"))
    parser.add_argument("database")
    args = parser.parse_args()
    jobs = Jobs(args.database)
    if args.command == "init":
        jobs.init()
        print("Created the queue.")
    elif jobs.work_one():
        print("Saved a result.")
    else:
        print("No pending jobs for this calculation revision.")


if __name__ == "__main__":
    main()
