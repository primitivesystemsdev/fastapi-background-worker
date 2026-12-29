"""Export one approved synthetic example for a local totals comparison."""

import json
import os
import re
from hashlib import sha256
from pathlib import Path

from report_jobs.jobs import Jobs, MODEL, encode


def save_comparison(folder, *, database, owner, key, revision, batch):
    """Use the authenticated owner and the app's original, approved model_dump()."""
    if not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", key):
        raise ValueError("Check the original report key.")
    receipt = Jobs(database).read(owner, key)
    if receipt is None or receipt["state"] != "succeeded":
        raise ValueError("Check the original owner's completed receipt. Do not submit again.")

    sample = encode(batch).encode()
    if (receipt["revision"] != revision
            or sha256(MODEL.read_bytes()).hexdigest() != revision
            or receipt["inputSha256"] != sha256(sample).hexdigest()):
        raise ValueError("Check the approved input, request ID and calculation.py.")

    def reject_float(_):
        raise ValueError("The comparison needs integers for numeric inputs.")

    json.loads(sample, parse_float=reject_float)
    totals = receipt["result"]
    if (not isinstance(totals, dict) or not totals or "artifactId" in totals
            or any(type(n) is not int or abs(n) >= 2**53 for n in totals.values())):
        raise ValueError("The comparison needs named safe integer totals without artifactId.")

    folder = Path(folder)
    if not folder.is_absolute():
        raise ValueError("Choose a new absolute path in a private directory.")
    folder.mkdir(mode=0o700)
    for name, data in (("sample.json", sample), ("receipt.json", json.dumps(receipt).encode())):
        with open(folder / name, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as out:
            out.write(data)
    return folder
