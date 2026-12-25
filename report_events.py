"""Optional SSE status signal for an existing authorized payment.

    @app.get("/payments/{key}/events")
    async def events(record=Depends(payment)):
        return await report_events(reports, *record)

Here `payment` authenticates the owner and loads the committed, immutable
server-side (owner, key, revision, batch). It must release its database session
before returning. Access is checked once, when the stream opens.

Each `report` event carries pending, succeeded, expired or unavailable.
An expired stream stops waiting. The job can still finish. Clients must
close their EventSource on any state except pending, and on error, or the browser
reconnects. After "succeeded", fetch the receipt and check it.
"""

import json
from asyncio import sleep
from time import monotonic

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

INTERVAL = 2  # Seconds between reads.
WINDOW = 10  # Start no new wait after this many seconds.
READS = 6  # Hard limit per stream, including the read before headers.
_PRIVATE = {"Cache-Control": "private, no-store"}
_FRAMES = {
    state: f"event: report\ndata: {state}\n\n".encode()
    for state in ("pending", "succeeded", "expired", "unavailable")
}


def _read(reports, owner, key, revision, batch):
    """Verify the original snapshot and return only its state."""
    try:
        state = json.loads(reports.receipt(owner, key, revision, batch).body)["state"]
        if state not in ("pending", "succeeded"):
            raise ValueError
    except ValueError:
        raise HTTPException(500, "Saved result is unreadable.", headers=_PRIVATE) from None
    return state


async def _stream(state, *record):
    deadline = monotonic() + WINDOW
    reads = 1
    while state == "pending" and reads < READS and monotonic() < deadline:
        yield _FRAMES["pending"]
        await sleep(INTERVAL)  # No thread is held while waiting.
        reads += 1
        try:
            state = await run_in_threadpool(_read, *record)
        except HTTPException:  # Headers are sent, so end without details.
            state = "unavailable"
    yield _FRAMES["expired" if state == "pending" else state]


async def report_events(reports, owner, key, revision, batch):
    """Read once so errors keep their HTTP status, then stream fixed frames."""
    record = reports, owner, key, revision, batch
    state = await run_in_threadpool(_read, *record)
    return StreamingResponse(
        _stream(state, *record),
        media_type="text/event-stream",
        headers={**_PRIVATE, "X-Accel-Buffering": "no"},
    )
