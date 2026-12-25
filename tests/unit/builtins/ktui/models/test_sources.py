"""Where the model picker reads and saves: this machine, or the server of a session."""

import json

import httpx
import pytest

from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import load_presets, save_backend
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.terminal.ktui.models.sources import (
    LocalModels,
    PresetsChanged,
    ServerModels,
    source_for,
)
from kohakuterrarium.terminal.ktui.remote.proxies import RemoteAgent
from kohakuterrarium.terminal.ktui.remote.session import RemoteError, RemoteSession

NEW = {
    "provider": "acme",
    "name": "m",
    "model": "m",
    "create_only": True,
    "catalog_model_id": "m",
}


def _acme(name: str = "acme", key: str = "k", host: str = "x") -> None:
    url = f"http://{host}/v1"
    save_backend(LLMBackend(name=name, backend_type="openai", base_url=url))
    if key:
        save_api_key(name, key)


class TestLocal:
    async def test_only_providers_that_can_be_used_are_asked(self):
        _acme()
        _acme("near", key="", host="localhost:11434")
        _acme("keyless", key="", host="models.example.com")
        names = [b["name"] for b in await LocalModels().providers()]
        assert {"acme", "near"} <= set(names) and "keyless" not in names

    async def test_saving_twice_asks_for_a_new_choice(self):
        _acme()
        source = source_for(object())
        assert isinstance(source, LocalModels)
        await source.save(NEW)
        assert load_presets()[("acme", "m")].model == "m"
        with pytest.raises(PresetsChanged):
            await source.save(NEW)


def _server(info: dict, answer) -> tuple[RemoteAgent, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer(request)

    session = RemoteSession("http://server", "s1", token="")
    session.http = httpx.AsyncClient(
        base_url="http://server", transport=httpx.MockTransport(handle)
    )
    return RemoteAgent(session, {"creature_id": "c1", "name": "c", **info}), seen


class TestServer:
    async def test_lists_come_from_the_server_as_far_as_the_creature_may_use_them(self):
        rows = [
            {"name": "a", "backend_type": "openai", "exclusive_to": None},
            {"name": "b", "backend_type": "special", "exclusive_to": "other"},
        ]
        backends = [{**r, "model_discovery": True, "available": True} for r in rows]
        backends.append({**backends[0], "name": "off", "available": False})

        def answer(request):
            if request.url.path == "/api/settings/models":
                return httpx.Response(200, json=rows)
            return httpx.Response(200, json={"backends": backends})

        agent, _ = _server({"creature_class": "mine"}, answer)
        source = source_for(agent)
        assert isinstance(source, ServerModels)
        assert [r["name"] for r in await source.presets()] == ["a"]
        assert [r["name"] for r in await source.providers()] == ["a"]
        agent.update({"creature_class": "other", "locked_backend": "special"})
        assert [r["name"] for r in await source.presets()] == ["b"]

    async def test_a_list_is_asked_for_as_the_web_does(self):
        agent, seen = _server({}, lambda r: httpx.Response(200, json={"models": []}))
        await source_for(agent).offered("acme", revalidate=True, refresh=False)
        (request,) = seen
        assert request.method == "POST"
        assert str(request.url).endswith("/backends/acme/models?revalidate=true")

    async def test_a_conflict_and_a_refusal_are_told_apart(self):
        answers = [
            httpx.Response(409, json={"detail": "exists"}),
            httpx.Response(401, json={"detail": {"message": "admin token required"}}),
        ]
        agent, _ = _server({}, lambda r: answers.pop(0))
        source = source_for(agent)
        with pytest.raises(PresetsChanged):
            await source.save(NEW)
        with pytest.raises(RemoteError) as refused:
            await source.save(NEW)
        assert refused.value.detail == "admin token required"

    async def test_switching_uses_the_servers_model_route(self):
        def answer(request):
            if request.url.path.endswith("/model"):
                model = json.loads(request.content)["model"]
                if model == "acme/nope":
                    return httpx.Response(400, json={"detail": "no such model"})
                return httpx.Response(200, json={"model": model})
            return httpx.Response(200, json=[])

        agent, seen = _server({"llm_name": "acme/old"}, answer)
        failed = await agent._try_slash_command_text("/model acme/nope")
        assert failed.error == "no such model"
        assert agent.llm_identifier() == "acme/old"
        done = await agent._try_slash_command_text("/model acme/m@speed=fast")
        assert done.error is None and "acme/m@speed=fast" in done.output
        assert agent.llm_identifier() == "acme/m@speed=fast"
        assert seen[0].url.path == "/api/sessions/s1/creatures/c1/model"
