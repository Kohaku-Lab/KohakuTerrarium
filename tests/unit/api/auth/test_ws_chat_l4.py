"""Pin: the chat WebSocket serves each user from their own engine.

Under multi-user isolation a user's sessions live in that user's pooled engine,
so a chat socket that resolved the process-wide service could never find them,
and an anonymous socket in ``required`` mode must not open at all.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    connection,
    ensure_migrated,
    _reset_migration_state_for_tests,
)
from kohakuterrarium.api.auth.engine_pool import EnginePool
from kohakuterrarium.api.auth.routes import router as auth_router
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.auth.users import create_user
from kohakuterrarium.api.routes.sessions_v2.creatures import command as command_mod
from kohakuterrarium.api.ws import io as io_mod
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    UserCommandResult,
)
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM

_ROUNDS = 4
CHAT_URL = "/ws/sessions/graph_1/creatures/alice/chat"


@pytest.fixture
def app(tmp_path, monkeypatch) -> FastAPI:
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    _reset_migration_state_for_tests()
    ensure_migrated()
    set_service(None)

    app = FastAPI()
    app.state.engine_pool = EnginePool(max_active=4)
    app.state.auth_config = AuthConfig(multi_user="required", bcrypt_rounds=_ROUNDS)
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(io_mod.router)
    yield app
    set_service(None)
    _reset_migration_state_for_tests()


@pytest.fixture
def attached(monkeypatch):
    """Record the service the chat socket hands to ``attach_io``."""
    seen: list = []

    async def fake_attach(websocket, service, session_id, creature_id, *, authority):
        seen.append(service)
        await websocket.send_json({"type": "attached"})
        await websocket.close()

    monkeypatch.setattr(io_mod, "attach_io", fake_attach)
    return seen


def _login(client, name):
    r = client.post("/api/auth/login", json={"username": name, "password": "x"})
    assert r.status_code == 200


class TestChatSocketUnderMultiUser:
    def test_anonymous_socket_is_rejected_in_required_mode(self, app, attached):
        with TestClient(app) as client:
            with pytest.raises(WebSocketDisconnect):
                with client.websocket_connect(CHAT_URL):
                    pass
        assert attached == []

    def test_each_user_is_served_from_their_own_engine(self, app, attached):
        with connection() as conn:
            create_user(conn, "alice", "x", bcrypt_rounds=_ROUNDS)
            create_user(conn, "bob", "x", bcrypt_rounds=_ROUNDS)
        engines = {}
        for name in ("alice", "bob"):
            with TestClient(app) as client:
                _login(client, name)
                with client.websocket_connect(CHAT_URL) as ws:
                    assert ws.receive_json() == {"type": "attached"}
            engines[name] = attached[-1]._engine

        assert engines["alice"] is not engines["bob"]
        pool = app.state.engine_pool
        live = set(pool.live_user_ids())
        assert len(live) == 2 and None not in live

    def test_without_user_isolation_the_shared_service_is_used(self, app, attached):
        app.state.auth_config = AuthConfig(multi_user="off")
        with TestClient(app) as client:
            with client.websocket_connect(CHAT_URL) as ws:
                assert ws.receive_json() == {"type": "attached"}
        assert len(attached) == 1
        assert app.state.engine_pool.live_user_ids() == []


class _WhoAmI(BaseUserCommand):
    name = "whoami"
    description = "Tell whose rights a command has"

    async def _execute(self, args, context):
        extra = context.extra
        rights = "operator" if extra["is_operator"] else "ordinary"
        # A command that acts on the terrarium has what it needs as well.
        assert extra["engine"].get_creature(extra["creature_id"])
        return UserCommandResult(output=f"{extra['principal']} {rights} {args}")


@pytest.mark.parametrize(
    ("mode", "role", "rights"),
    [
        ("required", "user", "ordinary"),
        ("required", "admin", "operator"),
        ("off", None, "operator"),
    ],
)
def test_a_command_has_the_same_rights_by_socket_and_by_endpoint(
    app, tmp_path, mode, role, rights
):
    app.state.auth_config = AuthConfig(multi_user=mode, bcrypt_rounds=_ROUNDS)
    app.include_router(command_mod.router, prefix="/api/sessions")
    config = AgentConfig(name="alice", system_prompt="hi", agent_path=tmp_path)
    llm = ScriptedLLM(["read"])
    with TestClient(app) as client:
        principal = "user:local"
        user_id = None
        if role:
            with connection() as conn:
                user = create_user(conn, "ann", "x", role=role, bcrypt_rounds=_ROUNDS)
            _login(client, "ann")
            user_id, principal = user.id, f"user:{user.id}"
            engine = app.state.engine_pool.get_or_create(user_id)
        else:
            engine = Terrarium()
            set_service(LocalTerrariumService(engine))

        async def add():
            creature = await engine.add_creature(config, io="none", llm=llm)
            creature.agent._extra_user_commands = {"whoami": _WhoAmI()}
            creature.agent.refresh_user_commands()
            return creature

        creature = client.portal.call(add)
        path = f"/sessions/{creature.graph_id}/creatures/{creature.creature_id}"
        body = {"command": "whoami", "args": "x"}
        answer = client.post(f"/api{path}/command", json=body)
        assert answer.json()["output"] == f"{principal} {rights} x"

        with client.websocket_connect(f"/ws{path}/chat") as ws:

            def ask(content):
                # What a frame claims about its sender counts for nothing.
                claim = {"is_operator": True, "principal": "user:root"}
                ws.send_json(
                    {"type": "input", "content": content, **claim, "authority": claim}
                )
                frames = []
                while not frames or frames[-1]["type"] != "idle":
                    frames.append(ws.receive_json())
                return frames

            for content in ("/whoami x", [{"type": "text", "text": "/whoami x"}]):
                frames = ask(content)
                shown = [f for f in frames if f["type"] == "user_input"]
                assert [f["content"] for f in shown] == ["/whoami x"]
                results = [
                    f["detail"]
                    for f in frames
                    if f.get("activity_type") == "command_result"
                ]
                assert results == [f"{principal} {rights} x"]
            assert llm.call_log == []

            # A path is no command: the model reads it.
            ask([{"type": "text", "text": "/tmp/notes.txt is empty"}])
            assert len(llm.call_log) == 1
            # The page closes; the session is still there.
            assert "goes on" in str(ask("/exit"))
        assert creature.is_running
        client.portal.call(engine.shutdown)
