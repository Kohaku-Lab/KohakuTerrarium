"""A new session that the server refuses to start: the notice of one line says why."""

from types import SimpleNamespace

import httpx
import pytest

pytest.importorskip("kohakutui")

from kohakuterrarium.builtins.ktui.remote import RemoteSession
from kohakuterrarium.builtins.ktui.starting import Starting
from kohakuterrarium.utils.language import prefer


@pytest.fixture
def german():
    prefer("de")
    yield
    prefer(None)


@pytest.mark.parametrize("folder", ["C:\\a long\\way\\down\\", "/home/me/down/"])
async def test_the_reason_is_in_the_users_language_and_not_behind_a_path(
    german, folder
):
    said = f"{folder}config.yaml: `tools` must be a list, but it is the number 5"
    refuse = httpx.MockTransport(lambda _: httpx.Response(400, json={"detail": said}))
    session = RemoteSession("http://127.0.0.1:1", "s", token="t")
    session.http = httpx.AsyncClient(transport=refuse, base_url=session.base_url)
    notices = []
    shell = SimpleNamespace(
        app=SimpleNamespace(notify=lambda text, *_, **__: notices.append(text)),
        engine=SimpleNamespace(session=session),
    )
    await Starting(shell).in_server("/api/sessions/active/creature", {})
    reason = "config.yaml: `tools` muss eine Liste sein, ist aber die Zahl 5"
    assert notices[-1].endswith(f": {reason}")
