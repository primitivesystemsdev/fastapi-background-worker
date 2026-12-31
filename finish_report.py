"""Check one trusted approval snapshot on stdin. Only --work runs the calculation."""

import argparse
import hashlib
import json
import re
import sys
from uuid import UUID

from report_jobs.jobs import encode, owner_key
from run_worker import Queue, QueueError

MAX_SNAPSHOT = 128 * 1024


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def approval(stream):
    # Bound the envelope too. encode applies the worker's separate batch limit.
    raw = stream.read(MAX_SNAPSHOT + 1)
    if len(raw) > MAX_SNAPSHOT:
        raise ValueError
    data = json.loads(raw.decode(), object_pairs_hook=unique_fields)
    if not isinstance(data, dict) or data.keys() != {"owner", "id", "revision", "batch"}:
        raise ValueError
    owner, key, revision = data["owner"], data["id"], data["revision"]
    if isinstance(owner, str):
        owner = UUID(owner)
        if str(owner) != data["owner"]:
            raise ValueError
    owner_key(owner)
    if not re.fullmatch("[a-zA-Z0-9_-]{1,64}", key) or not re.fullmatch("[a-f0-9]{64}", revision):
        raise ValueError
    digest = hashlib.sha256(encode(data["batch"]).encode()).hexdigest()
    return owner, key, revision, digest


def match(queue, owner, key, revision, digest):
    saved = queue.read(owner, key)
    if not saved or (saved["id"], saved["revision"], saved["inputSha256"]) != (key, revision, digest):
        raise QueueError("No matching receipt. Check the original approval and queue.")
    return saved["state"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("database", help="absolute path to the existing private queue")
    parser.add_argument("--work", action="store_true", help="finish only this pending request")
    args = parser.parse_args()
    if sys.stdin.isatty():
        parser.error("Redirect a private JSON snapshot with owner, id, revision and batch.")
    try:
        snapshot = approval(sys.stdin.buffer)
    except (OSError, TypeError, ValueError, RecursionError):
        sys.exit("Expected one original JSON snapshot with owner, id, revision and batch.")

    print(run(args.database, snapshot, work=args.work))


class ApprovedQueue(Queue):
    """Check the actual row selected for calculation, even after a restore."""

    def __init__(self, database, snapshot):
        super().__init__(database)
        owner, key, revision, digest = snapshot
        self.expected = owner_key(owner), key, revision, digest

    def _run(self, job):
        if job is not None:
            owner, key, payload = job
            digest = hashlib.sha256(payload.encode()).hexdigest()
            if (owner, key, self.revision, digest) != self.expected:
                raise QueueError("No matching receipt. Check the original approval and queue.")
        return super()._run(job)


def run(database, snapshot, *, work):
    owner, key, revision, _ = snapshot
    try:
        with ApprovedQueue(database, snapshot) as queue:
            state = match(queue, *snapshot)
            if state == "pending" and work:
                if queue.revision != revision:
                    raise QueueError("Pending under another revision. Restore the original worker.")
                if not queue.work_request(owner, key):
                    raise QueueError("No pickup. Check the original receipt before doing more work.")
                state = match(queue, *snapshot)
            queue.check_path()
    except QueueError as error:
        sys.exit(str(error))
    except (Exception, KeyboardInterrupt):
        # Errors from the app's calculation can contain private values.
        sys.exit("Could not confirm the report. Check the original queue and receipt before continuing.")
    return state


if __name__ == "__main__":
    main()
