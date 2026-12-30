"""The model lists of the providers: kept for a while, shown while renewed."""

import asyncio
import json

import httpx
import pytest

from kohakuterrarium.llm import model_registry
from kohakuterrarium.llm.discovery import cache as catalog_cache
from kohakuterrarium.llm.discovery.cache import (
    DISCOVERY_TTL_SECONDS,
    DiscoveryCache,
    backend_fingerprint,
    cached_discover_models,
    disk_path,
    invalidate_discovery,
)
from kohakuterrarium.llm.discovery.discovery import DiscoveredModel, ModelDiscoveryError
from kohakuterrarium.llm.grok.auth import GrokToken, GrokTokens
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.resolve import save_backend
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.studio.identity.api_keys import remove_key, set_key
from kohakuterrarium.studio.identity.codex import oauth
from kohakuterrarium.studio.identity.llm.backends import (
    remove_backend,
    save_backend_record,
)
from tests.helpers.loop_tasks import background_work_done, others_wait


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


class Provider:
    """The list of DeepSeek, answered over HTTP, and the cache in front of it."""

    def __init__(self):
        self.keys = []
        self.model, self.status, self.gate = "m1", 200, None
        self.clock = Clock()
        self.transport = httpx.MockTransport(self.answer)
        self.restart()

    def restart(self):
        self.cache = DiscoveryCache(clock=self.clock)

    async def answer(self, request):
        self.keys.append(request.headers["authorization"].removeprefix("Bearer "))
        if self.gate:
            await self.gate.wait()
        return httpx.Response(self.status, json={"data": [{"id": self.model}]})

    def ask(self, name="deepseek", **options):
        return self.cache.get(name, transport=self.transport, **options)

    async def model_now(self, **options):
        """The model of the list and whether it is an old one, all work done."""
        snapshot = await self.ask(**options)
        await background_work_done()
        return snapshot.models[0].id, snapshot.stale

    async def asked(self, count):
        while len(self.keys) < count:
            await asyncio.sleep(0.001)


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    save_api_key("deepseek", "one")
    return tmp_path


@pytest.fixture
def provider():
    return Provider()


@pytest.mark.parametrize("restarted", [False, True])
async def test_an_old_list_is_shown_while_a_new_one_is_fetched(provider, restarted):
    first = await provider.ask()
    assert first.fetched_at_iso == "1970-01-12T13:46:40+00:00"
    for model in ("m2", "m3"):
        shown, provider.model = provider.model, model
        asked = len(provider.keys)
        for passed, stale in ((DISCOVERY_TTL_SECONDS - 1, False), (1, True)):
            provider.clock.now += passed
            if restarted:
                provider.restart()
            assert await provider.model_now() == (shown, stale)
            assert len(provider.keys) == asked + stale
        assert await provider.model_now() == (model, False)
    provider.model = "m4"
    provider.clock.now -= 5  # a clock that was set back
    assert (await provider.model_now())[0] == "m3"
    assert await provider.model_now() == ("m4", False)


@pytest.mark.parametrize("restarted", [False, True])
async def test_a_new_one_can_be_asked_for(provider, restarted):
    await provider.ask()
    provider.model = "m2"
    if restarted:
        provider.restart()
    assert await provider.model_now(refresh=True) == ("m2", False)
    assert await provider.model_now() == ("m2", False)
    provider.status = 503
    with pytest.raises(ModelDiscoveryError, match="HTTP 503"):
        await provider.ask(refresh=True)
    assert await provider.model_now() == ("m2", False), "a failure costs nothing"


async def test_a_failure_is_not_kept(provider):
    provider.status = 500
    with pytest.raises(ModelDiscoveryError, match="HTTP 500"):
        await provider.ask()
    provider.status = 200
    assert await provider.model_now() == ("m1", False)
    for _ in range(2):
        with pytest.raises(ModelDiscoveryError, match="no provider") as error:
            await provider.ask("nope")
        assert error.value.status == 404


@pytest.mark.parametrize("restarted", [False, True])
async def test_the_list_of_another_key_or_address_is_never_shown(provider, restarted):
    """Fault: somebody sees the models of the account or the server before."""

    def new_key():
        save_api_key("deepseek", "two")

    def new_address():
        address = load_backends()["deepseek"].base_url + "/"
        save_backend(LLMBackend("deepseek", "openai", address, "TEAM_KEY"))

    await provider.ask()
    for number, change in enumerate((new_key, new_address), 2):
        change()
        if restarted:
            provider.restart()
        provider.model = f"m{number}"
        assert await provider.model_now() == (f"m{number}", False)
    assert provider.keys == ["one", "two", "two"]
    save_api_key("deepseek", "three")
    if restarted:
        provider.restart()
    provider.status = 503
    for _ in range(2):
        with pytest.raises(ModelDiscoveryError, match="HTTP 503"):
            await provider.ask()
    kept = disk_path("deepseek").read_text()
    assert not [key for key in ('"one"', '"two"') if key in kept]


@pytest.mark.parametrize("restarted", [False, True])
async def test_a_list_from_before_an_update_is_shown_until_a_new_one_is_there(
    provider, monkeypatch, restarted
):
    """Fault: after an update the old list counts as fresh, or while the provider does
    not answer there is none at all."""
    await provider.ask()
    monkeypatch.setattr(catalog_cache, "__version__", "99.0")
    if restarted:
        provider.restart()
    provider.model, provider.status = "m2", 503
    for asked in (2, 3):
        assert await provider.model_now() == ("m1", True)
        assert len(provider.keys) == asked

    # Who comes while the provider is still thinking does not wait for it.
    provider.status, provider.gate = 200, asyncio.Event()
    for _ in range(2):
        assert (await provider.ask()).models[0].id == "m1"
    await provider.asked(4)
    provider.gate.set()
    await background_work_done()
    assert await provider.model_now() == ("m2", False)
    if restarted:
        provider.restart()
    assert await provider.model_now() == ("m2", False)
    assert len(provider.keys) == 4


async def test_all_who_ask_at_once_share_one_request(provider):
    provider.gate = asyncio.Event()
    waiting = [asyncio.create_task(provider.ask()) for _ in range(3)]
    waiting.append(asyncio.create_task(provider.ask(refresh=True)))
    await provider.asked(1)
    await others_wait()
    waiting.pop(0).cancel()
    provider.gate.set()
    results = await asyncio.gather(*waiting)
    assert all(result is results[0] for result in results)
    assert len(provider.keys) == 1


async def test_who_waits_for_a_new_list_joins_the_fetch_that_runs(provider):
    await provider.ask()
    provider.clock.now += DISCOVERY_TTL_SECONDS
    provider.model, provider.gate = "m2", asyncio.Event()
    assert (await provider.ask()).stale is True
    joined = asyncio.create_task(provider.ask(refresh=True))
    await provider.asked(2)
    await others_wait()
    provider.gate.set()
    fresh = await joined
    assert (fresh.models[0].id, fresh.stale) == ("m2", False)
    assert len(provider.keys) == 2


async def test_a_list_fetched_before_a_change_is_not_kept(provider):
    provider.gate = asyncio.Event()
    late = asyncio.create_task(provider.ask())
    await provider.asked(1)
    provider.cache.invalidate("deepseek")
    provider.gate.set()
    await late
    assert not disk_path("deepseek").exists()
    provider.model = "m2"
    assert await provider.model_now() == ("m2", False)


async def test_one_or_all_lists_are_forgotten(provider):
    save_api_key("qwen", "k")
    other = disk_path("qwen")
    await provider.ask()
    other.write_text("{}", encoding="utf-8")
    provider.cache.invalidate("deepseek")
    assert not disk_path("deepseek").exists() and other.exists()
    await provider.ask()
    provider.cache.invalidate()
    await provider.ask()
    assert len(provider.keys) == 3


async def test_a_copy_that_cannot_be_read_is_fetched_again(provider):
    await provider.ask()
    good = json.loads(disk_path("deepseek").read_text())
    for number, text in enumerate(
        (
            "{not json",
            json.dumps({**good, "fetched_at": -1}),
            json.dumps({**good, "models": {}}),
        ),
        2,
    ):
        disk_path("deepseek").write_text(text, encoding="utf-8")
        provider.restart()
        assert await provider.model_now() == ("m1", False)
        assert len(provider.keys) == number


def test_the_file_of_a_provider_whatever_its_name():
    names = ("Qwen", "qwen", "../../evil", "CON", "NUL")
    paths = [disk_path(name) for name in names]
    assert len({str(path).lower() for path in paths}) == len(names)
    assert len({path.parent for path in paths}) == 1
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(path.name)
        assert path.read_text() == path.name


async def test_all_of_a_model_is_there_after_a_restart():
    """What a package suggests holds tuples, which JSON does not know."""
    model = DiscoveredModel(
        "m",
        "M",
        200000,
        32000,
        input_modalities=("text", "image"),
        output_modalities=("text",),
        reasoning_levels=("low",),
        default_reasoning_level="low",
        speed_tiers=(("fast", "priority"),),
        listed_by="My Program 1.2",
        registry_fields=frozenset({"max_context"}),
        preset={"extra_body": {"tags": ["a", "b"], "thinking": {"budget": 1}}},
    )

    async def fetch(name, **options):
        return [model]

    clock = Clock()
    await DiscoveryCache(fetch=fetch, clock=clock).get("deepseek")
    served = await DiscoveryCache(fetch=None, clock=clock).get("deepseek")
    assert served.models == (model,)
    model.preset["extra_body"]["tags"] = ("a", "b")
    await DiscoveryCache(fetch=fetch, clock=clock).get("deepseek", refresh=True)
    served = await DiscoveryCache(fetch=None, clock=clock).get("deepseek")
    assert served.models[0].preset["extra_body"]["tags"] == ["a", "b"]


@pytest.mark.parametrize("joined", [False, True])
async def test_only_the_user_has_models_dev_asked_early(monkeypatch, joined):
    asked, checks, gate = [], [], asyncio.Event()

    async def fetch(name, *, transport=None, registry_refresh=False):
        asked.append(registry_refresh)
        await gate.wait()
        return []

    async def check(transport=None, *, refresh=False):
        checks.append(refresh)

    monkeypatch.setattr(model_registry, "load_index", check)
    cache = DiscoveryCache(fetch=fetch, clock=Clock())
    if joined:
        by_itself = asyncio.create_task(cache.get("deepseek"))
        await others_wait()
    user = asyncio.create_task(
        cache.get("deepseek", refresh=True, registry_refresh=True)
    )
    await others_wait()
    gate.set()
    await user
    if joined:
        await by_itself
    await background_work_done()
    assert (asked, checks) == (([False], [True]) if joined else ([True], []))
    asked.clear()
    await cache.get("deepseek", refresh=True)
    assert asked == [False]


async def test_a_change_of_the_settings_forgets_the_list(monkeypatch):
    fetched = []

    async def fetch(name, **options):
        fetched.append(name)
        return []

    monkeypatch.setattr(catalog_cache, "_cache", DiscoveryCache(fetch=fetch))

    async def login(**options):
        class Tokens:
            expires_at = 1

        return Tokens()

    monkeypatch.setattr(oauth, "oauth_login", login)
    address = load_backends()["deepseek"].base_url
    await cached_discover_models("deepseek")
    for change in (
        lambda: set_key("deepseek", "one"),
        lambda: save_backend_record("deepseek", "openai", address),
        lambda: remove_key("deepseek"),
        lambda: invalidate_discovery("deepseek"),
        oauth.login_async,
    ):
        done = change()
        if asyncio.iscoroutine(done):
            await done
        fetched.clear()
        await cached_discover_models("deepseek")
        await cached_discover_models("deepseek")
        assert fetched == ["deepseek"]
    save_backend_record("team", "openai", "https://team.example/v1")
    await cached_discover_models("team")
    assert remove_backend("team")
    fetched.clear()
    for _ in range(2):
        await cached_discover_models("team")
    assert fetched == ["team", "team"], "nothing is kept for a provider that is gone"


def test_the_login_a_list_belongs_to(config, monkeypatch):
    backends = load_backends()
    seen = [backend_fingerprint(backends["codex"])]
    for fields in (
        {"refresh_token": "r1"},
        {"account_id": "acct-1", "access_token": "a1"},
        {"account_id": "acct-1", "access_token": "a2"},
        {"account_id": "acct-2"},
    ):
        tokens = {"access_token": "access", "refresh_token": "refresh", **fields}
        (config / "codex-auth.json").write_text(json.dumps(tokens))
        seen.append(backend_fingerprint(backends["codex"]))
    assert seen[2] == seen[3], "a renewed token is the same login"
    assert len(set(seen)) == 4 and "acct-2" not in seen[4]

    borrowed = []
    candidates = classmethod(lambda cls: borrowed)
    monkeypatch.setattr(GrokTokens, "load_bootstrap_candidates", candidates)
    signed_out = backend_fingerprint(backends["grok-subscription"])
    borrowed.append(GrokToken("secret-token", "grok-cli"))
    signed_in = backend_fingerprint(backends["grok-subscription"])
    assert signed_in != signed_out and "secret-token" not in signed_in

    here = backend_fingerprint(backends["deepseek"])
    monkeypatch.setenv("KT_CONFIG_DIR", str(config / "other"))
    assert backend_fingerprint(backends["deepseek"]) != here
