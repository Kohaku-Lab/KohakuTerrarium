"""A new session that cannot start: the notice of one line says why, and this one stays."""

from types import SimpleNamespace

import httpx
import pytest

pytest.importorskip("kohakutui")

from kohakuterrarium.terminal.ktui.remote.session import RemoteSession
from kohakuterrarium.terminal.ktui.start.starting import Starting
from kohakuterrarium.utils.wording.language import prefer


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


@pytest.mark.parametrize(
    "kind, file", [("creature", "config"), ("terrarium", "terrarium")]
)
async def test_what_cannot_be_read_does_not_end_the_session_it_was_chosen_in(
    tmp_path, kind, file
):
    folder = tmp_path / "gull"
    folder.mkdir()
    config = folder / f"{file}.yaml"
    config.write_text("name: gull\n  - oops: [", encoding="utf-8")
    notices, left = [], []
    shell = SimpleNamespace(
        app=SimpleNamespace(notify=lambda text, *_, **__: notices.append(text)),
        engine=SimpleNamespace(),
        exit=lambda: left.append(True),
    )
    await Starting(shell).start(f"{kind}:{folder}")
    assert left == [] and notices[0].startswith("not started: ")
    config.write_text("name: gull\ncreatures: []\n", encoding="utf-8")
    await Starting(shell).start(f"{kind}:{folder}")
    assert left == [True] and shell.next_creature == str(folder)
