"""Provider catalog cache through real profile stores and in-memory HTTP."""

import asyncio
import json

import httpx
import pytest

from kohakuterrarium.llm import catalog_cache as cache_mod
from kohakuterrarium.llm import model_registry
from kohakuterrarium.llm.catalog_cache import (
    DISCOVERY_TTL_SECONDS,
    DiscoveryCache,
    backend_fingerprint,
    cached_discover_models,
    disk_path,
    invalidate_discovery,
)
from kohakuterrarium.llm.discovery import DiscoveredModel, ModelDiscoveryError
from kohakuterrarium.llm.grok.auth import GrokToken, GrokTokens
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.backends import load_backends
from kohakuterrarium.llm.profiles.resolve import save_backend
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.studio.identity.api_keys import remove_key, set_key
from tests.unit._fakes.package_backend import (
    PROVIDER_SOURCE,
    echo_backend,
    install_backend_package,
    kt_home,  # noqa: F401
)
from kohakuterrarium.studio.identity.codex import oauth
from kohakuterrarium.studio.identity.llm.backends import (
    remove_backend,
    save_backend_record,
)
from kohakuterrarium.utils.config_dir import config_dir


class _Upstream:
    """In-memory deepseek ``/models`` endpoint that counts requests."""

    def __init__(self):
        self.calls: list[str] = []
        self.model = "m1"
        self.status = 200
        self.gate: asyncio.Event | None = None

    async def __call__(self, request):
        self.calls.append(request.headers.get("authorization", ""))
        if self.gate is not None:
            await self.gate.wait()
        if self.status != 200:
            return httpx.Response(self.status, json={})
        return httpx.Response(200, json={"data": [{"id": self.model}]})

    @property
    def transport(self):
        return httpx.MockTransport(self)


async def _drain_background_refreshes(cache: DiscoveryCache, timeout: float = 5.0):
    """Wait until every in-flight refresh of ``cache`` (and any spawned
    background task) lands."""
    from kohakuterrarium.llm.catalog_cache import _BACKGROUND_REFRESHES

    tasks = [t for t in list(_BACKGROUND_REFRESHES) if not t.done()]
    tasks += [t for t in list(cache._flights.values()) if not t.done()]
    if tasks:
        await asyncio.wait(tasks, timeout=timeout)


class _Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


class _LockWitness:
    """Tasks that completed an acquisition of the wrapped lock."""

    def __init__(self, lock, expected: int):
        self._lock = lock
        self._expected = expected
        self.tasks: set[asyncio.Task] = set()
        self.ready = asyncio.Event()

    def __enter__(self):
        return self._lock.__enter__()

    def __exit__(self, *exc):
        result = self._lock.__exit__(*exc)
        task = asyncio.current_task()
        if task is not None:
            self.tasks.add(task)
        if len(self.tasks) == self._expected:
            self.ready.set()
        return result


async def _wait_until_tasks_pass_flight_decision(
    cache: DiscoveryCache,
    tasks: list[asyncio.Task],
    timeout: float = 10.0,
) -> None:
    """Wait until every task in ``tasks`` has completed a lock acquisition.

    A task that completed one lock acquisition has passed the section of
    ``get`` that decides between joining a running flight and starting a
    new one, so the decision cannot race the caller releasing a gate.
    Other tasks (background refresh spawns) may hold the lock too; only
    the waited-for tasks complete the wait.
    """
    original = cache._lock
    wanted = set(tasks)
    seen: set[asyncio.Task] = set()
    done = asyncio.Event()

    class _Witness:
        def __enter__(self):
            return original.__enter__()

        def __exit__(self, *exc):
            result = original.__exit__(*exc)
            task = asyncio.current_task()
            if task in wanted:
                seen.add(task)
                if seen == wanted:
                    done.set()
            return result

    witness = _Witness()
    cache._lock = witness
    try:
        await asyncio.wait_for(done.wait(), timeout)
        assert seen == wanted
    finally:
        cache._lock = original


@pytest.fixture
def upstream():
    save_api_key("deepseek", "key-one")
    return _Upstream()


async def test_hit_then_ttl_expiry_serves_stale_and_revalidates(upstream):
    clock = _Clock()
    cache = DiscoveryCache(clock=clock)
    first = await cache.get("deepseek", transport=upstream.transport)
    assert [m.id for m in first.models] == ["m1"]
    assert first.fetched_at == clock.now
    assert first.fetched_at_iso == "1970-01-12T13:46:40+00:00"

    upstream.model = "m2"
    clock.now += DISCOVERY_TTL_SECONDS - 1
    assert await cache.get("deepseek", transport=upstream.transport) is first
    assert len(upstream.calls) == 1

    # Past the TTL the stale snapshot serves immediately...
    clock.now += 1
    stale = await cache.get("deepseek", transport=upstream.transport)
    assert [m.id for m in stale.models] == ["m1"]
    assert stale.fetched_at == first.fetched_at
    assert stale.stale is True
    assert len(upstream.calls) == 1  # the revalidation is still in flight
    # ...and the single-flight refresh replaces it in the background.
    await _drain_background_refreshes(cache)
    clock.now += 1
    fresh = await cache.get("deepseek", transport=upstream.transport)
    assert [m.id for m in fresh.models] == ["m2"]
    assert fresh.fetched_at > first.fetched_at
    assert len(upstream.calls) == 2


async def test_clock_moving_backwards_serves_stale_and_revalidates(upstream):
    clock = _Clock()
    cache = DiscoveryCache(clock=clock)
    first = await cache.get("deepseek", transport=upstream.transport)
    # A backwards clock never makes an entry look fresh again; the data
    # serves as stale and a background revalidation runs.
    clock.now -= 5
    served = await cache.get("deepseek", transport=upstream.transport)
    assert [m.id for m in served.models] == ["m1"]
    assert served.fetched_at == first.fetched_at
    assert served.stale is True
    await _drain_background_refreshes(cache)
    assert len(upstream.calls) == 2


async def test_credential_change_misses_and_secret_is_not_kept(upstream):
    cache = DiscoveryCache(clock=_Clock())
    await cache.get("deepseek", transport=upstream.transport)
    save_api_key("deepseek", "key-two")
    upstream.model = "m2"
    snapshot = await cache.get("deepseek", transport=upstream.transport)
    assert [m.id for m in snapshot.models] == ["m2"]
    assert upstream.calls == ["Bearer key-one", "Bearer key-two"]
    state = repr(cache._entries) + repr(cache._generations)
    assert "key-two" not in state and "key-one" not in state


async def test_base_url_and_key_env_change_miss(upstream, monkeypatch):
    cache = DiscoveryCache(clock=_Clock())
    await cache.get("deepseek", transport=upstream.transport)
    backend = load_backends()["deepseek"]
    monkeypatch.setenv("TEAM_KEY", "team")
    save_backend(LLMBackend("deepseek", "openai", backend.base_url + "/", "TEAM_KEY"))
    await cache.get("deepseek", transport=upstream.transport)
    assert len(upstream.calls) == 2


async def test_refresh_bypasses_and_replaces_the_entry(upstream):
    clock = _Clock()
    cache = DiscoveryCache(clock=clock)
    await cache.get("deepseek", transport=upstream.transport)
    upstream.model = "m2"
    clock.now += 30
    refreshed = await cache.get("deepseek", refresh=True, transport=upstream.transport)
    assert [m.id for m in refreshed.models] == ["m2"]
    assert refreshed.fetched_at == clock.now
    assert await cache.get("deepseek", transport=upstream.transport) is refreshed
    assert len(upstream.calls) == 2


async def test_concurrent_requests_share_one_fetch(upstream, monkeypatch):
    cache = DiscoveryCache(clock=_Clock())
    # Four ``get`` callers plus the ``_load`` flight that lands the fetch
    # (the write is a lock section now) must all serialize on the lock.
    witness = _LockWitness(cache._lock, expected=5)
    monkeypatch.setattr(cache, "_lock", witness)
    upstream.gate = asyncio.Event()
    waiters = [
        asyncio.create_task(cache.get("deepseek", transport=upstream.transport))
        for _ in range(3)
    ]
    waiters.append(
        asyncio.create_task(
            cache.get("deepseek", refresh=True, transport=upstream.transport)
        )
    )
    try:
        await asyncio.wait_for(witness.ready.wait(), timeout=10)
        assert set(waiters).issubset(witness.tasks)
        while not upstream.calls:
            await asyncio.sleep(0.005)
        assert len(upstream.calls) == 1
        assert len(cache._flights) == 1
        upstream.gate.set()
        results = await asyncio.gather(*waiters)
    finally:
        upstream.gate.set()
        await asyncio.gather(*waiters, return_exceptions=True)
    assert len(upstream.calls) == 1
    assert all(result is results[0] for result in results)
    assert not cache._flights


async def test_cancelled_waiter_does_not_cancel_the_shared_fetch(upstream):
    cache = DiscoveryCache(clock=_Clock())
    upstream.gate = asyncio.Event()
    first = asyncio.create_task(cache.get("deepseek", transport=upstream.transport))
    second = asyncio.create_task(cache.get("deepseek", transport=upstream.transport))
    while not upstream.calls:
        await asyncio.sleep(0.005)
    first.cancel()
    upstream.gate.set()
    assert [m.id for m in (await second).models] == ["m1"]
    with pytest.raises(asyncio.CancelledError):
        await first
    assert len(upstream.calls) == 1


async def test_errors_are_not_cached(upstream):
    cache = DiscoveryCache(clock=_Clock())
    upstream.status = 500
    with pytest.raises(ModelDiscoveryError, match="HTTP 500"):
        await cache.get("deepseek", transport=upstream.transport)
    assert not cache._entries and not cache._flights
    upstream.status = 200
    assert [
        m.id for m in (await cache.get("deepseek", transport=upstream.transport)).models
    ] == ["m1"]
    assert len(upstream.calls) == 2


async def test_failed_refresh_keeps_the_previous_entry(upstream):
    cache = DiscoveryCache(clock=_Clock())
    first = await cache.get("deepseek", transport=upstream.transport)
    upstream.status = 503
    with pytest.raises(ModelDiscoveryError):
        await cache.get("deepseek", refresh=True, transport=upstream.transport)
    assert await cache.get("deepseek", transport=upstream.transport) is first


async def test_unknown_backend_is_not_cached():
    cache = DiscoveryCache(clock=_Clock())
    for _ in range(2):
        with pytest.raises(ModelDiscoveryError, match="Unknown provider") as error:
            await cache.get("nope")
        assert error.value.status == 404
    assert not cache._entries


async def test_invalidation_during_fetch_drops_the_late_result(upstream):
    cache = DiscoveryCache(clock=_Clock())
    upstream.gate = asyncio.Event()
    stale = asyncio.create_task(cache.get("deepseek", transport=upstream.transport))
    while not upstream.calls:
        await asyncio.sleep(0.005)
    cache.invalidate("deepseek")
    assert not cache._flights
    upstream.gate.set()
    await stale
    assert not cache._entries
    upstream.gate = None
    await cache.get("deepseek", transport=upstream.transport)
    assert len(upstream.calls) == 2


async def test_invalidate_all_and_one_name(upstream):
    cache = DiscoveryCache(clock=_Clock())
    save_api_key("mimo", "mimo-key")
    await cache.get("deepseek", transport=upstream.transport)
    await cache.get("mimo", transport=upstream.transport)
    cache.invalidate("mimo")
    assert set(cache._entries) == {"deepseek"}
    await cache.get("mimo", transport=upstream.transport)
    cache.invalidate()
    assert not cache._entries
    await cache.get("deepseek", transport=upstream.transport)
    assert len(upstream.calls) == 4


async def test_settings_writes_invalidate_the_process_cache(upstream, monkeypatch):
    fetched = []

    async def catalog(name, *, transport=None, registry_refresh=False):
        fetched.append(name)
        return []

    monkeypatch.setattr(cache_mod, "_cache", DiscoveryCache(fetch=catalog))

    async def read():
        await cached_discover_models("deepseek")
        return len(fetched)

    assert await read() == 1
    assert await read() == 1
    set_key("deepseek", "key-one")
    assert await read() == 2
    save_backend_record("deepseek", "openai", load_backends()["deepseek"].base_url)
    assert await read() == 3
    remove_key("deepseek")
    assert await read() == 4
    assert await read() == 4
    invalidate_discovery("deepseek")
    assert await read() == 5

    save_backend_record("team", "openai", "https://team.example/v1")
    await cached_discover_models("team")
    assert "team" in cache_mod._cache._entries
    assert remove_backend("team")
    assert "team" not in cache_mod._cache._entries
    await cached_discover_models("team")
    assert "team" not in cache_mod._cache._entries
    assert fetched.count("team") == 2
    fetched.clear()

    async def fake_login(
        *, on_device_code=None, open_browser=True, on_browser_url=None
    ):
        class Tokens:
            expires_at = 1

        return Tokens()

    monkeypatch.setattr(oauth, "oauth_login", fake_login)
    assert await read() == 0
    await oauth.login_async()
    assert await read() == 1


def _write_codex_tokens(**fields):
    (config_dir() / "codex-auth.json").write_text(
        json.dumps({"access_token": "access", "refresh_token": "refresh", **fields})
    )


def test_codex_fingerprint_follows_the_login_account():
    codex = load_backends()["codex"]
    signed_out = backend_fingerprint(codex)
    _write_codex_tokens(refresh_token="r1")
    by_refresh = backend_fingerprint(codex)
    _write_codex_tokens(account_id="acct-1", access_token="a1")
    first = backend_fingerprint(codex)
    _write_codex_tokens(account_id="acct-1", access_token="a2-rotated")
    assert backend_fingerprint(codex) == first
    _write_codex_tokens(account_id="acct-2")
    assert len({signed_out, by_refresh, first, backend_fingerprint(codex)}) == 4
    assert "acct-2" not in backend_fingerprint(codex)


def test_grok_fingerprint_follows_the_borrowed_login(monkeypatch):
    grok = load_backends()["grok-subscription"]
    tokens = []
    monkeypatch.setattr(
        GrokTokens, "load_bootstrap_candidates", classmethod(lambda cls: tokens)
    )
    signed_out = backend_fingerprint(grok)
    tokens.append(GrokToken("secret-token", "grok-cli"))
    signed_in = backend_fingerprint(grok)
    assert signed_in != signed_out
    assert "secret-token" not in signed_in


def test_fingerprint_is_scoped_to_the_config_root(tmp_path, monkeypatch):
    backend = load_backends()["deepseek"]
    here = backend_fingerprint(backend)
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "other-root"))
    assert backend_fingerprint(backend) != here


class TestDiskCache:
    """The per-backend disk snapshot: round trip, staleness, invalidation.

    Each test pins ``KT_CONFIG_DIR`` to its own temporary directory so no
    disk state leaks between tests or into the real home.
    """

    def _pin_config(self, monkeypatch) -> str:
        import tempfile

        root = tempfile.mkdtemp()
        monkeypatch.setenv("KT_CONFIG_DIR", root)
        # The key lives in the config root; re-save it after pinning so the
        # upstream fixture's credentials still resolve.
        save_api_key("deepseek", "key-one")
        return root

    def _cache(self, clock=None):
        return DiscoveryCache(clock=clock or _Clock())

    async def test_round_trip_across_a_simulated_restart(self, upstream, monkeypatch):
        self._pin_config(monkeypatch)
        cache = self._cache()
        first = await cache.get("deepseek", transport=upstream.transport)
        # A restarted process (fresh memory) serves the disk copy without
        # a request.
        restarted = self._cache()
        served = await restarted.get("deepseek", transport=upstream.transport)
        assert [m.id for m in served.models] == [m.id for m in first.models]
        assert served.fetched_at == first.fetched_at
        assert served.stale is False
        assert len(upstream.calls) == 1

    async def test_stale_disk_copy_serves_and_refreshes(self, upstream, monkeypatch):
        self._pin_config(monkeypatch)
        clock = _Clock()
        cache = self._cache(clock)
        await cache.get("deepseek", transport=upstream.transport)
        upstream.model = "m2"
        clock.now += DISCOVERY_TTL_SECONDS + 1
        restarted = self._cache(clock)
        served = await restarted.get("deepseek", transport=upstream.transport)
        assert [m.id for m in served.models] == ["m1"]
        assert served.stale is True
        await _drain_background_refreshes(restarted)
        assert len(upstream.calls) == 2
        clock.now += 1
        fresh = await restarted.get("deepseek", transport=upstream.transport)
        assert [m.id for m in fresh.models] == ["m2"]

    async def test_fingerprint_mismatch_never_serves_disk(self, upstream, monkeypatch):
        self._pin_config(monkeypatch)
        cache = self._cache()
        await cache.get("deepseek", transport=upstream.transport)
        save_api_key("deepseek", "key-two")
        restarted = self._cache()
        served = await restarted.get("deepseek", transport=upstream.transport)
        # A different fingerprint (new key) waits for a fresh fetch instead
        # of serving another account's model list.
        assert len(upstream.calls) == 2
        assert served.fetched_at > 0
        assert served.stale is False

    async def test_refresh_true_always_fetches(self, upstream, monkeypatch):
        self._pin_config(monkeypatch)
        cache = self._cache()
        first = await cache.get("deepseek", transport=upstream.transport)
        upstream.model = "m2"
        clock = _Clock()
        clock.now = first.fetched_at + 1
        refreshed = await cache.get(
            "deepseek", refresh=True, transport=upstream.transport
        )
        assert [m.id for m in refreshed.models] == ["m2"]
        assert len(upstream.calls) == 2

    async def test_corrupt_disk_file_is_ignored(self, upstream, monkeypatch):
        self._pin_config(monkeypatch)
        cache = self._cache()
        await cache.get("deepseek", transport=upstream.transport)
        path = disk_path("deepseek")
        path.write_text("{not json", encoding="utf-8")
        cache = self._cache()
        served = await cache.get("deepseek", transport=upstream.transport)
        assert [m.id for m in served.models] == ["m1"]
        assert len(upstream.calls) == 2

    async def test_invalidate_drops_the_disk_copy(self, upstream, monkeypatch):
        self._pin_config(monkeypatch)
        cache = self._cache()
        await cache.get("deepseek", transport=upstream.transport)
        assert disk_path("deepseek").is_file()
        cache.invalidate("deepseek")
        assert not disk_path("deepseek").exists()
        cache = self._cache()
        await cache.get("deepseek", transport=upstream.transport)
        assert len(upstream.calls) == 2

    async def test_unsafe_backend_name_never_escapes_the_cache_dir(self, monkeypatch):
        self._pin_config(monkeypatch)
        path = disk_path("../../evil")
        assert path.parent.name == "provider-catalogs"
        assert ".." not in path.name

    async def test_case_variants_and_reserved_names_get_safe_paths(self, monkeypatch):
        """Qwen/qwen cannot collide; CON and NUL cannot reserve a path."""
        self._pin_config(monkeypatch)
        qwen = disk_path("Qwen")
        lower = disk_path("qwen")
        assert qwen != lower, "case-only variants must map to distinct files"
        # Writing both must succeed even on a case-insensitive filesystem.
        qwen.parent.mkdir(parents=True, exist_ok=True)
        qwen.write_text("{}", encoding="utf-8")
        lower.write_text("{}", encoding="utf-8")
        assert qwen.read_text() == lower.read_text() == "{}"
        for reserved in ("CON", "NUL", "AUX", "PRN"):
            path = disk_path(reserved)
            assert path.parent.name == "provider-catalogs"
            path.write_text("{}", encoding="utf-8")
            path.read_text()  # no error on a reserved name

    async def test_invalidate_deletes_only_that_backends_file(
        self, upstream, monkeypatch
    ):
        """invalidate(name) removes one digest file and leaves the rest."""
        self._pin_config(monkeypatch)
        save_api_key("deepseek", "key-one")
        cache = self._cache()
        await cache.get("deepseek", transport=upstream.transport)
        # A second provider's snapshot lives beside it.
        other = disk_path("qwen")
        other.parent.mkdir(parents=True, exist_ok=True)
        other.write_text(
            json.dumps({"name": "qwen", "fingerprint": "x", "models": []}),
            encoding="utf-8",
        )
        cache.invalidate("deepseek")
        assert not disk_path("deepseek").exists()
        assert other.exists(), "a sibling file must survive"
        payload = json.loads(other.read_text(encoding="utf-8"))
        assert payload["name"] == "qwen"


async def test_stale_hit_then_immediate_refresh_makes_one_fetch(upstream):
    """A stale serve and the frontend's follow-up join the same flight."""
    clock = _Clock()
    cache = DiscoveryCache(clock=clock)
    await cache.get("deepseek", transport=upstream.transport)
    upstream.model = "m2"
    clock.now += DISCOVERY_TTL_SECONDS + 1
    upstream.gate = asyncio.Event()
    stale = await cache.get("deepseek", transport=upstream.transport)
    assert stale.stale is True
    # The frontend's automatic revalidation arrives while the background
    # refresh is still in flight; it must join it, not start a second fetch.
    joined = asyncio.create_task(
        cache.get("deepseek", refresh=True, transport=upstream.transport)
    )
    await _wait_until_tasks_pass_flight_decision(cache, [joined])
    while not upstream.calls[1:2]:
        await asyncio.sleep(0.005)
    assert len(upstream.calls) == 2  # first fill + one refresh, that's all
    upstream.gate.set()
    fresh = await joined
    assert [m.id for m in fresh.models] == ["m2"]
    await _drain_background_refreshes(cache)
    assert len(upstream.calls) == 2


async def test_registry_refresh_flag_is_separate_from_wait_refresh(
    upstream, monkeypatch
):
    """refresh waits for fresh data; only registry_refresh reaches upstream."""
    seen = {}

    async def catalog(name, *, transport=None, registry_refresh=False):
        seen[name] = registry_refresh
        return []

    cache = DiscoveryCache(fetch=catalog, clock=_Clock())
    await cache.get("deepseek", refresh=True, registry_refresh=True)
    assert seen["deepseek"] is True
    await cache.get("deepseek", refresh=True, registry_refresh=False)
    assert seen["deepseek"] is False
    # A default get never passes the manual-recheck flag either.
    await cache.get("deepseek", refresh=True)
    assert seen["deepseek"] is False


async def test_refresh_and_revalidate_never_serve_stale(upstream):
    """A waiting caller (refresh/revalidate) always lands fresh data.

    This is the frontend's loop guard: only a plain stale serve carries
    ``stale=True``; anything that joined a flight returns the snapshot the
    flight produced, which is never stale.
    """
    clock = _Clock()
    cache = DiscoveryCache(clock=clock)
    assert (await cache.get("deepseek", transport=upstream.transport)).stale is False

    # Expire; the stale serve arms the background refresh; a refresh=True
    # caller joins it while it is still in flight.
    upstream.model = "m2"
    clock.now += DISCOVERY_TTL_SECONDS + 1
    upstream.gate = asyncio.Event()
    stale = await cache.get("deepseek", transport=upstream.transport)
    assert stale.stale is True
    joined = asyncio.create_task(
        cache.get("deepseek", refresh=True, transport=upstream.transport)
    )
    # The joiner's flight decision must happen before the gate opens, or
    # the background flight could land first and the joiner would refetch.
    await _wait_until_tasks_pass_flight_decision(cache, [joined])
    upstream.gate.set()
    fresh = await joined
    assert fresh.stale is False
    assert [m.id for m in fresh.models] == ["m2"]

    # Same for the automatic-client flag combination the route sends.
    upstream.model = "m3"
    clock.now += DISCOVERY_TTL_SECONDS + 1
    upstream.gate = asyncio.Event()
    assert (await cache.get("deepseek", transport=upstream.transport)).stale is True
    joined = asyncio.create_task(
        cache.get(
            "deepseek",
            refresh=True,
            registry_refresh=False,
            transport=upstream.transport,
        )
    )
    await _wait_until_tasks_pass_flight_decision(cache, [joined])
    upstream.gate.set()
    fresh = await joined
    assert fresh.stale is False
    assert [m.id for m in fresh.models] == ["m3"]
    assert len(upstream.calls) == 3


async def test_repeated_expiry_rearms_the_background_refresh(upstream):
    """Every TTL expiry serves stale and revalidates — not just the first.

    The refreshing set is scoped to the in-flight task, so a landed (or
    failed) refresh must release the name for the next expiry to rearm.
    """
    clock = _Clock()
    cache = DiscoveryCache(clock=clock)
    await cache.get("deepseek", transport=upstream.transport)
    for expected in ("m2", "m3"):
        upstream.model = expected
        clock.now += DISCOVERY_TTL_SECONDS + 1
        stale = await cache.get("deepseek", transport=upstream.transport)
        assert stale.stale is True
        await _drain_background_refreshes(cache)
        fresh = await cache.get("deepseek", transport=upstream.transport)
        assert [m.id for m in fresh.models] == [expected]
        assert fresh.stale is False
    assert len(upstream.calls) == 3


class TestPackageBackends:
    """kt-claude-code / kt-agy style backends: slow handshakes, presets."""

    # The CatalogProvider below suggests this preset for its model; a tuple
    # rides along so the JSON round trip has to adapt nested types.
    PACKAGE_PRESET = {
        "context_window": 1000000,
        "reasoning_effort": "high",
        "variation_groups": {"speed": {"fast": {"service_tier": "priority"}}},
        "extra_body": {
            "thinking": {"type": "enabled", "budget_tokens": 8192},
            "tags": ("tools", "vision"),
        },
    }

    def _install(self, home):
        """A model_discovery package backend whose catalog suggests a preset."""
        source = (
            PROVIDER_SOURCE
            + "\nfrom kohakuterrarium.llm.discovery import DiscoveredModel\n\n\n"
            + "class CatalogProvider(EchoProvider):\n"
            + "    @classmethod\n"
            + "    async def discover_models(cls, backend):\n"
            + "        return [DiscoveredModel(\n"
            + "            id='claude-opus-4-6',\n"
            + "            name='Opus',\n"
            + "            max_context=200000,\n"
            + "            max_output=32000,\n"
            + "            input_modalities=('text', 'image'),\n"
            + "            preset=json.loads(PRESET_JSON),\n"
            + "        )]\n"
        )
        # json.dumps renders the tuple as a list, which is exactly what a
        # real package would hand over after reading its own config file.
        preset_json = json.dumps(self.PACKAGE_PRESET)
        source = f"import json\nPRESET_JSON = {preset_json!r}\n" + source
        return install_backend_package(
            home,
            "pkg",
            [
                dict(
                    echo_backend(name="agypkg", model_discovery=True),
                    **{"class": "CatalogProvider"},
                )
            ],
            source=source,
        )

    async def test_package_preset_round_trips_through_disk(self, kt_home):
        """A package DiscoveredModel's nested preset survives a restart.

        The disk copy is JSON, so a tuple anywhere in the suggestion comes
        back as a list and every dict stays a dict — exactly what the
        package suggested, in plain JSON types. The slow package
        handshake runs once; the restart serves from disk.
        """
        self._install(kt_home)
        cache = DiscoveryCache(clock=_Clock())
        first = await cache.get("agypkg")
        assert [m.id for m in first.models] == ["claude-opus-4-6"]
        # The preset arrived through json.loads: the tuple is a list here.
        assert first.models[0].preset == {
            **self.PACKAGE_PRESET,
            "extra_body": {
                "thinking": {"type": "enabled", "budget_tokens": 8192},
                "tags": ["tools", "vision"],
            },
        }

        restarted = DiscoveryCache(clock=_Clock())
        served = await restarted.get("agypkg")
        model = served.models[0]
        assert model.id == "claude-opus-4-6"
        assert model.preset is not None
        assert model.preset == first.models[0].preset
        assert type(model.preset["variation_groups"]) is dict
        assert type(model.preset["extra_body"]) is dict
        assert type(model.preset["extra_body"]["thinking"]) is dict
        assert type(model.preset["extra_body"]["tags"]) is list
        assert model.input_modalities == ("text", "image")
        assert served.stale is False

        # The disk file is plain JSON with the backend name inside.
        payload = json.loads(disk_path("agypkg").read_text(encoding="utf-8"))
        assert payload["name"] == "agypkg"
        assert payload["models"][0]["preset"]["reasoning_effort"] == "high"

    async def test_package_discovery_never_touches_models_dev(
        self, kt_home, monkeypatch
    ):
        """Kind 'package' consults neither the registry nor a prefetch."""
        import kohakuterrarium.llm.discovery as discovery_module

        registry_calls = {"n": 0}

        async def guarded_load_index(transport=None, *, refresh=False):
            registry_calls["n"] += 1
            return {}

        monkeypatch.setattr(discovery_module, "load_index", guarded_load_index)

        self._install(kt_home)
        clock = _Clock()
        cache = DiscoveryCache(clock=clock)
        snapshot = await cache.get("agypkg")
        assert [m.id for m in snapshot.models] == ["claude-opus-4-6"]
        assert registry_calls["n"] == 0

        # The background refresh path must not consult it either.
        clock.now += DISCOVERY_TTL_SECONDS + 1
        stale = await cache.get("agypkg")
        assert stale.stale is True
        await _drain_background_refreshes(cache)
        assert registry_calls["n"] == 0

    async def test_package_rows_gain_no_speed_group_or_preset_extra(self, kt_home):
        """Package suggestions pass through without speed/preset decoration.

        Package models have no registry speed tiers, so ``_add_speed_group``
        adds nothing; the draft carries exactly the package's suggestion
        merged with its reported limits.
        """
        from kohakuterrarium.llm.presets.drafts import catalog_rows

        self._install(kt_home)
        cache = DiscoveryCache(clock=_Clock())
        snapshot = await cache.get("agypkg")
        rows = catalog_rows("agypkg", list(snapshot.models))
        (row,) = rows
        preset = row["preset"]
        # No speed group appeared, and the package's own fields survived.
        assert "variation_groups" not in preset or preset["variation_groups"] == {
            "speed": {"fast": {"service_tier": "priority"}}
        }
        assert preset["reasoning_effort"] == "high"
        assert preset["context_window"] == 1_000_000
        # The row's metadata is the package's own report, unchanged.
        assert row["id"] == "claude-opus-4-6"
        assert row["context_window"] == 200000
        assert row["registry_fields"] == []


async def test_joined_refresh_triggers_the_manual_registry_recheck(monkeypatch):
    """A user refresh joining an automatic fetch still rechecks models.dev.

    The joiner must not start a second upstream fetch: the manual
    recheck is kicked directly, bounded by the registry's own window,
    backoff and single-flight.
    """
    save_api_key("deepseek", "key-one")
    seen = {"calls": [], "registry_flags": []}
    rechecks = {"calls": 0, "refresh": []}
    started = asyncio.Event()
    fetch_gate = asyncio.Event()  # released only after the joiner decides
    recheck_started = asyncio.Event()

    async def fetch(name, *, transport=None, registry_refresh=False):
        seen["calls"].append(name)
        seen["registry_flags"].append(registry_refresh)
        started.set()
        await fetch_gate.wait()
        return [DiscoveredModel(id="m1")]

    original_load_index = model_registry.load_index

    async def spy_load_index(transport=None, *, refresh=False):
        rechecks["calls"] += 1
        rechecks["refresh"].append(refresh)
        recheck_started.set()
        return {}

    monkeypatch.setattr(model_registry, "load_index", spy_load_index)

    cache = DiscoveryCache(fetch=fetch, clock=_Clock())
    # An automatic load (no registry_refresh) is in flight.
    auto = asyncio.ensure_future(cache.get("deepseek"))
    await asyncio.wait_for(started.wait(), timeout=5)
    # A user refresh joins it instead of fetching a second time.
    user = asyncio.create_task(
        cache.get("deepseek", refresh=True, registry_refresh=True)
    )
    # The joiner must decide before the flight can land.
    await _wait_until_tasks_pass_flight_decision(cache, [user])
    fetch_gate.set()
    served = await user
    await asyncio.wait_for(auto, timeout=5)
    assert served.stale is False
    assert seen["calls"] == ["deepseek"], "the joiner must not refetch"
    # The manual recheck was kicked with the refresh flag.
    await asyncio.wait_for(recheck_started.wait(), timeout=5)
    assert rechecks["calls"] == 1
    assert rechecks["refresh"] == [True]
    assert cache._manual_recheck == set()
    monkeypatch.setattr(model_registry, "load_index", original_load_index)


async def test_automatic_spawn_never_arms_the_manual_recheck(upstream, monkeypatch):
    """Background refreshes alone keep registry_refresh off (1 h window)."""
    seen = {"flags": []}
    cache = DiscoveryCache(clock=_Clock())
    original_fetch = cache._fetch

    async def spy(name, *, transport=None, registry_refresh=False):
        seen["flags"].append(registry_refresh)
        return await original_fetch(
            name, transport=transport, registry_refresh=registry_refresh
        )

    monkeypatch.setattr(cache, "_fetch", spy)
    # Warm the memory entry, then expire it to arm a background refresh.
    first = await cache.get("deepseek", transport=upstream.transport)
    assert first.stale is False
    assert seen["flags"] == [False]
    seen["flags"].clear()
    clock = _Clock()
    clock.now += DISCOVERY_TTL_SECONDS + 1
    cache2 = DiscoveryCache(clock=clock)
    cache2._entries["deepseek"] = cache._entries["deepseek"]
    cache2._fetch = spy
    stale = await cache2.get("deepseek", transport=upstream.transport)
    assert stale.stale is True
    await _drain_background_refreshes(cache2)
    assert seen["flags"] == [False], "no registry recheck without a user refresh"
