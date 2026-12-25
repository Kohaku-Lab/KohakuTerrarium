"""Which logins of the host a worker gets, and when, through real sockets."""

import asyncio
import time

import pytest
import yaml

import kohakuterrarium.llm.codex.auth as codex_auth
from kohakuterrarium.core.config.serde import unpack_agent_config
from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.laboratory._internal.client import RequestRefusedError
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.profiles import api_keys
from kohakuterrarium.llm.profiles.compaction.idle import set_compact_when_idle
from kohakuterrarium.llm.profiles.compaction.model import set_compact_model
from kohakuterrarium.llm.profiles.resolve import (
    LLMPreset,
    save_profile,
    set_default_model,
)
from kohakuterrarium.machines.answers import (
    StudioDeployAdapter,
    StudioIdentityAdapter,
    TerrariumFilesAdapter,
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.machines.answers.studio import identity as identity_module
from kohakuterrarium.machines.answers.studio import lending as lending_module
from kohakuterrarium.machines.answers.studio.lending import LOGIN_REQUESTS
from kohakuterrarium.machines.identity_cache import IdentityCache
from kohakuterrarium.modules.subagent.model_resolve import resolve_subagent_llm
from kohakuterrarium.studio.identity.api_keys import get_existing_key, set_key
from kohakuterrarium.studio.identity.session_summary import save_settings
from kohakuterrarium.studio.sessions.remote_terrarium import start_remote_terrarium
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService


from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import acting_as, addressed
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from kohakuterrarium.utils.limits import Limits
from tests.helpers.machines.lab_sockets import join, laboratory
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

KEYS = {name: f"key-of-{name}" for name in ("openai", "deepseek", "anthropic")}


@pytest.fixture(autouse=True)
def logins():
    """A host with three keys, one model of its own and a default without a key."""
    set_default_model("openrouter/mimo-v2.6-pro")
    for provider, key in KEYS.items():
        set_key(provider, key)
    save_profile(LLMPreset("mine", "some-model", "deepseek"))


async def ask(worker, kind, **body):
    """What the host answers ``worker``, or ``refused``."""
    try:
        answer = await worker.request(
            to_node=HOST_NODE_ID,
            namespace="studio.identity",
            type=kind,
            body=body,
            timeout=5,
        )
    except RequestRefusedError:
        return "refused"
    return answer.get("key") or answer.get("tokens") or answer


async def keys_during(host, worker, kind, body, namespace="terrarium.runtime"):
    """The keys ``worker`` gets when it asks for all while serving one request."""
    got = {}

    async def serve(_message):
        for provider in KEYS:
            got[provider] = await ask(worker, "get_api_key", provider=provider)
        return {"served": True}

    worker.register_app_extension(namespace, serve)
    try:
        await host.request(
            to_node=worker.client_id,
            namespace=namespace,
            type=kind,
            body=body,
            timeout=10,
        )
    finally:
        worker.unregister_app_extension(namespace)
    return {name for name, key in got.items() if key == KEYS[name]}


async def test_a_worker_gets_the_keys_its_creature_uses():
    async with laboratory("worker", "bystander") as (host, worker, bystander):
        identity = StudioIdentityAdapter(host)

        async def during(kind, **body):
            identity._lending._lent.clear()
            return await keys_during(host, worker, kind, body)

        def inline(**config):
            return {"config": {"kind": "agent_config", "value": config}}

        assert await ask(worker, "get_api_key", provider="openai") == "refused"
        assert await during("switch_model", model="openai/gpt-6@reasoning=high") == {
            "openai"
        }
        assert await during("switch_model", model="mine") == {"deepseek"}
        recipe = {"recipe_path": "/r", "llm": None}
        assert await during("apply_recipe", **recipe, models=[]) == set()
        named = ["mine", "openai/gpt-6"]
        assert await during("apply_recipe", **recipe, models=named) == {
            "deepseek",
            "openai",
        }
        assert await during("add_creature", **inline(llm_profile="mine")) == {
            "deepseek"
        }
        assert await during("add_creature", **inline(provider="anthropic")) == {
            "anthropic"
        }
        assert await during("add_creature", **inline(model="openai/gpt-6")) == {
            "openai"
        }
        subagents = [{"name": "reader", "options": {"model": "mine"}}]
        assert await during(
            "add_creature", **inline(model="openai/gpt-6", subagents=subagents)
        ) == {"openai", "deepseek"}
        draws = {"name": "image_gen", "options": {"model": "openai/gpt-image-2"}}
        assert await during("add_creature", **inline(tools=[draws])) == {"openai"}
        chosen = {"model": "openai/gpt-image-2", "last_pictures": 2}
        call = {"name": "pictures.choose_for_one", "args": chosen}
        identity._lending._lent.clear()
        assert await keys_during(host, worker, "call", call, "terrarium.node") == {
            "openai"
        }
        resume = {"models": ["openai/gpt-6", "mine"]}
        identity._lending._lent.clear()
        assert await keys_during(
            host, worker, "resume", resume, "terrarium.session"
        ) == {"openai", "deepseek"}
        # Requests that build no model give out nothing.
        assert await during("inject_input", content="hello") == set()

        # What another worker is asked for opens nothing for this one.
        async def meanwhile(_message):
            return {"key": await ask(bystander, "get_api_key", provider="openai")}

        worker.register_app_extension("terrarium.runtime", meanwhile)
        assert await host.request(
            to_node="worker",
            namespace="terrarium.runtime",
            type="switch_model",
            body={"model": "openai/gpt-6"},
        ) == {"key": "refused"}


@pytest.mark.parametrize(
    "kind, body",
    [
        ("add_creature", {"config": {"kind": "path", "value": "/creatures/cat"}}),
        ("apply_recipe", {"recipe_path": "/r", "llm": None, "models": None}),
    ],
)
async def test_a_config_on_the_worker_gives_out_what_it_is_asked_for(kind, body):
    async with laboratory("worker") as (host, worker):
        StudioIdentityAdapter(host)
        assert await keys_during(host, worker, kind, body) == set(KEYS)


async def test_a_worker_gets_again_what_it_got_and_nothing_else():
    async with laboratory("worker") as (host, worker):
        StudioIdentityAdapter(host)
        model = {"model": "openai/gpt-6"}
        await keys_during(host, worker, "switch_model", model)
        set_key("openai", "changed-since")
        assert await ask(worker, "get_api_key", provider="openai") == "changed-since"
        assert await ask(worker, "get_api_key", provider="deepseek") == "refused"


SUBAGENTS = [
    {
        "name": "reader",
        "type": "custom",
        "options": {"model": "mine", "prompt": "Read."},
    },
    {"name": "explore", "options": {"model": "inherit"}},
    {"name": "summarize", "options": {}},
]


@pytest.mark.real_llm_provider
@pytest.mark.parametrize("on_worker", [False, True])
async def test_a_subagent_starts_with_the_login_of_its_own_model(
    monkeypatch, tmp_path, on_worker
):
    config = {
        "name": "cat",
        "llm_profile": "main",
        "subagents": SUBAGENTS,
        "subagent_models": {"summarize": "third"},
    }
    save_profile(LLMPreset("main", "some-model", "openai"))
    save_profile(LLMPreset("third", "some-model", "anthropic"))
    # Host and worker share this process: only the host reads the saved keys.
    monkeypatch.setattr(
        "kohakuterrarium.machines.identity_cache._read_local_api_key", lambda _: ""
    )
    monkeypatch.setattr(identity_module, "get_existing_key", KEYS.get)
    async with laboratory("worker") as (host, worker):
        StudioIdentityAdapter(host)
        engine, cache = Terrarium(), IdentityCache(worker, key_ttl=0.2)
        TerrariumRuntimeAdapter(engine, worker, identity_cache=cache)
        service = MultiNodeTerrariumService(host=host)
        service.add_remote("worker")
        api_keys.register_api_key_resolver(cache.sync_api_key)
        try:
            given = unpack_agent_config(config)
            if on_worker:
                inline = {"llm_profile", "subagents"}
                data = {name: one for name, one in config.items() if name not in inline}
                data["llm"] = config["llm_profile"]
                data["subagents"] = [
                    {"name": one["name"], "type": one.get("type", "builtin")}
                    | one["options"]
                    for one in SUBAGENTS
                ]
                (tmp_path / "config.yaml").write_text(yaml.safe_dump(data))
                given = str(tmp_path)
            made = await service.add_creature(given, on_node="worker", start=False)
            await asyncio.sleep(0.3)  # Long after the host had the creature made.
            agent = engine.get_creature(made.creature_id).agent
            manager = agent.subagent_manager
            for name, provider in (
                ("reader", "deepseek"),
                ("explore", "openai"),
                ("summarize", "anthropic"),
            ):
                llm = resolve_subagent_llm(
                    manager.llm,
                    manager.get_config(name),
                    subagent_models=manager._subagent_models,
                )
                assert llm._client.api_key == KEYS[provider], name
        finally:
            api_keys.clear_api_key_resolver()
            await engine.shutdown()


async def test_the_members_of_a_recipe_get_the_logins_of_their_own_models(
    monkeypatch, tmp_path
):
    base = tmp_path / "team" / "base"
    base.mkdir(parents=True)
    (base / "config.yaml").write_text("name: base\nllm: mine\n", encoding="utf-8")
    recipe = tmp_path / "team" / "terrarium.yaml"
    recipe.write_text(
        "terrarium:\n"
        "  name: team\n"
        "  root: {model: gpt-6, provider: openai}\n"
        "  creatures:\n"
        "    - {name: cat, base_config: ./base}\n",
        encoding="utf-8",
    )
    # The worker finds none of the keys in its own files.
    monkeypatch.setattr(
        "kohakuterrarium.machines.identity_cache._read_local_api_key", lambda _: ""
    )
    async with laboratory("worker") as (host, worker):
        StudioIdentityAdapter(host)
        engine, cache = Terrarium(), IdentityCache(worker)
        TerrariumRuntimeAdapter(engine, worker, identity_cache=cache)
        files = TerrariumFilesAdapter(engine, worker)
        StudioDeployAdapter(engine, worker, files_adapter=files)
        service = MultiNodeTerrariumService(host=host)
        service.add_remote("worker")
        try:
            session = await start_remote_terrarium(
                service,
                config_path=str(recipe.parent),
                name=None,
                pwd=str(tmp_path),
                llm=None,
                on_node="worker",
            )
            assert {one["name"] for one in session.creatures} == {"cat", "root"}
            lent = {name for name in KEYS if cache.sync_api_key(name)}
            assert lent == {"deepseek", "openai"}
        finally:
            await engine.shutdown()


async def test_the_creatures_of_a_limited_account_get_their_logins_too():
    caller = CommandAuthority("user:1", False, {"worker": OpenFolders(("/work",))})
    async with laboratory("worker") as (host, worker):
        identity = StudioIdentityAdapter(host)
        with acting_as(lambda: caller, Limits(lambda: None)):
            switched = addressed("worker", "switch_model", {"model": "openai/gpt-6"})
            resumed = addressed("worker", "resume", {"models": ["mine"]})
        assert switched[0] != "switch_model"
        assert await keys_during(host, worker, *switched) == {"openai"}
        identity._lending._lent.clear()
        assert await keys_during(host, worker, *resumed, "terrarium.session") == {
            "deepseek"
        }


async def test_a_job_has_its_logins_until_it_ends(monkeypatch):
    monkeypatch.setitem(
        LOGIN_REQUESTS,
        ("terrarium.node", "build_it"),
        lambda body: [body["args"]["model"]],
    )
    async with laboratory("worker") as (host, worker):
        StudioIdentityAdapter(host)
        body = {"name": "build_it", "args": {"model": "openai/gpt-6"}}

        async def key():
            return await ask(worker, "get_api_key", provider="openai")

        assert await keys_during(host, worker, "call", body, "terrarium.node") == {
            "openai"
        }
        job = host.expect("worker", "terrarium.node", "job_start", body, within=30)
        assert await key() == KEYS["openai"]
        assert await ask(worker, "get_api_key", provider="deepseek") == "refused"
        job.close()

        async def other():
            return await ask(worker, "get_api_key", provider="deepseek")

        mine = {"name": "build_it", "args": {"model": "mine"}}
        host.expect("worker", "terrarium.node", "job_start", mine, within=30).close()
        assert await other() == "refused"
        host.expect("worker", "terrarium.node", "job_start", mine, within=0.2)
        await wait_until(lambda: not host.open_requests("worker"), timeout=5)
        assert await other() == "refused"

        # The job is over for the host when its worker is gone.
        host.expect("worker", "terrarium.node", "job_start", body, within=30)
        await worker.stop()
        await wait_until(lambda: not host.alive_clients(), timeout=10)
        assert host.open_requests("worker") == []
        with pytest.raises(KeyError):
            host.expect("worker", "terrarium.node", "job_start", body, within=30)


async def test_a_worker_changes_no_login_of_the_host():
    async with laboratory("worker") as (host, worker):
        StudioIdentityAdapter(host)
        for kind, body in (
            ("save_key", {"provider": "openai", "key": "changed"}),
            ("remove_key", {"provider": "openai"}),
        ):
            assert await ask(worker, kind, **body) == "refused"
        assert get_existing_key("openai") == KEYS["openai"]


async def test_the_host_manages_the_logins_of_a_worker():
    async with laboratory("worker") as (host, worker):
        StudioIdentityAdapter(worker)
        answer = await host.request(
            to_node="worker",
            namespace="studio.identity",
            type="save_key",
            body={"provider": "openai", "key": "from-the-host"},
        )
        assert answer["status"] == "saved"
        assert get_existing_key("openai") == "from-the-host"


async def test_a_worker_compacts_idle_conversations_as_its_host_does():
    """Its creatures wait on their own machine, by the setting of the host."""
    async with laboratory("worker") as (host, worker):
        StudioIdentityAdapter(host)
        assert await IdentityCache(worker).get_compact_when_idle() == 0
        set_compact_when_idle(150_000)
        assert await IdentityCache(worker).get_compact_when_idle() == 150_000


@pytest.mark.parametrize("what", ["compactions", "summaries"])
async def test_a_worker_gets_the_login_of_the_model_for(what):
    """Once the host has it run something, also when the model is chosen later."""
    async with laboratory("worker") as (host, worker):
        StudioIdentityAdapter(host)
        cache = IdentityCache(worker)

        def choose(model: str) -> None:
            if what == "compactions":
                set_compact_model(model)
            else:
                save_settings({"source": "llm", "model": model})

        async def chosen() -> str:
            if what == "compactions":
                return await cache.get_compact_model()
            return (await cache.get_session_summary())["model"]

        choose("deepseek/mine")
        assert await chosen() == "deepseek/mine"
        assert await ask(worker, "get_api_key", provider="deepseek") == "refused"

        async def build(_message):
            return {"model": await chosen()}

        worker.register_app_extension("terrarium.runtime", build)
        await host.request(
            to_node="worker",
            namespace="terrarium.runtime",
            type="add_creature",
            body={"config": {}},
        )
        choose("openai/gpt-6")
        for provider, answer in (
            ("openai", KEYS["openai"]),
            ("anthropic", "refused"),
        ):
            assert await ask(worker, "get_api_key", provider=provider) == answer


@pytest.mark.real_llm_provider
@pytest.mark.parametrize("chosen", ["", "third"], ids=["none", "in the page"])
async def test_a_creature_there_gets_the_model_chosen_here(
    monkeypatch, tmp_path, chosen
):
    """One that names no model has the host's default, with its login."""
    save_profile(LLMPreset("third", "some-model", "anthropic"))
    monkeypatch.setattr(
        "kohakuterrarium.machines.identity_cache._read_local_api_key", lambda _: ""
    )
    monkeypatch.setattr(identity_module, "get_existing_key", KEYS.get)
    # Host and worker share this process: only the host reads the saved default.
    set_default_model("")
    for module in (identity_module, lending_module):
        monkeypatch.setattr(module, "get_default_model", lambda: "deepseek/mine")
    (tmp_path / "config.yaml").write_text("name: cat\n", encoding="utf-8")
    async with laboratory("worker") as (host, worker):
        StudioIdentityAdapter(host)
        engine, cache = Terrarium(), IdentityCache(worker, key_ttl=0.2)
        TerrariumRuntimeAdapter(engine, worker, identity_cache=cache)
        service = MultiNodeTerrariumService(host=host)
        service.add_remote("worker")
        api_keys.register_api_key_resolver(cache.sync_api_key)
        try:
            made = await service.add_creature(
                str(tmp_path), on_node="worker", start=False, llm=chosen or None
            )
            llm = engine.get_creature(made.creature_id).agent.llm
            assert llm._client.api_key == KEYS["anthropic" if chosen else "deepseek"]
        finally:
            api_keys.clear_api_key_resolver()
            await engine.shutdown()


def tokens(access: str, *, valid: bool = True) -> CodexTokens:
    return CodexTokens(
        access_token=access,
        refresh_token="only-for-the-host",
        expires_at=time.time() + (3600 if valid else -1),
        id_token="who-this-is",
        account_id="account",
    )


async def test_a_lent_codex_login_is_renewed_by_the_host(monkeypatch, tmp_path):
    held = [tokens("first")]

    async def refresh(stale):
        held[0] = tokens("second")
        return held[0]

    monkeypatch.setattr(
        identity_module.CodexTokens, "load", classmethod(lambda cls, path=None: held[0])
    )
    # On the worker the same class finds no login in the worker's own files.
    monkeypatch.setattr(
        "kohakuterrarium.machines.identity_cache._read_local_codex_tokens",
        lambda: None,
    )
    monkeypatch.setattr(
        identity_module, "refresh_subscription_tokens", refresh, raising=False
    )
    async with laboratory("worker") as (host, worker):
        StudioIdentityAdapter(host)
        cache = IdentityCache(worker)
        assert await ask(worker, "get_codex_token") == "refused"

        async def build_model(_message):
            await cache.prefetch_for_codex_if_needed()
            return {"answer": await ask(worker, "get_codex_token")}

        worker.register_app_extension("terrarium.runtime", build_model)
        lent = await host.request(
            to_node="worker",
            namespace="terrarium.runtime",
            type="switch_model",
            body={"model": "codex/gpt-6-sol"},
        )
        assert lent["answer"].pop("expires_at") == held[0].expires_at
        assert lent["answer"].pop("expires_in") == pytest.approx(3600, abs=60)
        assert lent["answer"] == {"access_token": "first", "account_id": "account"}
        used = cache.sync_codex_tokens()
        assert (used.access_token, used.refresh_token) == ("first", "")

        # It runs out while the creature works: the host renews it for both.
        held[0] = tokens("first", valid=False)
        codex_auth.register_codex_lender(cache.renew_codex_tokens)
        try:
            renewed = await codex_auth.refresh_tokens(used)
            assert (renewed.access_token, renewed.refresh_token) == ("second", "")

            # Another process under the same name was lent nothing.
            await worker.stop()
            other = await join(host, "worker")
            try:
                assert await ask(other, "get_codex_token") == "refused"
                codex_auth.register_codex_lender(
                    IdentityCache(other).renew_codex_tokens
                )
                with pytest.raises(LLMNotConfiguredError, match="on the host"):
                    await codex_auth.refresh_tokens(used)
            finally:
                await other.stop()
        finally:
            codex_auth.clear_codex_lender()
