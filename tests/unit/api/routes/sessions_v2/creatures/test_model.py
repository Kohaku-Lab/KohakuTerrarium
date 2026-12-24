"""A model that a creature may not use is refused, and it keeps its own."""

import httpx
from fastapi import FastAPI

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2.creatures import model as model_mod
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import (
    LocalTerrariumService,
)
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    install_harness_package,
    kt_home,  # noqa: F401
)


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
