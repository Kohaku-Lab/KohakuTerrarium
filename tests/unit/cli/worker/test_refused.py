"""What a worker says when the host does not take it: in the language of its user."""

import pytest

from kohakuterrarium.cli.words import reason
from kohakuterrarium.laboratory._internal.client import ClientConnector, ClientError
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport
from kohakuterrarium.laboratory.config import ClientConfig, HostConfig
from kohakuterrarium.utils.wording.language import prefer


@pytest.fixture
async def join():
    """Connects a worker to a host that has ``desk`` and has blocked ``attic``."""
    InProcTransport._clear_registry()
    config = HostConfig(bind_host="h", bind_port=1, token="right")
    host = HostEngine(config, InProcTransport())
    await host.start()
    workers = []

    async def connect(name: str, token: str = "right") -> None:
        given = ClientConfig(client_name=name, host_url="h:1", token=token)
        workers.append(ClientConnector(given, InProcTransport()))
        await workers[-1].start()

    await connect("desk")
    await host.block_client("attic")
    prefer("zh-TW")
    yield connect
    prefer(None)
    for worker in workers:
        await worker.stop()
    await host.stop()
    InProcTransport._clear_registry()


@pytest.mark.parametrize(
    ("name", "token", "says"),
    [
        ("shed", "wrong", "通行碼"),
        ("attic", "right", "封鎖"),
        ("desk", "right", "--name"),
    ],
)
async def test_why_it_may_not_join_is_said_in_the_language_of_the_user(
    join, name, token, says
):
    with pytest.raises(ClientError) as refused:
        await join(name, token)
    said = reason(refused.value)
    assert says in said and "machine" not in said
