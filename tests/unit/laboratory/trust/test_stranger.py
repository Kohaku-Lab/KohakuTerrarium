"""What somebody without the pass code can send to a host, through real sockets."""

import asyncio

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from kohakuterrarium.laboratory._internal.protocol import HelloPayload, build_hello
from tests.helpers.machines.lab_sockets import Heard, address_of, laboratory

pytestmark = pytest.mark.timeout(60)


@pytest.mark.parametrize(("size", "times"), [(20_000_000, 1), (60_000, 50)])
async def test_much_in_few_bytes_is_not_unpacked(size, times):
    """Packed it is less than a real Hello, and unpacked it fills the memory."""
    hello = HelloPayload("1.1", "3.0", "a" * size, "x")
    async with laboratory("desk") as (host, desk):
        async with connect(address_of(host), proxy=None) as line:
            with pytest.raises(ConnectionClosed):
                for _ in range(times):
                    await line.send(build_hello(hello).encode())
                answer = await asyncio.wait_for(line.recv(), 20)
                pytest.fail(f"it was read: {answer[:200]}")

        # Who is known sends what it likes.
        heard, long = Heard(host, "test"), "b" * 2_000_000
        host.rights.allow("host", "test", "long")
        await desk.request(to_node="_host", namespace="test", type="long", body=long)
        assert heard.messages[0].body == long
