"""Limit the read_invoice_match tool to one original, app-selected approval."""

import hashlib
import json
from types import SimpleNamespace

from finish_report import approval
from invoice_tools import invoice_tools
from report_jobs.jobs import encode


def saved_match_reader(database, owner_for_token, payment_for, snapshot):
    """Read the trusted binary approval stream once. Recheck access on every GET."""
    try:
        selected_owner, selected_key, revision, digest = approval(snapshot)
    except (OSError, TypeError, ValueError, RecursionError):
        raise ValueError("Check the original approval snapshot.") from None

    def selected_payment(owner, key):
        if (owner, key) != (selected_owner, selected_key):
            return None
        row = payment_for(owner, key)
        if row is None or row.revision != revision:
            return None
        try:
            payload = encode(row.batch)
        except (TypeError, ValueError, RecursionError):
            return None
        if hashlib.sha256(payload.encode()).hexdigest() != digest:
            return None
        # Give the existing receipt check exactly the data we just compared.
        return SimpleNamespace(revision=revision, batch=json.loads(payload))

    return invoice_tools(database, owner_for_token, selected_payment)
