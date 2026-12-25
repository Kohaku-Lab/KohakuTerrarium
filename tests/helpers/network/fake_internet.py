"""Public names of the fake tunnel programs, reached on this computer."""

from pathlib import Path

import httpx

from kohakuterrarium.api.remote_access.check.outside import try_to_get_in

from tests.helpers.network.fake_tunnel_programs import about


class FakeInternet(httpx.AsyncBaseTransport):
    """Leads every public name to the stand-in in ``folder``, as its company would."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._inner = httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        port = about(self._folder)["port"]
        here = request.url.copy_with(scheme="http", host="127.0.0.1", port=port)
        sent = httpx.Request(
            request.method, here, headers=request.headers, stream=request.stream
        )
        return await self._inner.handle_async_request(sent)

    async def check(self, origin, proof):
        """The look from outside, over this internet."""
        return await try_to_get_in(origin, proof, self)


async def name_known(_name: str) -> None:
    """Every name is known at once."""
