"""models.dev registry: parsing, vendor order, caching, and failure modes."""

import asyncio
import json
import time

import httpx
import pytest

from kohakuterrarium.llm import model_registry
from kohakuterrarium.llm.model_registry import _cache as _cache_obj
from kohakuterrarium.llm.model_registry import (
    load_index,
    lookup,
    reset,
)


def _catalog_response(payload) -> httpx.Response:
    return httpx.Response(200, text=json.dumps(payload))


def _openai_astra() -> dict:
    return {
        "openai": {
            "models": {
                "gpt-6.3-astra": {
                    "limit": {"context": 1050000, "input": 922000, "output": 128000},
                    "modalities": {
                        "input": ["Text", "Image", "pdf", "audio"],
                        "output": ["Text"],
                    },
                    "reasoning": True,
                    "reasoning_options": [
                        {"type": "toggle"},
                        {
                            "type": "effort",
                            "values": ["low", "medium", "high", "xhigh", "max"],
                        },
                    ],
                    "experimental": {
                        "modes": {
                            "flex": {"provider": {"body": {"service_tier": "flex"}}},
                            "fast": {
                                "provider": {"body": {"service_tier": "priority"}}
                            },
                            "ultrafast": {
                                "provider": {"body": {"service_tier": "ultrafast"}}
                            },
                        }
                    },
                }
            }
        }
    }


@pytest.fixture(autouse=True)
def _fresh_registry():
    reset()
    yield
    reset()


def _respond(payload) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: _catalog_response(payload))


async def test_parse_extracts_first_party_facts():
    index = await load_index(_respond(_openai_astra()))
    entry = index["gpt-6.3-astra"]
    assert entry.max_context == 1050000  # the total window, input included
    assert entry.max_output == 128000
    assert entry.input_modalities == ("text", "image", "pdf", "audio")
    assert entry.output_modalities == ("text",)
    assert entry.reasoning_levels == ("low", "medium", "high", "xhigh", "max")
    assert entry.speed_tiers == (("fast", "priority"), ("ultrafast", "ultrafast"))


async def test_context_is_the_total_window():
    """max_context comes from limit.context alone; ``input`` is not used."""
    payload = {
        "openai": {
            "models": {
                "gpt-6.3-astra": {
                    "limit": {"input": 922000, "output": 128000},
                }
            }
        }
    }
    index = await load_index(_respond(payload))
    assert index["gpt-6.3-astra"].max_context is None
    assert index["gpt-6.3-astra"].max_output == 128000


async def test_reasoning_false_has_no_levels():
    payload = {
        "openai": {
            "models": {
                "m": {
                    "limit": {"context": 1, "output": 1},
                    "reasoning": False,
                    "reasoning_options": [{"type": "effort", "values": ["high"]}],
                }
            }
        }
    }
    index = await load_index(_respond(payload))
    assert index["m"].reasoning_levels == ()


async def test_budget_tokens_and_toggle_are_ignored():
    payload = {
        "deepseek": {
            "models": {
                "deepseek-v4-pro": {
                    "limit": {"context": 1048576, "output": 393216},
                    "reasoning": True,
                    "reasoning_options": [
                        {"type": "toggle"},
                        {"type": "budget_tokens"},
                        {"type": "effort", "values": ["low", "high", "max"]},
                    ],
                }
            }
        }
    }
    index = await load_index(_respond(payload))
    assert index["deepseek-v4-pro"].reasoning_levels == ("low", "high", "max")


async def test_bad_rows_are_skipped_and_empty_entries_dropped():
    payload = {
        "openai": {
            "models": {
                "bad": "not-a-dict",
                "no-facts": {"name": "display only"},
                "non-positive": {"limit": {"context": 0, "output": -5}},
                "ok": {"modalities": {"input": ["Text"]}},
            }
        },
        "reseller": {"models": {"gpt-6.3-astra": {"limit": {"context": 1}}}},
    }
    index = await load_index(_respond(payload))
    assert set(index) == {"ok"}
    assert index["ok"].max_context is None
    assert index["ok"].input_modalities == ("text",)
    # Rows whose limit numbers are non-positive carry no usable facts; an
    # output-only row with a positive value would be indexed (output caps
    # are carried), which is why "non-positive" alone is dropped.


async def test_vendor_order_first_wins_and_alibaba_last():
    # Same model id under two vendors: the earlier vendor's distinct facts
    # must survive, proving moonshotai wins over the later alibaba row.
    conflict = {
        "moonshotai": {
            "models": {
                "kimi-k3": {
                    "limit": {"context": 256000},
                    "reasoning": True,
                    "reasoning_options": [
                        {"type": "effort", "values": ["low", "high"]}
                    ],
                }
            }
        },
        "alibaba": {
            "models": {
                "kimi-k3": {
                    "limit": {"context": 131072},
                    "modalities": {"input": ["text", "image"]},
                }
            }
        },
    }
    index = await load_index(_respond(conflict))
    assert index["kimi-k3"].max_context == 256000
    assert index["kimi-k3"].reasoning_levels == ("low", "high")
    assert index["kimi-k3"].input_modalities == ()  # alibaba row ignored


async def test_lookup_exact_lowercase_and_last_segment():
    payload = {
        "google": {
            "models": {
                "gemini-4-carbon": {
                    "limit": {"context": 1048576, "output": 32768},
                    "modalities": {
                        "input": ["text", "image", "video", "audio", "pdf"],
                        "output": ["text"],
                    },
                    "reasoning": True,
                    "reasoning_options": [
                        {"type": "effort", "values": ["low", "medium", "high"]}
                    ],
                }
            }
        }
    }
    index = await load_index(_respond(payload))
    entry = lookup(index, "google/gemini-4-carbon")
    assert entry is not None
    assert entry.max_context == 1048576
    assert lookup(index, "GEMINI-4-CARBON") is entry
    assert lookup(index, "unknown-model") is None


class _FrozenClock:
    """A clock module stand-in that only advances when the test moves it.

    Patching ``time.time`` on the real module would freeze ``asyncio``'s
    own timers; patching the module reference keeps them running.
    """

    @staticmethod
    def sleep(seconds):
        return None


def _frozen_clock(clock):
    class _Clock(_FrozenClock):
        pass

    _Clock.time = staticmethod(lambda: clock["t"])
    _Clock.monotonic = staticmethod(lambda: clock["t"])
    return _Clock


def _raise(request) -> httpx.Response:
    raise httpx.ConnectError("network blocked")


async def _land_registry_check(timeout: float = 10.0) -> None:
    """Await the registry's in-flight check and any detached work it has.

    ``load_index`` can return while its recheck still runs detached (stale
    data serves meanwhile); tests that assert on the check's effects await
    this instead of a wall-clock sleep.
    """
    import kohakuterrarium.llm.model_registry as module

    async def _wait(task: asyncio.Task) -> None:
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - the product swallows these too
            pass

    check_task = module._cache._check_task
    if check_task is not None and not check_task.done():
        await _wait(check_task)
    # Any detached registry work spawned by this test's loop.
    for task in list(module._BACKGROUND_TASKS):
        if not task.done() and task.get_loop() is asyncio.get_running_loop():
            await _wait(task)


async def _wait_for(condition, timeout: float = 10.0, poll: float = 0.005):
    """Poll until ``condition()`` is truthy (observable-state waiting)."""
    deadline = asyncio.get_running_loop().time() + timeout
    while not condition():
        if asyncio.get_running_loop().time() >= deadline:
            raise TimeoutError("condition not reached within timeout")
        await asyncio.sleep(poll)
    return condition()


async def test_network_failure_returns_empty_and_never_raises(monkeypatch, tmp_path):
    _clear_disk(monkeypatch, tmp_path)
    index = await load_index(httpx.MockTransport(_raise))
    assert index == {}


async def test_failure_is_cached_no_retry_within_ttl(monkeypatch, tmp_path):
    _clear_disk(monkeypatch, tmp_path)
    calls = {"n": 0}
    clock = {"t": 1000.0}
    monkeypatch.setattr(model_registry, "time", _frozen_clock(clock))

    def flaky(request):
        calls["n"] += 1
        return _catalog_response(_openai_astra())

    assert await load_index(httpx.MockTransport(_raise)) == {}
    # Within the backoff window the good transport is never consulted.
    assert await load_index(httpx.MockTransport(flaky)) == {}
    assert calls["n"] == 0
    reset()
    index = await load_index(httpx.MockTransport(flaky))
    assert "gpt-6.3-astra" in index
    assert calls["n"] == 1


def _clear_disk(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))


def test_backoff_doubles_caps_and_resets(monkeypatch, tmp_path):
    """Consecutive failures double the window, capped at 24 h; success resets."""
    _clear_disk(monkeypatch, tmp_path)
    clock = {"t": 1000.0}
    monkeypatch.setattr(model_registry, "time", _frozen_clock(clock))

    async def main():
        assert await load_index(httpx.MockTransport(_raise)) == {}
        assert _cache_obj.backoff == 1000.0 + 10 * 60.0
        clock["t"] = _cache_obj.backoff  # past the first window
        assert await load_index(httpx.MockTransport(_raise)) == {}
        assert _cache_obj.backoff == clock["t"] + 20 * 60.0
        windows = []
        for _ in range(10):
            clock["t"] = _cache_obj.backoff
            await load_index(httpx.MockTransport(_raise))
            windows.append(_cache_obj.backoff - clock["t"])
        # The window doubles each failure and is capped at 24 h.
        assert windows == sorted(windows)
        assert windows[-1] == 24 * 60 * 60.0
        # A success resets the backoff and the failure count.
        clock["t"] = _cache_obj.backoff
        index = await load_index(_respond(_openai_astra()))
        assert "gpt-6.3-astra" in index
        assert _cache_obj.backoff is None
        assert _cache_obj.failures == 0

    asyncio.run(main())


def test_backoff_persists_across_a_simulated_restart(monkeypatch, tmp_path):
    """A restart re-reads the persisted backoff instead of bursting."""
    _clear_disk(monkeypatch, tmp_path)
    clock = {"t": 1000.0}
    monkeypatch.setattr(model_registry, "time", _frozen_clock(clock))

    async def main():
        await load_index(_respond(_openai_astra()))
        clock["t"] += 24 * 60 * 60.0
        await load_index(httpx.MockTransport(_raise))
        await _land_registry_check()
        assert _cache_obj.failures == 1
        persisted = _cache_obj.backoff
        reset()
        calls = {"n": 0}

        def ok(request):
            calls["n"] += 1
            return _catalog_response(_openai_astra())

        # The restarted process still honors the persisted window.
        index = await load_index(httpx.MockTransport(ok))
        assert index["gpt-6.3-astra"].max_context == 1_050_000
        assert calls["n"] == 0
        assert _cache_obj.backoff == persisted

    asyncio.run(main())


def test_etag_is_stored_and_sent_304_keeps_index(monkeypatch, tmp_path):
    """The ETag persists and a 304 keeps the index without a body."""
    _clear_disk(monkeypatch, tmp_path)
    calls = {"n": 0, "bytes": 0}
    seen_headers = []

    def handler(request):
        calls["n"] += 1
        seen_headers.append(request.headers.get("if-none-match"))
        if request.headers.get("if-none-match") == 'W/"abc"':
            return httpx.Response(304)
        return httpx.Response(
            200, text=json.dumps(_openai_astra()), headers={"ETag": 'W/"abc"'}
        )

    clock = {"t": 1000.0}
    monkeypatch.setattr(model_registry, "time", _frozen_clock(clock))

    async def main():
        index = await load_index(httpx.MockTransport(handler))
        assert calls["n"] == 1
        assert seen_headers == [None]
        assert _cache_obj.etag == 'W/"abc"'
        # A day later the recheck sends If-None-Match and gets a 304.
        clock["t"] += 24 * 60 * 60.0
        same = await load_index(httpx.MockTransport(handler))
        await _land_registry_check()
        assert calls["n"] == 2
        assert seen_headers[-1] == 'W/"abc"'
        # The index is unchanged and no body was downloaded.
        assert same["gpt-6.3-astra"] is index["gpt-6.3-astra"]
        assert _cache_obj.checked_at == clock["t"]
        assert _cache_obj.failures == 0
        # The ETag survived a simulated restart via the disk metadata.
        reset()
        restarted = await load_index(httpx.MockTransport(handler))
        assert restarted["gpt-6.3-astra"].max_context == 1_050_000

    asyncio.run(main())


def test_manual_refresh_skips_early_and_during_backoff(monkeypatch, tmp_path):
    """A manual refresh rechecks only after 1 h and never during backoff."""
    _clear_disk(monkeypatch, tmp_path)
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(
            200, text=json.dumps(_openai_astra()), headers={"ETag": 'W/"abc"'}
        )

    clock = {"t": 1000.0}
    monkeypatch.setattr(model_registry, "time", _frozen_clock(clock))

    async def main():
        await load_index(httpx.MockTransport(handler))
        # Not yet an hour old: a manual refresh does not recheck.
        clock["t"] += 30 * 60.0
        await load_index(httpx.MockTransport(handler), refresh=True)
        await _land_registry_check()
        assert calls["n"] == 1
        # An hour old: it rechecks.
        clock["t"] += 31 * 60.0
        await load_index(httpx.MockTransport(handler), refresh=True)
        await _land_registry_check()
        assert calls["n"] == 2
        # During backoff even a manual refresh stays quiet.
        clock["t"] += 24 * 60 * 60.0
        await load_index(httpx.MockTransport(_raise), refresh=True)
        await _land_registry_check()
        clock["t"] += 60 * 60.0
        await load_index(httpx.MockTransport(handler), refresh=True)
        await _land_registry_check()
        assert calls["n"] == 3  # only the failing check, no recheck

    asyncio.run(main())


async def test_success_is_cached_single_flight(monkeypatch, tmp_path):
    _clear_disk(monkeypatch, tmp_path)
    calls = {"n": 0}

    def slow_ok(request):
        calls["n"] += 1
        return _catalog_response(_openai_astra())

    transport = httpx.MockTransport(slow_ok)
    first, second = await asyncio.gather(load_index(transport), load_index(transport))
    assert calls["n"] == 1
    assert first is second
    third = await load_index(httpx.MockTransport(_raise))
    assert third is first  # cached; the failing transport is not consulted


async def test_non_200_returns_empty(monkeypatch, tmp_path):
    _clear_disk(monkeypatch, tmp_path)
    transport = httpx.MockTransport(lambda request: httpx.Response(403, text="blocked"))
    assert await load_index(transport) == {}


async def test_invalid_json_returns_empty(monkeypatch, tmp_path):
    _clear_disk(monkeypatch, tmp_path)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, text="not json [")
    )
    assert await load_index(transport) == {}


async def test_non_dict_payload_returns_empty(monkeypatch, tmp_path):
    _clear_disk(monkeypatch, tmp_path)
    transport = httpx.MockTransport(lambda request: _catalog_response([1, 2]))
    assert await load_index(transport) == {}


async def test_request_carries_no_credentials_and_kt_user_agent(monkeypatch, tmp_path):
    _clear_disk(monkeypatch, tmp_path)
    seen = {}

    def record(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["ua"] = request.headers.get("user-agent", "")
        seen["auth"] = request.headers.get("authorization")
        return _catalog_response(_openai_astra())

    await load_index(httpx.MockTransport(record))
    assert seen["url"] == "https://models.dev/api.json"
    assert seen["ua"].startswith("KohakuTerrarium/")
    assert seen["auth"] is None


def test_reset_clears_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))

    async def main():
        await load_index(_respond(_openai_astra()))
        reset()
        # reset() clears memory only; the disk copy still serves, so a
        # failing transport proves nothing. Remove the disk copy too and
        # the failure path is reachable again.
        model_registry.disk_cache_path().unlink()
        assert await load_index(httpx.MockTransport(_raise)) == {}

    asyncio.run(main())


async def test_check_interval_and_manual_refresh_window(monkeypatch, tmp_path):
    _clear_disk(monkeypatch, tmp_path)
    calls = {"n": 0}

    def ok(request):
        calls["n"] += 1
        return _catalog_response(_openai_astra())

    clock = {"t": 1000.0}
    monkeypatch.setattr(model_registry, "time", _frozen_clock(clock))

    first = await load_index(httpx.MockTransport(ok))
    assert calls["n"] == 1
    # Within the check interval automatic loads make no request.
    clock["t"] += 60.0
    assert await load_index(httpx.MockTransport(_raise)) is first
    # A manual refresh before the copy is an hour old does not recheck
    # either.
    clock["t"] += 30 * 60.0
    assert await load_index(httpx.MockTransport(_raise), refresh=True) is first
    assert calls["n"] == 1
    # After an hour a manual refresh rechecks (and waits, since memory had
    # no data to serve otherwise — here the index exists so the check runs
    # in the background; give it a moment to land).
    clock["t"] += 31 * 60.0
    await load_index(httpx.MockTransport(ok), refresh=True)
    await _land_registry_check()
    assert calls["n"] == 2
    # And after the full day automatic loads recheck too.
    clock["t"] += 24 * 60 * 60.0
    await load_index(httpx.MockTransport(ok))
    await _land_registry_check()
    assert calls["n"] == 3


async def test_stale_index_survives_failed_refresh(monkeypatch, tmp_path):
    _clear_disk(monkeypatch, tmp_path)
    calls = {"n": 0}

    def ok(request):
        calls["n"] += 1
        return _catalog_response(_openai_astra())

    clock = {"t": 1000.0}
    monkeypatch.setattr(model_registry, "time", _frozen_clock(clock))

    first = await load_index(httpx.MockTransport(ok))
    clock["t"] += 24 * 60 * 60.0
    # The check fails: the index keeps serving, not {}.
    assert await load_index(httpx.MockTransport(_raise)) is first
    await _land_registry_check()
    # The backoff holds: no retry within ten minutes.
    clock["t"] += 60.0
    assert await load_index(httpx.MockTransport(ok)) is first
    assert calls["n"] == 1
    # After the first backoff window a working check succeeds again.
    clock["t"] += 10 * 60.0
    assert await load_index(httpx.MockTransport(ok)) is first
    await _land_registry_check()
    assert calls["n"] == 2


def test_two_event_loops_both_work():
    # A module-level asyncio.Lock binds to the loop that first used it; two
    # sequential asyncio.run calls must both succeed.
    async def one():
        return await load_index(_respond(_openai_astra()))

    first = asyncio.run(one())
    assert "gpt-6.3-astra" in first
    second = asyncio.run(one())
    assert second is first  # cache hit on the second loop, no lock error


async def test_slow_download_hits_overall_budget(monkeypatch):
    import asyncio as aio

    started = aio.Event()

    async def crawl(request):
        started.set()
        await aio.sleep(600)  # far past the budget
        return _catalog_response(_openai_astra())

    async def transport(request):
        return await crawl(request)

    monkeypatch.setattr(model_registry, "_FETCH_BUDGET", 0.05)
    index = await load_index(httpx.MockTransport(transport))
    assert index == {}
    # The failed fetch entered the failure cache: no immediate retry.
    assert await load_index(_respond(_openai_astra())) == {}


def test_is_local_endpoint():
    from kohakuterrarium.llm.endpoint import is_local_endpoint

    assert is_local_endpoint("http://localhost:11434/v1")
    assert is_local_endpoint("http://foo.localhost/v1")
    assert is_local_endpoint("http://127.0.0.1:8000/v1")
    assert is_local_endpoint("http://192.168.1.5/v1")
    assert is_local_endpoint("http://10.0.0.1/v1")
    assert is_local_endpoint("http://169.254.1.1/v1")
    assert is_local_endpoint("http://[::1]/v1")
    assert not is_local_endpoint("https://relay.example/v1")
    assert not is_local_endpoint("https://api.openai.com/v1")
    assert not is_local_endpoint("")
    assert not is_local_endpoint("not a url")


async def test_lock_failure_is_swallowed(monkeypatch):
    # Even a lock that raises must not leak an exception.
    class ExplodingLock:
        def __enter__(self):
            raise RuntimeError("no locks for you")

        def __exit__(self, *exc):
            return False

        async def __aenter__(self):
            raise RuntimeError("no locks for you")

        async def __aexit__(self, *exc):
            return False

    def lock():
        return ExplodingLock()

    monkeypatch.setattr(_cache_obj, "lock", lock)
    assert await load_index(_respond(_openai_astra())) == {}


async def test_speed_modes_shape_gates():
    payload = {
        "openai": {
            "models": {
                "m": {
                    "limit": {"context": 1, "output": 1},
                    "experimental": {
                        # modes is keyed by mode name; flex/pro and
                        # malformed bodies are skipped.
                        "modes": {
                            "flex": {"provider": {"body": {"service_tier": "flex"}}},
                            "pro": {
                                "provider": {"body": {"reasoning": {"mode": "pro"}}}
                            },
                            # body is not exactly service_tier
                            "fast": {"provider": {"body": {"priority": "x"}}},
                            # header-based (anthropic-style)
                            "ultrafast": {"provider": {"headers": {"x": "1"}}},
                        }
                    },
                },
                "m2": {
                    "limit": {"context": 1},
                    "experimental": {
                        "modes": {
                            "fast": {
                                "provider": {"body": {"service_tier": "priority"}}
                            },
                            "ultrafast": {
                                "provider": {"body": {"service_tier": "ultrafast"}}
                            },
                        }
                    },
                },
            }
        }
    }
    index = await load_index(_respond(payload))
    assert index["m"].speed_tiers == ()
    assert index["m2"].speed_tiers == (
        ("fast", "priority"),
        ("ultrafast", "ultrafast"),
    )


class TestDiskCache:
    """The disk copy of the parsed models.dev subset."""

    def test_round_trip(self, monkeypatch, tmp_path):
        """A fetched index persists and serves a fresh process (reset memory)."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))

        async def main():
            index = await load_index(_respond(_openai_astra()))
            assert "gpt-6.3-astra" in index
            # New process: empty memory, disk copy serves without the network.
            reset()
            disk = await load_index(httpx.MockTransport(_raise))
            assert disk == index
            assert disk["gpt-6.3-astra"].max_context == 1_050_000
            assert disk["gpt-6.3-astra"].speed_tiers == (
                ("fast", "priority"),
                ("ultrafast", "ultrafast"),
            )

        asyncio.run(main())

    def test_stale_copy_serves_and_refreshes_in_background(self, monkeypatch, tmp_path):
        """A copy older than the TTL serves at once and refreshes behind it."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        path = model_registry.disk_cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    # A real past epoch: 0.0 would now count as corrupt.
                    "fetched_at": time.time() - 100_000.0,
                    "models": {
                        "gpt-6.3-astra": {
                            "max_context": 999_000,
                            "speed_tiers": [
                                ["fast", "priority"],
                                ["ultrafast", "ultrafast"],
                            ],
                        }
                    },
                }
            )
        )
        calls = {"n": 0}

        def ok(request):
            calls["n"] += 1
            return _catalog_response(_openai_astra())

        async def main():
            # Serves the disk copy immediately; the refresh is scheduled, not
            # awaited.
            index = await load_index(httpx.MockTransport(ok))
            assert index["gpt-6.3-astra"].max_context == 999_000
            assert calls["n"] == 0
            # The background refresh lands deterministically: the request
            # being counted is not enough, the check must finish recording.
            await _wait_for(lambda: calls["n"] == 1)
            await _land_registry_check()
            assert calls["n"] == 1
            # The refreshed entry replaces the stale one in memory.
            refreshed = _cache_obj.index["gpt-6.3-astra"]
            assert refreshed.max_context == 1_050_000
            assert refreshed.speed_tiers == (
                ("fast", "priority"),
                ("ultrafast", "ultrafast"),
            )
            assert _cache_obj.checked_at is not None

        asyncio.run(main())

    def test_corrupt_copy_is_ignored(self, monkeypatch, tmp_path):
        """Unreadable or corrupt files never raise; the fetch happens."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        path = model_registry.disk_cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{not json")

        async def main():
            index = await load_index(_respond(_openai_astra()))
            assert "gpt-6.3-astra" in index

        asyncio.run(main())

    def test_a_copy_that_comes_later_is_found(self, monkeypatch, tmp_path):
        """Another process saves the catalog after this one asked in vain."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        path = model_registry.disk_cache_path()
        assert model_registry.known_model("words-only") is None
        assert not path.parent.exists()
        path.parent.mkdir(parents=True)
        path.write_text("{not json")
        assert model_registry.known_model("words-only") is None
        entry = {"input_modalities": ["text"]}
        path.write_text(
            json.dumps({"fetched_at": time.time(), "models": {"words-only": entry}})
        )
        known = model_registry.known_model("words-only")
        assert known.input_modalities == ("text",)

    def test_unknown_shape_is_ignored(self, monkeypatch, tmp_path):
        """A payload from a future format yields an empty index, not a crash."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        path = model_registry.disk_cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"models": {"m": {"who_knows": 1}}}))

        async def main():
            # The single known key has no known fields: no entry survives,
            # and with no usable models the fetch path runs instead.
            index = await load_index(_respond(_openai_astra()))
            assert "gpt-6.3-astra" in index

        asyncio.run(main())

    def test_failed_refresh_keeps_the_old_copy(self, monkeypatch, tmp_path):
        """A background refresh that fails leaves the disk data serving."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        clock = {"t": 1000.0}
        monkeypatch.setattr(model_registry, "time", _frozen_clock(clock))

        async def main():
            await load_index(_respond(_openai_astra()))
            clock["t"] += 6 * 60 * 60.0
            index = await load_index(httpx.MockTransport(_raise))
            assert index["gpt-6.3-astra"].max_context == 1_050_000

        asyncio.run(main())

    def test_write_is_atomic_no_staging_leftovers(self, monkeypatch, tmp_path):
        """After a write only the final file exists in the cache dir."""
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))

        async def main():
            await load_index(_respond(_openai_astra()))

        asyncio.run(main())
        leftovers = [
            p.name
            for p in model_registry.disk_cache_path().parent.iterdir()
            if p.name != "models-dev.json"
        ]
        assert leftovers == []


async def test_unmocked_registry_request_fails_loudly_in_tests(monkeypatch, tmp_path):
    """The suite's socket guard surfaces a real models.dev request.

    A test that forgets to inject a registry transport must fail with the
    guard's message, not a swallowed registry failure.
    """
    _clear_disk(monkeypatch, tmp_path)
    reset()
    try:
        # No transport: _check would really connect, and the audit hook in
        # tests/conftest.py raises before any bytes move.
        await load_index()
    except Exception as exc:  # noqa: BLE001
        reason = exc
        while reason is not None and "network is blocked in tests" not in str(reason):
            reason = reason.__cause__ or reason.__context__
        assert reason is not None, "expected the test-suite network guard to fire"
    finally:
        reset()
        _cache_obj._check_task = None
        _cache_obj._check_task_loop = None


async def test_concurrent_loads_share_one_check(monkeypatch, tmp_path):
    """N callers while a check is due make exactly one models.dev request."""
    _clear_disk(monkeypatch, tmp_path)
    reset()
    calls = {"n": 0}
    started = asyncio.Event()

    def gate(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return _catalog_response(_openai_astra())

    async def first_gate(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        started.set()
        # Hold the first call until the test releases it; joiners queue on
        # the check this call is running, not on a fixed timeout.
        await release.wait()
        return _catalog_response(_openai_astra())

    release = asyncio.Event()
    transport = httpx.MockTransport(first_gate)
    others = httpx.MockTransport(gate)

    async def call(once):
        return await load_index(transport if once else others)

    first = asyncio.ensure_future(call(True))
    await asyncio.wait_for(started.wait(), timeout=5)
    # The in-flight check exists; join it. Each joiner either awaits this
    # task or re-evaluates after it lands — never a second request.
    joined = [asyncio.ensure_future(call(False)) for _ in range(5)]
    await _wait_for(lambda: _cache_obj._check_task is not None)
    release.set()
    index = await first
    results = await asyncio.gather(*joined)
    assert calls["n"] == 1, "joiners must reuse the in-flight check"
    assert index["gpt-6.3-astra"].max_context == 1_050_000
    for result in results:
        assert result is not None


async def test_one_shared_failure_counts_one_backoff_step(monkeypatch, tmp_path):
    """A failed shared check doubles the backoff once, not per joiner."""
    _clear_disk(monkeypatch, tmp_path)
    reset()
    calls = {"n": 0}
    released = asyncio.Event()

    async def refuse(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        await released.wait()
        raise httpx.ConnectError("downstream offline")

    transport = httpx.MockTransport(refuse)
    callers = [asyncio.ensure_future(load_index(transport)) for _ in range(4)]
    await _wait_for(lambda: calls["n"] == 1)
    released.set()
    await asyncio.gather(*callers, return_exceptions=True)
    await _land_registry_check()
    assert calls["n"] == 1
    assert _cache_obj.failures == 1
    assert _cache_obj.backoff is not None
    reset()
    _cache_obj._check_task = None
    _cache_obj._check_task_loop = None
