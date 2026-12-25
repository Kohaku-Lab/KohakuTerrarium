"""A command has the rights of its account, by the chat socket and by the endpoint."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    connection,
    ensure_migrated,
    _reset_migration_state_for_tests,
)
from kohakuterrarium.api.auth.nodes.scopes import Scopes
from kohakuterrarium.api.auth.routes import router as auth_router
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.auth.accounts.users import create_user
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


@pytest.fixture
def app(tmp_path, monkeypatch) -> FastAPI:
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    _reset_migration_state_for_tests()
    ensure_migrated()
    set_service(None)

    app = FastAPI()
    app.state.scopes = Scopes(max_active=4)
    app.state.auth_config = AuthConfig(multi_user="required", bcrypt_rounds=_ROUNDS)
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(io_mod.router)
    yield app
    set_service(None)
    _reset_migration_state_for_tests()


def _login(client, name):
    r = client.post("/api/auth/login", json={"username": name, "password": "x"})
    assert r.status_code == 200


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
        ("required", "user", "operator"),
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
            engine = app.state.scopes.get_or_create(user_id).engine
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
                # As the reply and as everybody who watches gets it, under one id.
                assert set(results) == {f"{principal} {rights} x"}
            assert llm.call_log == []

            # A path is no command: the model reads it.
            ask([{"type": "text", "text": "/tmp/notes.txt is empty"}])
            assert len(llm.call_log) == 1
            # The page closes; the session is still there.
            assert "goes on" in str(ask("/exit"))
        assert creature.is_running
        client.portal.call(engine.shutdown)
