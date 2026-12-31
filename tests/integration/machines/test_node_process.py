"""Integration suite for ``laboratory/node/apart`` and ``serving/node``.

A server whose creatures run in a process of their own, which is a real one here. The
model is scripted in both processes: in the other one by ``KT_TEST_LLM_SCRIPT``.
"""

import asyncio
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from functools import partial

import psutil
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api import deps
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.at_work import sessions_at_work
from kohakuterrarium.api.managers import keeper as managers_module
from kohakuterrarium.api.node import make_node
from kohakuterrarium.api.node_watch import NodeNews
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.ws import changes
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.laboratory.delivery.shelf import HOST_SHELF, MessageShelf
from kohakuterrarium.machines.node.apart import keeper as keeper_module
from kohakuterrarium.machines.node.parts import NodeParts
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.clock import FakeClock
from kohakuterrarium.utils.file.atomic import read_json
from kohakuterrarium.utils.logging import LOG_NAME
from kohakuterrarium.utils.process import identity
from tests.helpers.machines.slow_start import SlowCreature
from tests.helpers.machines.lab_sockets import Wire, join
from tests.helpers.machines.two_workers import read_by
from tests.helpers.waiting import DEFAULT_TIMEOUT, wait_until

pytestmark = pytest.mark.timeout(300)

SLOW = {"response": "word " * 400, "delay_per_chunk": 0.1, "chunk_size": 5}
ASKS = {
    "match": "which colour",
    "response": "Let me think. " * 8
    + "[/ask]\n@@title=Red or blue?\n@@wait=true\n[ask/]",
    "delay_per_chunk": 0.1,
    "chunk_size": 5,
}
CREATURE = """name: {name}
system_prompt: You help.
tool_format: bracket
tools: [{{name: ask, type: builtin}}]
input: {{type: none}}
output: {{type: none}}
"""

PACKAGE = """name: {name}
version: 1.0.0
ui: {{api: "{name}_page:router"{more}}}
"""
NODE_CODE = """import os

def look(engine):
    return {"pid": os.getpid(), "names": [c.name for c in engine.list_creatures()]}
"""
PAGE = """from fastapi import APIRouter, Depends
from kohakuterrarium.api.ext import package_node

router = APIRouter()

@router.get("/look")
async def look(node=Depends(package_node)):
    return await node.call("look")
"""
ENGINE_PAGE = """import asyncio
import os

from fastapi import APIRouter, Depends, File, Request, UploadFile, WebSocket
from fastapi.responses import StreamingResponse
from kohakuterrarium.api.ext import current_engine, current_user, package_name
from kohakuterrarium.api.ext import package_node, require_admin
from kohakuterrarium.errors import NotFoundError

router = APIRouter()

@router.get("/look")
async def look(engine=Depends(current_engine), user=Depends(current_user)):
    names = [c.name for c in engine.list_creatures()]
    return {"pid": os.getpid(), "names": names, "user": user and user.username}

@router.post("/send/{to}", status_code=201)
async def send(to: str, more: str, request: Request, file: UploadFile = File(...),
               package=Depends(package_name)):
    size = len(await file.read())
    return [os.getpid(), to, more, request.headers["x-own"], size, package]

@router.get("/large")
async def large():
    return "x" * 300_000

@router.get("/missing")
async def missing():
    raise NotFoundError("no such bot")

@router.get("/endless")
async def endless():
    async def lines():
        while True:
            yield b"still here"
            await asyncio.sleep(0.01)
    return StreamingResponse(lines(), headers={"x-kind": "endless"})

made = []

@router.get("/heavy")
async def heavy():
    async def pieces():
        for number in range(400):
            made.append(number)
            yield bytes(65536)
    return StreamingResponse(pieces())

@router.get("/heavy/made")
async def heavy_made():
    return len(made)

@router.get("/settings", dependencies=[Depends(require_admin)])
async def settings():
    return "open"

@router.get("/everyone")
async def everyone(node=Depends(package_node)):
    return await node.call_all("look")

@router.websocket("/talk")
async def talk(ws: WebSocket, engine=Depends(current_engine)):
    await ws.accept(subprotocol=ws.scope["subprotocols"][0])
    text = await ws.receive_text()
    await ws.send_json([text, len(engine.list_creatures())])
    await ws.send_bytes(text.encode())
    await ws.close(4001)
"""

SERVICE_PAGE = """import os

from fastapi import APIRouter, Depends, HTTPException
from kohakuterrarium.api.ext import current_service
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

router = APIRouter()

@router.get("/look")
async def look(service=Depends(current_service)):
    if not isinstance(service, LocalTerrariumService):
        raise HTTPException(409, "Local creature required.")
    names = [c.name for c in service.engine.list_creatures()]
    return {"pid": os.getpid(), "names": names}
"""


def _install(root, name, page, more="", **modules):
    folder = root / "packages" / name
    (folder / "ui").mkdir(parents=True)
    text = PACKAGE.format(name=name, more=more)
    (folder / "kohaku.yaml").write_text(text, encoding="utf-8")
    for module, source in {f"{name}_page": page, **modules}.items():
        (folder / f"{module}.py").write_text(source, encoding="utf-8")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Folders of a server, with two creatures; gives a function that sets the replies."""
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.setenv("KT_NODE_PROCESS", "separate")
    script = tmp_path / "script.json"
    monkeypatch.setenv("KT_TEST_LLM_SCRIPT", str(script))
    monkeypatch.chdir(tmp_path)
    for name in ("alice", "bob"):
        (tmp_path / name).mkdir()
        text = CREATURE.format(name=name)
        (tmp_path / name / "config.yaml").write_text(text, encoding="utf-8")

    def replies(*script_entries):
        script.write_text(json.dumps({"script": script_entries}), encoding="utf-8")

    more = ", node: look_node"
    _install(tmp_path / "config", "look", PAGE, more, look_node=NODE_CODE)
    _install(tmp_path / "config", "old", ENGINE_PAGE)
    _install(tmp_path / "config", "older", SERVICE_PAGE)
    replies("fine")
    deps.set_service(None)
    yield replies
    deps.set_service(None)
    close_session_index()


def _until(check, seconds=DEFAULT_TIMEOUT):
    end = time.monotonic() + seconds
    while not (found := check()):
        assert time.monotonic() < end, "it does not happen"
        time.sleep(0.05)
    return found


def _ended(pid):
    """Tells whether the process that has this id now has ended; another may get the id."""
    its = identity.identity(pid)
    return lambda: identity.match(pid, its, None).ended


def _read_until(ws, kind):
    frames = []
    while kind not in [frame.get("type") for frame in frames]:
        frame = ws.receive_json()
        frames += frame["frames"] if frame.get("type") == "frames" else [frame]
    return frames


@contextmanager
def _heard_at_once(client, *kinds):
    """The page hears that ``kinds`` changed long before the next look at them."""
    with client.websocket_connect("/ws/changes") as ws:
        ws.send_json({"watch": list(kinds)})
        assert ws.receive_json()["kinds"] == list(kinds)
        yield
        began, heard = time.monotonic(), set()
        while heard != set(kinds):
            heard |= set(_read_until(ws, "changed")[-1]["kinds"])
        assert time.monotonic() - began < changes.BEAT_SECONDS / 2


@contextmanager
def _open_sessions_page(client):
    """Yields ``shows``: told of a change, the page reads its open sessions and finds
    ``is_so`` in them, long before the next look at them."""
    with client.websocket_connect("/ws/changes") as ws:
        ws.send_json({"watch": ["open_sessions"]})
        assert ws.receive_json()["type"] == "watching"

        def shows(is_so):
            began, found = time.monotonic(), False
            while not found:
                _read_until(ws, "changed")
                assert time.monotonic() - began < changes.BEAT_SECONDS / 2
                found = is_so()

        yield shows


async def _asked_for(app, path, on_piece):
    """What a caller got from ``path`` who leaves when ``on_piece`` returns True."""
    got, left = [], asyncio.Event()
    asked = [{"type": "http.request", "body": b"", "more_body": False}]

    async def receive():
        if asked:
            return asked.pop()
        await left.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        got.append(message)
        if message.get("body") and await on_piece():
            left.set()

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "scheme": "http",
        "method": "GET",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"testserver")],
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
    }
    await asyncio.wait_for(app(scope, receive, send), 30)
    return got


async def _leaves():
    return True


async def _slow_download(app, path):
    """How far the page is while its caller takes nothing, and all the caller got."""
    seen = []

    async def number():
        _, answer = await _asked_for(app, f"{path}/made", _leaves)
        return int(answer["body"])

    async def on_piece():
        while len(seen) < 2 or seen[-1] != seen[-2]:
            await asyncio.sleep(0.2)
            seen.append(await number())
        return False

    _, *pieces = await _asked_for(app, path, on_piece)
    return seen[-1], sum(len(piece["body"]) for piece in pieces)


def _breaks(history):
    """What was asked for in each turn that is marked as cut off, in the log's order."""
    asked, found = "", []
    for event in history["events"]:
        if event["type"] == "user_input":
            asked = event["content"]
        elif event.get("kind") == "cut_off":
            found.append(asked)
    return found


def _keepers(client):
    """Who keeps each of the open conversations for itself."""
    rows = client.get("/api/sessions/open").json()
    return sorted((row["kept_by"] for row in rows), key=bool)


@contextmanager
def _held_up(keeper):
    """The process of the creatures answers nothing until the end of the block."""
    process = psutil.Process(keeper.status.pid)
    process.suspend()
    try:
        _until(lambda: keeper.status.state == keeper_module.BUSY)
        yield
    finally:
        process.resume()
        _until(lambda: keeper.status.state == keeper_module.READY)


def _is_awake(keeper):
    """Whether its process goes on; one that is slow to say something counts as busy."""
    return keeper.status.state in (keeper_module.READY, keeper_module.BUSY)


def _state_of(client, gem):
    return client.get(f"/api/gems/{gem}").json().get("state")


def _waits_for(client):
    """What the server has asked of the process and has no answer to yet."""
    laboratory = deps.shared_node().laboratory
    waits = client.portal.call(laboratory.open_requests, HOST_NODE_ID)
    return {(one.body or {}).get("name") or one.type for one in waits}


def _asked_as_it_ends(client, keeper, posts):
    """The answers to the ``posts``, by the operation that each asks of the process, which
    ends before it reads them."""
    process = psutil.Process(keeper.status.pid)
    process.suspend()
    with ThreadPoolExecutor(len(posts)) as pool:
        waiting = [
            pool.submit(client.post, url, json=body) for url, body in posts.values()
        ]
        try:
            # What comes after its end is for the next process, which does it.
            _until(lambda: posts.keys() <= _waits_for(client))
        finally:
            process.kill()
        return [one.result(30) for one in waiting]


def _cut_off_in(client, keeper, late, url, body):
    """The answer when the process ends while ``late`` gets ready.

    Returns once the next process is ready.
    """
    with ThreadPoolExecutor(1) as pool:
        starts = pool.submit(client.post, url, json=body)
        _until(late.is_halfway)
        cut_pid = keeper.status.pid
        psutil.Process(cut_pid).kill()
        told = starts.result(30)
    assert told.status_code == 502, told.text
    late.let_go()
    _until(lambda: keeper.status.pid != cut_pid)
    _until(lambda: client.get("/api/node").json()["state"] == "ready")
    return told.json()


def _shows_the_start_after(frames, pid):
    """Whether a log shows the end of the process ``pid`` and a start after it."""
    texts = [one["text"] for one in frames]
    ends = [i for i, one in enumerate(texts) if _is_end_of(one, pid)]
    return bool(ends) and any("node process starts" in one for one in texts[ends[0] :])


def _is_end_of(text, pid):
    return "process ended" in text and f"pid={pid}," in text


def _members(client, session_id, names):
    """The creatures of a session by name, once they are ``names``."""
    answer = client.get(f"/api/sessions/active/{session_id}").json()
    found = {c["name"]: c["creature_id"] for c in answer.get("creatures", ())}
    return found if found.keys() == names else None


def _stopped(client):
    """What the page is told of a process that is stopped, else None."""
    told = client.get("/api/node").json()
    return told if told["state"] == "stopped" else None


class TestNodeProcessIntegration:
    def test_a_creature_that_was_getting_ready_comes_back(
        self, world, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(changes, "BEAT_SECONDS", 120.0)
        monkeypatch.setattr(changes, "SETTLE_SECONDS", 10.0)
        world("fine")
        with TestClient(create_app()) as client:

            def get(url):
                answer = client.get(url)
                assert answer.status_code == 200, answer.text
                return answer.json()

            def row_of(name):
                rows = get("/api/sessions/open")
                (row,) = [row for row in rows if row.get("runtime_id") == name]
                return row

            _until(lambda: get("/api/node")["state"] == "ready")
            keeper = deps._node.keeper
            # The first session, whose creature was still getting ready, comes back as
            # it was started: with its name, and it asks before it changes something.
            asks = client.post("/api/setup/approvals", json={"choice": "ask"})
            assert asks.status_code == 200, asks.text
            late = SlowCreature(tmp_path / "late", "late")
            body = {"config_path": str(late.folder), "name": "Later", "watched": True}
            url = "/api/sessions/active/creature"
            assert (
                _cut_off_in(client, keeper, late, url, body)["code"] == "start_cut_off"
            )
            (later,) = _until(
                lambda: [
                    one for one in get("/api/sessions/active") if one["name"] == "Later"
                ]
            )
            (one,) = get(f"/api/sessions/active/{later['session_id']}")["creatures"]
            place = f"sessions/{later['session_id']}/creatures/{one['creature_id']}"
            with client.websocket_connect(f"/ws/{place}/chat") as ws:
                ws.send_json({"type": "input", "content": "are you there?"})
                _read_until(ws, "processing_end")
            assert "are you there?" in json.dumps(get(f"/api/{place}/history"))
            modules = get(f"/api/{place}/modules")["modules"]
            assert [m["enabled"] for m in modules if m["name"] == "permgate"] == [True]
            # So does one that joins it, and is not ready when the process ends again.
            late.hold()
            url = f"/api/sessions/active/{later['session_id']}/creatures"
            body = {"config_path": str(late.folder), "name": "helper", "watched": True}
            assert _cut_off_in(client, keeper, late, url, body)["code"] == "add_cut_off"
            members = _until(
                lambda: _members(client, later["session_id"], {"Later", "helper"})
            )
            for one in members.values():
                place = f"sessions/{later['session_id']}/creatures/{one}"
                modules = get(f"/api/{place}/modules")["modules"]
                asks = [m["enabled"] for m in modules if m["name"] == "permgate"]
                assert asks == [True]
            late_row = row_of(later["session_id"])["saved_name"]

            def reason():
                rows = get("/api/sessions")["sessions"]
                return [r["stop_reason"] for r in rows if r["name"] == late_row]

            _until(lambda: reason() == [None])
            gone = client.delete(f"/api/sessions/{late_row}")
            assert gone.status_code == 200, gone.text

    def test_a_server_whose_creatures_run_beside_it(self, world, tmp_path, monkeypatch):
        monkeypatch.setattr(changes, "BEAT_SECONDS", 120.0)
        monkeypatch.setattr(changes, "SETTLE_SECONDS", 10.0)
        world(ASKS, "fine")
        with TestClient(create_app()) as client:

            def get(url):
                answer = client.get(url)
                assert answer.status_code == 200, answer.text
                return answer.json()

            def row_of(name):
                rows = get("/api/sessions/open")
                (row,) = [row for row in rows if row.get("runtime_id") == name]
                return row

            def turn_of(name):
                return row_of(name).get("turn") or {}

            # It starts with the server, before anybody asks for creatures.
            _until(lambda: get("/api/node")["state"] == "ready")
            assert get("/api/node")["separate"] is True
            keeper = deps._node.keeper
            asks = client.post("/api/setup/approvals", json={"choice": "ask"})
            assert asks.status_code == 200, asks.text
            # More processes than the server keeps logs of.
            for _ in range(2):
                assert client.post("/api/node/restart").status_code == 200
                _until(lambda: get("/api/node")["state"] == "ready")
            first_pid = keeper.status.pid
            first_ended = _ended(first_pid)
            assert not first_ended()

            # A session is started, talked to and watched like any other.
            lists = ("open_sessions", "active_sessions", "runtime_graph")
            with _heard_at_once(client, *lists):
                made = client.post(
                    "/api/sessions/active/creature",
                    json={"config_path": str(tmp_path / "alice"), "pwd": str(tmp_path)},
                )
            assert made.status_code == 200, made.text
            sid = made.json()["session_id"]
            cid = made.json()["creatures"][0]["creature_id"]
            creature = f"/api/sessions/{sid}/creatures/{cid}"
            chat = f"/ws/sessions/{sid}/creatures/{cid}/chat?groups=1"
            with (
                client.websocket_connect(f"/ws/sessions/{sid}/events") as events,
                client.websocket_connect(chat) as ws,
            ):
                assert events.receive_json()["type"] == "subscribed"
                ws.send_json({"type": "input", "content": "hello"})
                said = [f.get("content") for f in _read_until(ws, "idle")]
                assert "fine" in "".join(text for text in said if text)
                seen = events.receive_json()
                assert seen["key"].startswith("alice:e")

                # What a script says through the API is shown in an open chat as well.
                sent = client.post(f"{creature}/chat", json={"message": "by a script"})
                assert sent.status_code == 200, sent.text
                heard = _read_until(ws, "processing_end")
                assert "by a script" in [f.get("content") for f in heard]

                # The lists show where a turn stands: at work, with a question, ended.
                with _open_sessions_page(client) as shows:
                    ws.send_json({"type": "input", "content": "which colour?"})
                    shows(lambda: turn_of(sid)["state"] == "running")
                    shows(lambda: turn_of(sid)["state"] == "waiting")
                    (asked,) = row_of(sid)["asks"]
                    assert "Red or blue?" in asked["text"]
                    reply = {"type": "ui_reply", "event_id": asked["id"]}
                    reply |= {"action_id": "submit", "values": {"text": "Blue"}}
                    ws.send_json(reply)
                    shows(lambda: turn_of(sid)["state"] == "completed")
            assert "You help." in get(f"{creature}/system-prompt")["text"]
            assert get("/api/sessions/active")[0]["session_id"] == sid
            url = f"/api/sessions/active/terrariums/{sid}/rename"
            with _open_sessions_page(client) as shows:
                assert client.post(url, json={"name": "Walk"}).status_code == 200
                shows(lambda: row_of(sid)["title"] == "Walk")
            assert get("/api/sessions/active")[0]["name"] == "Walk"
            # The process of the creatures writes the list of saved sessions too.
            assert get("/api/sessions")["sessions"][0]["title"] == "Walk"
            title = f"/api/sessions/{row_of(sid)['saved_name']}/title"
            with _open_sessions_page(client) as shows:
                assert client.put(title, json={"title": "Stroll"}).status_code == 200
                shows(lambda: row_of(sid)["title"] == "Stroll")
            assert get("/api/sessions")["sessions"][0]["title"] == "Stroll"
            assert client.put(title, json={"title": "Walk"}).status_code == 200

            # A channel there gets another name, which nothing else has.
            channels = f"/api/sessions/topology/{sid}/channels"
            for name in ("quay", "pier"):
                assert client.post(channels, json={"name": name}).status_code == 200
            named = f"{channels}/quay/rename"
            taken = client.post(named, json={"name": "pier"})
            assert (taken.status_code, taken.json()["code"]) == (409, "name_taken")
            assert client.post(named, json={"name": "hall"}).json() == {"name": "hall"}
            before = {one["name"]: one["former_names"] for one in get(channels)}
            assert before == {"pier": [], "hall": ["quay"]}
            for name in before:
                assert client.delete(f"{channels}/{name}").status_code == 200

            # The list of saved sessions does not take it for one that was cut off.
            (saved_row,) = get("/api/sessions")["sessions"]
            assert saved_row["stop_reason"] is None

            # A package finds the creatures there; a page that uses the engine runs there.
            seen = get("/api/ext/look/look")
            assert seen == {"pid": first_pid, "names": ["alice"]}
            # So does a page of 2.2 that takes the engine out of the service.
            assert get("/api/ext/older/look") == seen
            old = "/api/ext/old"
            assert get(f"{old}/look") == {**seen, "user": None}
            sent = client.post(
                f"{old}/send/a b?more=%C3%A9",
                headers={"X-Own": "mine"},
                files={"file": b"y" * 200_000},
            )
            assert sent.status_code == 201
            assert sent.json() == [first_pid, "a b", "\xe9", "mine", 200_000, "old"]
            assert get(f"{old}/large") == "x" * 300_000
            missing = client.get(f"{old}/missing")
            assert missing.status_code == 404
            for asked, words in (
                ("nowhere", "Agent path not found: nowhere"),
                ("@absent/creatures/x", "kt install @absent"),
            ):
                body = {"config_path": asked}
                refused = client.post("/api/sessions/active/creature", json=body)
                assert refused.status_code == 400, refused.text
                assert words in refused.json()["detail"]
            assert missing.json() == {"detail": "no such bot"}
            with client.websocket_connect(f"{old}/talk", subprotocols=["a"]) as ws:
                assert ws.accepted_subprotocol == "a"
                ws.send_text("hi")
                assert ws.receive_json() == ["hi", 1]
                assert ws.receive_bytes() == b"hi"
                with pytest.raises(WebSocketDisconnect) as closed:
                    ws.receive_text()
                assert closed.value.code == 4001
            # A stream without an end goes on until its caller leaves.
            first, *pieces = client.portal.call(
                _asked_for, client.app, f"{old}/endless", _leaves
            )
            assert (b"x-kind", b"endless") in first["headers"]
            assert pieces[0]["body"].startswith(b"still here")
            # One that is taken slowly is made as slowly, and arrives whole.
            made, size = client.portal.call(_slow_download, client.app, f"{old}/heavy")
            assert made < 100 and size == 400 * 65536
            before = client.app.state.auth_config
            client.app.state.auth_config = AuthConfig(admin_token="ADMIN")
            for token, status in (("ADMIN", 200), ("given", 401), ("", 401)):
                answer = client.get(f"{old}/settings", headers={"X-Admin-Token": token})
                assert answer.status_code == status, answer.text
            client.app.state.auth_config = before

            # A Gem lives there too.
            made = client.post("/api/gems", json={"name": "Ruby"})
            assert made.status_code == 200, made.text
            _until(lambda: get("/api/gems/ruby/diary")["entries"])
            assert get("/api/gems/options")["everywhere"] is True
            _until(lambda: _keepers(client) == [None, {"kind": "gem", "id": "ruby"}])

            # What else only a node can tell or do.
            assert get("/api/metrics/snapshot")
            assert get("/api/symbionts")["symbionts"] == []
            assert (
                client.put("/api/settings/spawn", json={"first": 3}).json()["first"]
                == 3
            )
            rows = get("/api/sessions/restore-state")["rows"]
            assert isinstance(rows, list)
            saved = row_of(sid)["saved_name"]
            assert client.delete(f"/api/sessions/active/{sid}").status_code == 200
            assert sid not in [one["session_id"] for one in get("/api/sessions/active")]
            again = client.post(f"/api/sessions/{saved}/resume", json={})
            assert again.status_code == 200, again.text
            sid = _until(
                lambda: next(
                    (
                        one["session_id"]
                        for one in get("/api/sessions/active")
                        if one["name"] == "Walk"
                    ),
                    None,
                )
            )
            (one,) = get(f"/api/sessions/active/{sid}")["creatures"]
            creature = f"/api/sessions/{sid}/creatures/{one['creature_id']}"
            chat = f"/ws/sessions/{sid}/creatures/{one['creature_id']}/chat"
            assert "session_id" in get("/api/setup/tutorial")

            # The process ends in the middle of an answer.
            world(SLOW)
            told = []
            news = NodeNews(lambda what, *_: told.append(what))

            def look():
                client.portal.call(news.look, deps.live_nodes(client.app.state))

            with ExitStack() as pages:
                graph_page = pages.enter_context(
                    client.websocket_connect("/ws/runtime/graph")
                )
                with _heard_at_once(client, "node"):
                    assert client.post("/api/node/restart").status_code == 200
                    _until(lambda: get("/api/node")["state"] == "ready")
                assert keeper.status.pid != first_pid and first_ended()
                assert get("/api/node")["crashes"] == 0
                _until(lambda: turn_of(sid).get("state") is not None)
                # What came back is no longer listed as stopped with the server.
                _until(
                    lambda: {r["stop_reason"] for r in get("/api/sessions")["sessions"]}
                    == {None}
                )
                at_work = partial(
                    client.portal.call, sessions_at_work, client.app.state
                )
                _until(lambda: not at_work())
                with client.websocket_connect(chat) as ws:
                    ws.send_json({"type": "input", "content": "a long story"})
                    for _ in range(3):
                        _read_until(ws, "text")
                    # An open graph page hears the process that came in its place.
                    began = _read_until(graph_page, "creature_turn")[-1]["payload"]
                    assert (
                        began["is_processing"] and began["turn"]["state"] == "running"
                    )
                    pages.close()
                    assert at_work()
                    world("back again")
                    look()
                    crashed = keeper.status.pid
                    psutil.Process(keeper.status.pid).kill()
                    with pytest.raises(WebSocketDisconnect) as closed:
                        while True:
                            ws.receive_json()
            assert closed.value.code == 1012
            # The page still has its list, and the history as soon as it is back.
            assert sid in [row["session_id"] for row in get("/api/sessions/active")]
            # Nobody is shown at work by what the ended process said last.
            _until(lambda: get("/api/node")["crashes"] == 1)
            _until(lambda: get("/api/node")["state"] == "ready")
            # The terminal of the server says so, though it did not look meanwhile.
            look()
            assert told == ["restarting", "answers"]
            (rests,) = get(f"/api/sessions/active/{sid}")["creatures"]
            assert not rests["is_processing"], rests["turn"]
            history = get(f"{creature}/history?paged=true&limit=100")
            assert "a long story" in json.dumps(history)
            _until(lambda: turn_of(sid).get("cut_off"))
            time.sleep(1)
            assert turn_of(sid)["cut_off"] and get("/api/node")["crashes"] == 1
            # One log shows the server and what the processes wrote, the ended ones too.
            with client.websocket_connect("/ws/logs") as ws:
                frames, shown = [], set()
                while len(shown) < 4 or not _shows_the_start_after(frames, crashed):
                    frame = ws.receive_json()
                    if frame["type"] == "line":
                        frames.append(frame)
                    else:
                        shown.add(frame["path"])
            pids = [
                int(LOG_NAME.fullmatch(path.name)["pid"]) for path in keeper.log_paths
            ]
            assert pids == [first_pid, crashed, keeper.status.pid]
            # Each process has one file; Windows gives the id of an ended one again.
            folder = keeper.log_paths[0].parent
            for path in (one for pid in pids for one in folder.glob(f"*_pid{pid}_*")):
                said = path.read_text(encoding="utf-8")
                assert said.count("node process starts") == 1, path.name
            ended = [
                i for i, one in enumerate(frames) if "process ended" in one["text"]
            ]
            starts = [
                i
                for i, one in enumerate(frames)
                if "node process starts" in one["text"]
            ]
            # The page shows only the last lines of a file, its start may stand before them.
            written = keeper.log_paths[1].read_text(encoding="utf-8").splitlines()
            (start,) = (one for one in written if "node process starts" in one)
            assert "why=again" in start
            before = [one["text"] for one in frames[: starts[-1]] if one["text"]]
            assert any(written[-1].endswith(one) for one in before)
            assert frames[ended[-1]]["source"] == "server"
            assert (
                ended[-1] < starts[-1] and frames[starts[-1]]["source"] == "creatures"
            )
            # The place where it broke off is marked in the conversation.
            _until(lambda: _breaks(get(f"{creature}/history")) == ["a long story"])
            # It goes on when the user says so, and not before; until then it is one of
            # the things to decide, one for the restart.
            (row,) = [r for r in get("/api/sessions/open") if r["runtime_id"] == sid]
            (cut,), waits = row["cut_off"], row["to_decide"]
            assert cut["creatures"] == [row["turn"]["creature"]] and waits == 1
            assert cut["crashed"]
            go_on = f"/api/sessions/{sid}/go-on"
            assert client.post(go_on, json={"id": "cut_off:other"}).json() == {
                "going": []
            }
            assert client.post(go_on, json={"id": cut["id"]}).json() == {
                "going": cut["creatures"]
            }
            _until(lambda: "back again" in json.dumps(get(f"{creature}/history")))
            _until(lambda: not turn_of(sid).get("cut_off"))
            assert client.post(f"{creature}/go-on").json() == {"going": False}
            (row,) = [r for r in get("/api/sessions/open") if r["runtime_id"] == sid]
            assert (row["cut_off"], row["to_decide"]) == ([], 0)
            # While one step holds it up, all that is saved can be read.
            made = client.post(
                f"/api/sessions/{sid}/drives",
                json={"kind": "goal", "title": "Tides", "spec": {"objective": "x"}},
            )
            assert made.status_code == 200, made.text
            # What only the process knows is what it said last.
            assert "settings" in get(f"{creature}/asking") and get("/api/gems")
            readings = [
                f"{creature}/history",
                f"/api/sessions/{sid}/history/{one['name']}",
            ]
            older = [get(f"{url}?limit=2")["history_page"] for url in readings]
            with _held_up(keeper):
                # Who reads the conversation goes on in it, and need not begin anew.
                for url, page in zip(readings, older, strict=True):
                    whose = {"history_id": page["history_id"], "stream": "events"}
                    asked = {**whose, "before": page["before"], "limit": 2}
                    more = client.get(url, params=asked).json()
                    assert more["events"], more["history_page"]
                    assert not more["history_page"]["reset_required"]
                    record = client.get(
                        f"{url}/detail", params={**whose, "ref": page["before"]}
                    )
                    assert record.status_code == 200, record.text
                saved_words = {
                    f"{creature}/history": "back again",
                    f"/api/sessions/{sid}/history/{one['name']}": "back again",
                    f"/api/sessions/{sid}/search?q=again&mode=fts": "back again",
                    f"/api/sessions/{sid}/summary?only=subagents": "left",
                    f"/api/sessions/{sid}/drives": "Tides",
                    f"{creature}/memory": "notes",
                    f"{creature}/asking": "settings",
                    "/api/gems": "ruby",
                }
                began = time.monotonic()
                for url, words in saved_words.items():
                    answer = client.get(url)
                    assert answer.status_code == 200, (url, answer.text)
                    assert words in answer.text, (url, answer.text[:300])
                # The chat opens at once, and not when the process may be there again.
                with client.websocket_connect(chat):
                    assert time.monotonic() - began < 10
            # What was asked for as the process ended is told in words, not as a failure.
            bob = {"config_path": str(tmp_path / "bob")}
            asked = {
                "sessions.start_creature": (
                    "/api/sessions/active/creature",
                    {**bob, "pwd": str(tmp_path)},
                ),
                "sessions.add_creature": (
                    f"/api/sessions/active/{sid}/creatures",
                    {**bob, "name": "bob"},
                ),
                "interrupt": (f"{creature}/interrupt", {}),
            }
            answers = _asked_as_it_ends(client, keeper, asked)
            told = [answer.json() for answer in answers]
            assert [answer.status_code for answer in answers] == [502] * 3, told
            codes = ["start_cut_off", "add_cut_off", "machine_lost"]
            assert [one["code"] for one in told] == codes
            for one in told:
                assert one["machine"] == "_host"
                assert "starts" in one["detail"] and "again by itself" in one["detail"]
                assert "_host" not in one["detail"]
            _until(lambda: get("/api/node")["state"] == "ready")
            # What was typed behind a running turn comes back with the process, once.
            world(SLOW)
            assert client.post("/api/node/restart").status_code == 200
            _until(lambda: turn_of(sid).get("state") not in (None, "running"))
            with client.websocket_connect(chat) as ws:
                ws.send_json({"type": "input", "content": "another story"})
                _read_until(ws, "text")
                ws.send_json({"type": "input", "content": "and then", "event_id": "p7"})
                _read_until(ws, "input_queued")
                world("the end")
                psutil.Process(keeper.status.pid).kill()
                with pytest.raises(WebSocketDisconnect):
                    while True:
                        ws.receive_json()
            _until(lambda: "the end" in json.dumps(get(f"{creature}/history")))
            _until(lambda: turn_of(sid).get("state") not in (None, "running"))
            events = get(f"{creature}/history")["events"]
            kinds = [e["type"] for e in events if e.get("pending_id") == "p7"]
            assert kinds.count("user_input") == 1 and "user_input_injected" not in kinds
            told = ["a long story", "another story"]
            assert _breaks({"events": events}) == told
            _until(lambda: [g["id"] for g in get("/api/gems")] == ["ruby"])
            # The server ends with one more message behind a running turn.
            world(SLOW)
            assert client.post("/api/node/restart").status_code == 200
            _until(lambda: turn_of(sid).get("state") not in (None, "running"))
            with client.websocket_connect(chat) as ws:
                ws.send_json({"type": "input", "content": "the last story"})
                _read_until(ws, "text")
                ws.send_json({"type": "input", "content": "p.s.", "event_id": "p8"})
                _read_until(ws, "input_queued")
            last_ended = _ended(keeper.status.pid)
            world("your p.s. came")
        _until(last_ended)

        # The server comes back. The user opens the session, and sends the message.
        file = tmp_path / "sessions" / f"{saved}.kohakutr"
        assert live_sessions().remove(file)
        deps.set_service(None)
        with TestClient(create_app()) as client:
            _until(lambda: client.get("/api/node").json()["state"] == "ready")
            opened = client.post(f"/api/sessions/{saved}/resume", json={})
            assert opened.status_code == 200, opened.text
            sid = opened.json()["instance_id"]
            (one,) = client.get(f"/api/sessions/active/{sid}").json()["creatures"]
            creature = f"/api/sessions/{sid}/creatures/{one['creature_id']}"
            chat = f"/ws/sessions/{sid}/creatures/{one['creature_id']}/chat"
            with client.websocket_connect(chat) as ws:
                info = _read_until(ws, "activity")[-1]
                (unsent,) = info["waiting"]
                assert unsent["unsent"] and unsent["preview"] == "p.s."
                history = client.get(f"{creature}/history").json()
                assert "p.s." not in json.dumps(history["events"])
                ws.send_json({"type": "input_send", "event_id": "p8"})
                assert _read_until(ws, "user_input")[-1]["event_id"] == "p8"
                _read_until(ws, "processing_end")
            history = json.dumps(client.get(f"{creature}/history").json())
            assert "your p.s. came" in history and "back again" in history
            _until(lambda: client.get("/api/gems").json())
            _until(lambda: _keepers(client).count(None) == 1)
            assert client.delete("/api/gems/ruby").json() == {"status": "removed"}
            _until(lambda: not any(_keepers(client)))
            # Without its last creature a session has stopped; a new process of the
            # node does not bring it back, and the user can open it again.
            members = f"/api/sessions/active/{sid}/creatures"
            gone = client.delete(f"{members}/{one['creature_id']}")
            assert gone.status_code == 200, gone.text
            assert client.post("/api/node/restart").status_code == 200
            _until(lambda: client.get("/api/node").json()["state"] == "ready")
            listed = client.get("/api/sessions", params={"refresh": "true"}).json()
            (row,) = [r for r in listed["sessions"] if r["name"] == saved]
            assert (row["status"], row["stop_reason"]) == ("paused", "user")
            assert client.get("/api/sessions/active").json() == []
            opened = client.post(f"/api/sessions/{saved}/resume", json={})
            assert opened.status_code == 200, opened.text
            # A session that runs over there ends before its files are deleted.
            assert file.exists()
            gone = client.delete(f"/api/sessions/{saved}")
            assert gone.status_code == 200, gone.text
            assert not file.exists() and not client.get("/api/sessions/active").json()

            # A recipe says there too what it connects to nothing.
            team = tmp_path / "team"
            team.mkdir()
            (team / "terrarium.yaml").write_text(
                "terrarium:\n  creatures:\n    - {name: carol, output_wiring: [bobb],"
                " base_config: ../bob}\n    - {name: bob, base_config: ../bob}\n"
            )
            made = client.post(
                "/api/sessions/active/terrariums", json={"config_path": str(team)}
            )
            assert made.status_code == 200, made.text
            url = f"/api/sessions/active/{made.json()['terrarium_id']}"
            [note] = [
                n
                for c in client.get(url).json()["creatures"]
                for n in c["config_notes"]
            ]
            assert note["of_recipe"] and "'bobb'" in note["text"]

    def test_an_accounts_process_ends_while_nobody_needs_it(
        self, world, tmp_path, monkeypatch, caplog
    ):
        # Just before the next minute: a rounded time would be in that one.
        clock = FakeClock(time.time() // 60 * 60 + 59.7)
        monkeypatch.setattr(keeper_module, "Clock", lambda: clock)
        monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
        settings = {"process": "separate", "idle_minutes": 0.015}
        (tmp_path / "config" / "node.json").write_text(json.dumps(settings), "utf-8")
        timed = tmp_path / "timed"
        timed.mkdir()
        text = CREATURE.format(name="timed")
        text += "triggers:\n  - {type: timer, options: {interval: 9999, prompt: hm}}\n"
        (timed / "config.yaml").write_text(text, encoding="utf-8")
        _reset_migration_state_for_tests()
        ensure_migrated()
        with connection() as conn:
            for name in ("ann", "ben"):
                create_user(conn, name, "secret", role="admin", bcrypt_rounds=4)
        app = create_app()
        app.state.auth_config = AuthConfig(multi_user="required", bcrypt_rounds=4)

        def node_of(client):
            return app.state.scopes.peek(client.get("/api/auth/me").json()["id"])

        looking, ask = threading.Event(), managers_module.ask_here
        held = threading.Event()

        async def ask_here(service, name, **args):
            if name != "gems.tend" or service is not hers.service:
                return await ask(service, name, **args)
            looking.set()
            while held.is_set():
                await asyncio.sleep(0.01)
            try:
                return await ask(service, name, **args)
            finally:
                looking.clear()

        monkeypatch.setattr(managers_module, "ask_here", ask_here)

        def begin(client, name, folder):
            login = {"username": name, "password": "secret"}
            assert client.post("/api/auth/login", json=login).status_code == 200
            # The page is open: a start may take longer than it may be idle here.
            with client.websocket_connect("/ws/changes"):
                made = client.post(
                    "/api/sessions/active/creature",
                    json={"config_path": str(folder), "pwd": str(tmp_path)},
                )
            assert made.status_code == 200, made.text
            sid = made.json()["session_id"]
            return sid, made.json()["creatures"][0]["creature_id"]

        with TestClient(app) as ann:
            ben = TestClient(app)
            # Both ask the server that runs in the loop of the first.
            ben.portal = ann.portal
            sid, cid = begin(ann, "ann", tmp_path / "alice")
            timed_sid, _ = begin(ben, "ben", timed)
            his_id = ben.get("/api/auth/me").json()["id"]
            hers, his = node_of(ann), node_of(ben)
            # A page that runs beside the creatures of one account sees only those.
            seen = [one.get("/api/ext/old/look").json() for one in (ann, ben)]
            assert [one["user"] for one in seen] == ["ann", "ben"]
            assert [one["names"] for one in seen] == [["alice"], ["timed"]]
            assert ann.get("/api/ext/old/settings").json() == "open"
            assert TestClient(app).get("/api/ext/old/look").status_code == 401
            everyone = ann.get("/api/ext/old/everyone")
            assert everyone.status_code == 501
            assert "ui.node" in everyone.json()["detail"]["message"]
            chat = f"/ws/sessions/{sid}/creatures/{cid}/chat"
            with ann.websocket_connect(chat) as ws:
                ws.send_json({"type": "input", "content": "hello"})
                _read_until(ws, "idle")
                pid = hers.keeper.status.pid
                ended = _ended(pid)
                # A page that is open and says nothing keeps it.
                time.sleep(2.5)
                assert hers.keeper.status.pid == pid and _is_awake(hers.keeper)
            _until(lambda: hers.keeper.status.state == "asleep")
            _until(ended)
            # It is no work, and nobody else wakes it.
            assert not ann.portal.call(sessions_at_work, app.state)
            assert hers.keeper.status.state == "asleep"
            # A creature that is to wake up by itself keeps the other one.
            assert _is_awake(his.keeper)

            # The next page finds everything, and the creature goes on.
            rows = ann.get("/api/sessions/active").json()
            assert [row["session_id"] for row in rows] == [sid]
            world("welcome back")
            with ann.websocket_connect(chat) as ws:
                ws.send_json({"type": "input", "content": "again"})
                _read_until(ws, "idle")
                # It may be asleep again soon after the page is closed.
                assert hers.keeper.status.pid not in (None, pid)
            history = ann.get(f"/api/sessions/{sid}/creatures/{cid}/history").text
            assert "hello" in history and "welcome back" in history
            assert _is_awake(his.keeper)

            # With a Gem it stays, whether the Gem works or not. The page it is made in is
            # open: making it may take longer than the short time it may be idle here.
            with ann.websocket_connect(chat):
                made = ann.post("/api/gems", json={"name": "Ruby"})
                assert made.status_code == 200
            gem = hers.keeper.status.pid
            time.sleep(2.5)
            assert hers.keeper.status.pid == gem and _is_awake(hers.keeper)

            # It ends three times in a short time, the last time in a wake of the Gem.
            assert ben.post("/api/gems", json={"name": "Opal"}).status_code == 200
            _until(lambda: ben.get("/api/gems/opal/diary").json()["entries"])
            for n in range(3):
                _until(lambda: hers.keeper.status.state == "ready")
                if n == 2:
                    world(SLOW)
                    _until(lambda: ann.post("/api/gems/ruby/wake").status_code == 200)
                    _until(lambda: _state_of(ann, "ruby") == "working")
                process = psutil.Process(hers.keeper.status.pid)
                if n == 1:
                    # It ends while its Gems are looked after.
                    process.suspend()
                    ann.portal.call(app.state.gem_keeper.look)
                    assert looking.wait(30)
                process.kill()
                _until(lambda: ann.get("/api/node").json()["crashes"] == n + 1)
            stopped = _until(lambda: _stopped(ann))
            assert stopped["next_try"] == int(clock.now() + 600)
            ended = [r.was_doing for r in caplog.records if hasattr(r, "was_doing")]
            assert len(ended) == 3 and "a wake of Ruby (Gems)" in ended[-1]
            assert not [r for r in caplog.records if r.name.endswith("managers.keeper")]
            asked = ann.get("/api/gems/ruby")
            again = time.strftime("%H:%M", time.localtime(stopped["next_try"]))
            assert asked.status_code == 503 and again in asked.json()["detail"]
            told = asked.json()
            assert (told["code"], told["time"]) == ("node_stopped", again)
            # What another account has goes on, and comes back without her process.
            world("quiet")
            (opal,) = (tmp_path / "config" / "users").glob("*/gems/opal/gem.json")

            def lives_in():
                return read_json(opal)["state"]["boot_id"]

            before = lives_in()
            assert ben.post("/api/node/restart").status_code == 200
            # Nobody asks for his Gem, and it lives again.
            _until(lambda: lives_in() != before)
            assert _stopped(ann)

            # Then KT starts it by itself, and her session and her Gem are back.
            ann.portal.call(clock.advance, 600, partial(asyncio.sleep, 0.1))
            _until(lambda: hers.keeper.status.state == "ready")
            assert ann.get("/api/node").json()["next_try"] is None
            _until(lambda: len(ann.get("/api/sessions/active").json()) == 2)
            entries = _until(lambda: ann.get("/api/gems/ruby/diary").json()["entries"])
            assert entries[0]["outcome"] == "failed"
            # One quick end more, and it waits for an hour.
            psutil.Process(hers.keeper.status.pid).kill()
            stopped = _until(lambda: _stopped(ann))
            assert stopped["next_try"] == int(clock.now() + 3600)
            # What ended it may be a session: that one can be deleted meanwhile.
            rows = ann.get("/api/sessions", params={"creature": "alice"}).json()
            (name,) = [row["name"] for row in rows["sessions"]]
            assert ann.delete(f"/api/sessions/{name}").status_code == 200
            assert ann.post("/api/node/start").json()["next_try"] is None
            _until(lambda: hers.keeper.status.state == "ready")

            # The process of an account ends with its being active, and is there again,
            # with its sessions, before anybody asks for it.
            account = f"/api/auth/users/{his_id}"
            ended = _ended(his.keeper.status.pid)
            # A look at the Gems of both, which began before, does not bring it back.
            _until(lambda: not looking.is_set())
            held.set()
            look = ann.portal.start_task_soon(app.state.gem_keeper.tend)
            assert looking.wait(30)
            assert ann.patch(account, json={"is_active": False}).status_code == 200
            _until(ended)
            held.clear()
            look.result(30)
            # Nor does the next one, which parts from them, find anything wrong.
            ann.portal.call(app.state.gem_keeper.tend)
            assert not [r for r in caplog.records if r.name.endswith("managers.keeper")]
            assert app.state.scopes.peek(his_id) is None
            assert ann.patch(account, json={"is_active": True}).status_code == 200
            back = _until(lambda: app.state.scopes.peek(his_id))
            _until(back.has_creatures)
            login = {"username": "ben", "password": "secret"}
            assert ben.post("/api/auth/login", json=login).status_code == 200
            active = lambda: ben.get("/api/sessions/active").json()
            _until(lambda: timed_sid in [row["session_id"] for row in active()])
            ben.close()
        _reset_migration_state_for_tests()

    async def test_its_creatures_work_with_other_machines(
        self, world, tmp_path, caplog
    ):
        body = f"@@config_path={tmp_path / 'bob'}\n@@machine=w1\n@@task=find the logs\n"
        folder = tmp_path / "lead"
        folder.mkdir()
        text = CREATURE.format(name="lead") + "tool_format: bracket\n"
        (folder / "config.yaml").write_text(text, encoding="utf-8")

        def tells_bob(text):
            return f"[/send_channel]\n@@channel=talk\n@@message={text}\n[send_channel/]"

        spawns = f"[/group_add_node]\n{body}[group_add_node/]"
        # It has a turn of its own when it is told that bob ended without a word.
        world(
            {"match": "send somebody", "response": spawns},
            {"match": "tell bob", "response": tells_bob("the first word")},
            "it looks",
            SLOW,
        )
        node = make_node(tmp_path / "sessions")

        async def host_of(_token):
            return await node.open()

        door = Door(WebSocketTransport(), host_of)
        await door.open("127.0.0.1", 0)
        there, worker = Terrarium(), None
        async with Wire(door) as wire:
            try:
                await node.begin()
                session = await lifecycle.start_creature(
                    node.service, config_path=str(folder), pwd=str(tmp_path)
                )
                lead = node.directory.creature(session.creatures[0]["creature_id"])
                assert lead is not None
                worker = await join(door, "w1", over=wire)
                NodeParts(there, worker)
                await wait_until(lambda: node.service.connected_nodes() == ("w1",))
                await node.service.inject_input(lead.creature_id, "send somebody")
                (child,) = await wait_until(there.list_creatures, timeout=30)
                assert child.name == "bob" and not child.is_privileged
                status = await node.service.status_snapshot()
                assert list(status["_host"]["creatures"]) == [lead.creature_id]
                assert list(status["w1"]["creatures"]) == [child.creature_id]

                await node.service.connect(
                    lead.creature_id, child.creature_id, channel="talk"
                )
                # A manager finds the team by the file of the session here.
                own = str(node.directory.path(session.session_id))
                asked_for = {"only": [own], "exchanges": 1, "limit": 100}
                (team,) = await node.managers.answer("sessions", asked_for)
                assert "bob" in str(team)

                # While that machine is away its creatures stay in the list of their team,
                # also when the process here is another one.
                wire.cut()
                await wait_until(lambda: not node.service.connected_nodes())

                async def away():
                    graphs = (await node.service.runtime_graph_snapshot())["graphs"]
                    (graph,) = [one for one in graphs if len(one["creatures"]) > 1]
                    return {
                        row["name"]: "away_since" in row for row in graph["creatures"]
                    }

                assert await away() == {"lead": False, "bob": True}

                # What it says to that one waits, also over the end of its process, and
                # goes before what it says as soon as it is back.
                shelf = MessageShelf(tmp_path / "sessions" / HOST_SHELF)

                def waiting():
                    rows = shelf.line("channel").everything()
                    return [row.message["message"]["content"] for row in rows]

                asking = node.service.inject_input(lead.creature_id, "tell bob")
                asked = asyncio.create_task(asking)
                await wait_until(lambda: waiting() == ["the first word"], timeout=30)
                # Its long answer is cut off, so it is told to go on once it is back,
                # which is before the next session is.
                await lifecycle.start_creature(
                    node.service, config_path=str(tmp_path / "alice"), pwd=str(tmp_path)
                )
                directly = (
                    "[/group_send]\n@@to=bob\n@@message=a word to you\n[group_send/]"
                )
                world(f"{tells_bob('the second word')}\n{directly}", "told")
                await node.keeper.restart()
                await asyncio.wait({asked})
                await node.keeper.ready()
                assert await away() == {"lead": False, "bob": True}
                both = ["the first word", "the second word"]
                await wait_until(lambda: waiting() == both, timeout=30)
                shelf.close()
                wire.repair()
                await wait_until(lambda: both[1] in read_by(child), timeout=30)
                heard = read_by(there.get_creature(child.creature_id))
                assert [heard.count(text) for text in both] == [1, 1]
                assert heard.find(both[0]) < heard.find(both[1])
                await wait_until(lambda: "a word to you" in read_by(child), timeout=30)
            finally:
                if worker is not None:
                    await worker.stop()
                await door.close()
                await node.stop()
                await there.shutdown()
        assert node.keeper._process is None
        mirrored = [r for r in caplog.records if r.name.endswith("mirror.writer")]
        assert not [r for r in mirrored if r.levelname == "ERROR"]
