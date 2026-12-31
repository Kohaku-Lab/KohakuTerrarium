"""What every route of a session answers when its creature or session is not there,
and when the operation behind it refuses."""

import inspect
import re

import httpx
import pytest

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.errors import ConflictError, HistoryMutationConflictError
from kohakuterrarium.modules.plugin.base import PluginLockedError
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder

# Something valid for every body and question; a route reads what it knows.
BODY = {
    "message": "x",
    "content": "x",
    "model": "m",
    "name": "n",
    "updates": {},
    "path": ".",
    "options": {},
    "tool": "t",
    "command": "help",
    "channel": "c",
    "direction": "send",
    "to": "b",
    "limit": 1,
    "event_id": "e",
    "kind": "html",
    "title": "t",
    "based_on": 1,
    "errors": [],
    "changes": [],
    "sender": "alice",
    "receiver": "alice",
    "config_path": "x",
    "status": "paused",
    "creature_id": "alice",
}
ASKED = {
    "path": ".",
    "stream": "events",
    "ref": "r",
    "history_id": "h",
    "q": "x",
    "name": "x",
}
CHECK = {"prompt": "x", "every_minutes": 5}
BODY_OF = {
    "PUT asking": {"choice": "ask"},
    "POST asking/as-before": {"question": "q"},
    "POST chat": {"message": "x"},
    "POST pearls": {"kind": "doc", "content": "x"},
    "POST pearls/{pearl_id}/versions": {"based_on": "v", "content": "x"},
    "POST shell-lines": {"id": "line-one", "line": "x"},
    "POST mcp": {"servers": [{"name": "n", "command": "x"}]},
    "POST mcp/read": {"text": "npx x"},
    "PUT mcp/{name}": {"whose": "creature", "to": "session"},
    "POST memory/take-over": {"folder": "x"},
    "POST active/look": {"look": "coral"},
    "POST input/answers": {"answers": [{"event_id": "e", "action_id": "ok"}]},
    "POST triggers": CHECK,
    "PUT triggers/{trigger_id:path}": CHECK,
    "POST undo": {"changes": [{"id": "c", "path": "x", "hunks": []}]},
}
MUTATIONS = {
    "POST regenerate",
    "POST messages/{msg_idx}/edit",
    "POST messages/{msg_idx}/rewind",
}
# Their own files say what these answer.
OF_THEIR_OWN = {
    "GET pearls/saved-as",
    "POST mcp/read",
    "GET memory",
    "PUT memory",
    "GET input",
    "POST input",
    "DELETE input/{event_id}",
    "DELETE input/answers/{event_id}",
    "GET undone",
    "POST undo",
    "POST go-on",
    "POST wiring/outputs",
}
# What a route looks its creature up with; everything else refuses.
LOOKUPS = {"list_creatures", "get_creature_info", "list_graphs", "get_graph"}


class _Refusing(LocalTerrariumService):
    """The creatures are there; every operation on them ends in ``error``."""

    def __init__(self, engine):
        super().__init__(engine)
        self.error: Exception = KeyError("gone")
        self.chat = self._refuse_stream
        for name, method in inspect.getmembers(LocalTerrariumService):
            if name.startswith("_") or name in LOOKUPS:
                continue
            if inspect.iscoroutinefunction(method):
                setattr(self, name, self._refuse)
            elif inspect.isasyncgenfunction(method):
                setattr(self, name, self._refuse_stream)

    async def _refuse(self, *_, **__):
        raise self.error

    async def _refuse_stream(self, *_, **__):
        raise self.error
        yield


@pytest.fixture
async def ask(iter_api_routes):
    """Ask every route of a creature or of a session; the status of each."""
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    service, app = _Refusing(engine), create_app()
    app.dependency_overrides[get_service] = lambda: service
    routes = sorted(
        (method, path)
        for path, route in iter_api_routes(app)
        for method in route.methods
        if path.startswith("/api/sessions/") and "{session_id}" in path
    )
    here = {"session_id": engine.get_creature("alice").graph_id, "msg_idx": "0"}
    here |= {"event_id": "1", "module_type": "plugin", "version_id": "1"}
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)

    async def _ask(
        *, creature=None, session=None, error=None, read=lambda one: one.status_code
    ):
        if error is not None:
            service.error = error
        given = {**here, "creature_id": creature or "alice"}
        if session:
            given["session_id"] = session
        statuses = {}
        for method, path in routes:
            if ("{creature_id}" in path) != (creature is not None):
                continue
            url = re.sub(r"\{(\w+)[^}]*\}", lambda m: given.get(m[1], "x"), path)
            name = path.removeprefix("/api/sessions/").replace("{session_id}/", "")
            name = f"{method} {name.replace('creatures/{creature_id}/', '')}"
            body = None if method == "GET" else BODY_OF.get(name, BODY)
            answer = await http.request(method, url, params=ASKED, json=body)
            statuses[name] = read(answer)
        return statuses

    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
        yield _ask
    await engine.shutdown()


def _but(usual: int, statuses: dict) -> dict:
    """The routes that answer something else, and what."""
    other: dict = {}
    for route, status in statuses.items():
        if status != usual and route not in OF_THEIR_OWN:
            other.setdefault(status, set()).add(route)
    return other


async def test_a_creature_that_is_not_there(ask):
    assert set((await ask(creature="ghost")).values()) == {404}
    # Gone between the lookup and the operation.
    statuses = await ask(creature="alice", error=KeyError("gone"))
    assert _but(404, statuses) == {
        200: {"GET wiring/sinks"},
        400: {"POST topology/wire", "DELETE topology/wire"},
    }
    nothing_asked = {
        "GET input",
        "DELETE input/{event_id}",
        "DELETE input/answers/{event_id}",
        "POST mcp/read",
    }
    assert {
        route: status
        for route, status in statuses.items()
        if route in OF_THEIR_OWN - nothing_asked and status != 404
    } == {}


async def test_a_session_that_is_not_there(ask):
    statuses = await ask(session="ghost", error=KeyError("gone"))
    live = {r: s for r, s in statuses.items() if " active/" in r or " topology/" in r}
    assert _but(404, live) == {
        200: {"POST active/keep"},
        400: {"POST topology/channels"},
    }


async def test_an_error_is_told_without_quotes_around_it(ask):
    """As ``str`` of a ``KeyError`` has them."""
    for asked in ({"session": "ghost"}, {"creature": "alice"}):
        error = KeyError("the thing is gone")
        answers = await ask(**asked, error=error, read=lambda one: one.text)
        assert not [route for route, text in answers.items() if "\"'the thing" in text]
        assert any("the thing is gone" in text for text in answers.values())


async def test_a_value_that_cannot_be_used(ask):
    refused = _but(500, await ask(creature="alice", error=ValueError("bad")))
    history = {"GET history", "GET history/detail"}
    options = "modules/{module_type}/{name}/options"
    assert refused.pop(400) == history | {
        "PATCH scratchpad",
        "POST active/rename",
        "POST command",
        "GET mcp",
        "POST mcp",
        "PUT mcp/{name}",
        "DELETE mcp/{name}",
        "POST memory/take-over",
        "POST model",
        "POST modules/{module_type}/{name}/toggle",
        "POST topology/wire",
        "DELETE topology/wire",
        "PUT active/spawn",
        "PUT native-tool-options",
        "PUT working-dir",
        f"GET {options}",
        f"PUT {options}",
    }
    assert refused.pop(409) == MUTATIONS
    assert refused.pop(404) == {"POST plugins/{plugin_name}/toggle"}
    refused = _but(500, await ask(error=ValueError("bad")))
    assert refused[400] == {
        "POST active/terrariums/rename",
        "POST active/creatures",
        "POST active/recipes",
        "POST topology/channels",
        "POST topology/channels/{channel}/send",
        "POST topology/connect",
        "POST topology/disconnect",
        "DELETE topology/channels/{channel}",
    }


async def test_what_is_busy_or_locked_is_a_conflict(ask):
    busy = ConflictError("busy")
    assert _but(409, await ask(creature="alice", error=busy)) == {
        200: {"GET wiring/sinks"}
    }
    locked = await ask(creature="alice", error=PluginLockedError("locked"))
    assert {route for route, status in locked.items() if status == 409} == {
        "POST plugins/{plugin_name}/toggle",
        "PUT modules/{module_type}/{name}/options",
        "PUT working-dir",
        *MUTATIONS,
    }


async def test_a_change_of_the_history_says_what_is_in_its_way(ask):
    error = HistoryMutationConflictError(
        "jobs running", code="jobs_running", data={"jobs": [{"id": "j1"}]}
    )
    answers = await ask(creature="alice", error=error, read=lambda one: one.json())
    for route in (*MUTATIONS, "POST interrupt"):
        assert answers[route]["detail"] == {
            "code": "jobs_running",
            "message": "jobs running",
            "jobs": [{"id": "j1"}],
        }
