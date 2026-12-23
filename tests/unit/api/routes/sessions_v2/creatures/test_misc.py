"""Unit tests for the smaller sessions_v2 creature routes
(model / command / memory)."""

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2.creatures import command as cmd_mod
from kohakuterrarium.api.routes.sessions_v2.creatures import ctl as ctl_mod
from kohakuterrarium.api.routes.sessions_v2.creatures import model as model_mod
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import (
    CreatureInfo,
    LocalTerrariumService,
)
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    install_harness_package,
    kt_home,  # noqa: F401
)


def _info(cid="cid-1", name="alice") -> CreatureInfo:
    return CreatureInfo(
        creature_id=cid,
        name=name,
        graph_id="sess",
        is_running=True,
        is_privileged=False,
        parent_creature_id=None,
        listen_channels=(),
        send_channels=(),
    )


class _FakeService:
    def __init__(
        self,
        *,
        creatures=None,
        switch_raises=None,
        execute_raises=None,
        switch_returns="claude",
        execute_returns=None,
    ):
        self._creatures = creatures or [_info()]
        self._switch_raises = switch_raises
        self._execute_raises = execute_raises
        self._switch_returns = switch_returns
        self._execute_returns = execute_returns or {"output": "ok"}

    async def list_creatures(self):
        return tuple(self._creatures)

    async def switch_model(self, cid, model):
        if self._switch_raises is not None:
            raise self._switch_raises
        return self._switch_returns

    async def start_creature(self, cid):
        if self._switch_raises is not None:
            raise self._switch_raises
        self.lifecycle_calls = getattr(self, "lifecycle_calls", []) + [("start", cid)]

    async def stop_creature(self, cid):
        if self._switch_raises is not None:
            raise self._switch_raises
        self.lifecycle_calls = getattr(self, "lifecycle_calls", []) + [("stop", cid)]

    async def execute_command(
        self,
        cid,
        command,
        args,
        *,
        principal="user:local",
        is_operator=False,
        folders=None,
        language="en",
    ):
        if self._execute_raises is not None:
            raise self._execute_raises
        self.language = language
        return self._execute_returns


def _client(router, service):
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: service
    app.include_router(router)
    return TestClient(app)


# ── switch_model ───────────────────────────────────────────────


class TestSwitchModelRoute:
    def test_success(self):
        svc = _FakeService(switch_returns="claude-opus")
        client = _client(model_mod.router, svc)
        resp = client.post("/sess/creatures/alice/model", json={"model": "claude-opus"})
        assert resp.status_code == 200
        assert resp.json() == {"status": "switched", "model": "claude-opus"}

    def test_unknown_creature(self):
        svc = _FakeService(creatures=[])
        client = _client(model_mod.router, svc)
        resp = client.post("/sess/creatures/ghost/model", json={"model": "x"})
        assert resp.status_code == 404

    def test_value_error(self):
        svc = _FakeService(switch_raises=ValueError("bad model"))
        client = _client(model_mod.router, svc)
        resp = client.post("/sess/creatures/alice/model", json={"model": "x"})
        assert resp.status_code == 400

    def test_key_error_returns_404(self):
        svc = _FakeService(switch_raises=KeyError("not found"))
        client = _client(model_mod.router, svc)
        resp = client.post("/sess/creatures/alice/model", json={"model": "x"})
        assert resp.status_code == 404


class TestSwitchModelFlagRefusals:
    """Backend selection flags refuse switches through the real service as 400."""

    async def test_flags_refuse_with_400_and_keep_the_model(self, kt_home, tmp_path):
        install_harness_package(kt_home, exclusive_models=True, locked_creature=True)
        install_backend_package(
            kt_home,
            "p",
            [echo_backend()],
            presets=[{"name": "e", "provider": "echo", "model": "m"}],
        )

        def cfg(name: str, **kw) -> AgentConfig:
            return AgentConfig(
                name=name,
                agent_path=tmp_path,
                input=InputConfig(type="none"),
                output=OutputConfig(type="none"),
                **kw,
            )

        async with Terrarium(pwd=str(tmp_path)) as engine:
            plain = await engine.add_creature(
                cfg("plain"), creature_id="plain", llm=ScriptedLLM(["x"])
            )
            ext = await engine.add_creature(
                cfg("ext", llm_profile="fakeh/h-1"),
                creature_id="ext",
                graph=plain.graph_id,
            )
            app = FastAPI()
            service = LocalTerrariumService(engine)
            app.dependency_overrides[get_service] = lambda: service
            app.include_router(model_mod.router)
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://t"
            ) as client:
                gid = plain.graph_id
                resp = await client.post(
                    f"/{gid}/creatures/plain/model", json={"model": "fakeh/h-1"}
                )
                assert resp.status_code == 400
                assert "can only be used by" in resp.json()["detail"]
                assert isinstance(plain.agent.llm, ScriptedLLM)

                resp = await client.post(
                    f"/{gid}/creatures/ext/model", json={"model": "echo/e"}
                )
                assert resp.status_code == 400
                assert "can only use models of backend 'fakeh'" in (
                    resp.json()["detail"]
                )
                assert ext.agent.llm_identifier() == "fakeh/h-1"

                resp = await client.post(
                    f"/{gid}/creatures/ext/model", json={"model": "fakeh/h-2"}
                )
                assert resp.status_code == 200
                assert ext.agent.llm_identifier() == "fakeh/h-2"


# ── start / stop creature ──────────────────────────────────────


class TestStartStopRoutes:
    def test_start_resolves_name_to_id(self):
        svc = _FakeService()
        client = _client(ctl_mod.router, svc)
        resp = client.post("/sess/creatures/alice/start")
        assert resp.status_code == 200
        assert resp.json() == {"status": "started", "creature_id": "cid-1"}
        assert svc.lifecycle_calls == [("start", "cid-1")]

    def test_stop_resolves_name_to_id(self):
        svc = _FakeService()
        client = _client(ctl_mod.router, svc)
        resp = client.post("/sess/creatures/cid-1/stop")
        assert resp.status_code == 200
        stopped = {"status": "stopped", "creature_id": "cid-1", "waiting": []}
        assert resp.json() == stopped
        assert svc.lifecycle_calls == [("stop", "cid-1")]

    def test_unknown_creature_is_404(self):
        svc = _FakeService(creatures=[])
        client = _client(ctl_mod.router, svc)
        assert client.post("/sess/creatures/ghost/start").status_code == 404
        assert client.post("/sess/creatures/ghost/stop").status_code == 404

    def test_key_error_from_service_is_404(self):
        svc = _FakeService(switch_raises=KeyError("gone"))
        client = _client(ctl_mod.router, svc)
        assert client.post("/sess/creatures/alice/stop").status_code == 404


# ── execute_command ────────────────────────────────────────────


class TestExecuteCommandRoute:
    def test_success(self):
        svc = _FakeService(execute_returns={"output": "status: ok"})
        client = _client(cmd_mod.router, svc)
        resp = client.post(
            "/sess/creatures/alice/command",
            json={"command": "status", "args": ""},
        )
        assert resp.status_code == 200
        assert resp.json() == {"output": "status: ok"}
        assert svc.language == "en"

    def test_the_answer_is_asked_for_in_the_language_of_the_page(self):
        svc = _FakeService()
        client = _client(cmd_mod.router, svc)
        client.post(
            "/sess/creatures/alice/command",
            json={"command": "status", "language": "zh-TW"},
        )
        assert svc.language == "zh-TW"

    def test_unknown_creature(self):
        svc = _FakeService(creatures=[])
        client = _client(cmd_mod.router, svc)
        resp = client.post(
            "/sess/creatures/ghost/command",
            json={"command": "status"},
        )
        assert resp.status_code == 404

    def test_value_error(self):
        svc = _FakeService(execute_raises=ValueError("Unknown command"))
        client = _client(cmd_mod.router, svc)
        resp = client.post(
            "/sess/creatures/alice/command",
            json={"command": "garbage"},
        )
        assert resp.status_code == 400

    def test_key_error_returns_404(self):
        svc = _FakeService(execute_raises=KeyError("not found"))
        client = _client(cmd_mod.router, svc)
        resp = client.post(
            "/sess/creatures/alice/command",
            json={"command": "x"},
        )
        assert resp.status_code == 404
