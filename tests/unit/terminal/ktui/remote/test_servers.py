"""Finding the sessions that the servers of this computer run."""

import httpx
import pytest

from kohakuterrarium.terminal.ktui.remote import servers

ROWS = {
    servers.RUNNING: [{"session_id": "s1", "name": "solo"}],
    servers.OPEN: [{"runtime_id": "s1", "saved_name": "solo_1", "title": "Pier"}],
}


@pytest.mark.parametrize("late", [servers.RUNNING, servers.OPEN])
async def test_a_server_that_answers_one_question_is_asked_the_other_again(
    monkeypatch, late
):
    """Fault: on a busy computer ``kt attach`` says that nothing runs."""
    waits = [late]

    def answer(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path in waits:
            waits.remove(path)
            raise httpx.ConnectTimeout("late", request=request)
        return httpx.Response(200, json=ROWS[path])

    def client_of(url: str) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=url, transport=httpx.MockTransport(answer))

    monkeypatch.setattr(servers, "client_of", client_of)
    (row,) = await servers.running_everywhere("http://127.0.0.1:9")
    assert (row["name"], row["saved_name"], row["shown"]) == ("solo", "solo_1", "Pier")
