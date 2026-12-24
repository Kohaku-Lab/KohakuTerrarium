"""How long the end of a server may take, for the server and for whoever ends it."""

import threading
from typing import Any

# For requests that are still open; after that the server saves the sessions.
REQUESTS_SECONDS = 3
# The same on a phone, where the page is gone already and the system waits only briefly.
PHONE_REQUESTS_SECONDS = 1
# For all of it; whoever waits may kill the server then.
END_SECONDS = 15.0


def wait_ended(server: Any) -> None:
    """Wait until a server that runs in a thread, and was asked to end, has saved."""
    thread: threading.Thread | None = getattr(server, "_kt_thread", None)
    if thread is not None:
        thread.join(END_SECONDS)


__all__ = ["END_SECONDS", "PHONE_REQUESTS_SECONDS", "REQUESTS_SECONDS", "wait_ended"]
