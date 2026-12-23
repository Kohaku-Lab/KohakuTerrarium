"""An app on a loopback port, and hosts of the internet that lead to it."""

import importlib
import importlib.util
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import urlsplit

import uvicorn

from tests.helpers.waiting import wait_until_sync


@contextmanager
def serving(app: Any) -> Iterator[str]:
    """Serve ``app`` from a thread of its own; gives its address."""
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_until_sync(lambda: server.started, what="the local server")
    try:
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(10)


def lead_hosts_to(monkeypatch: Any, url: str, *hosts: str) -> None:
    """Requests to ``hosts`` reach ``url`` instead, with their ``Host`` header."""
    local = urlsplit(url)
    # The OpenAI SDK brings the second one.
    for name in ("httpx", "httpx2"):
        if importlib.util.find_spec(name) is None:
            continue
        transport = importlib.import_module(name).AsyncHTTPTransport
        send = transport.handle_async_request

        async def redirected(self, request, send=send):
            if request.url.host in hosts:
                request.url = request.url.copy_with(
                    scheme=local.scheme, host=local.hostname, port=local.port
                )
            return await send(self, request)

        monkeypatch.setattr(transport, "handle_async_request", redirected)
