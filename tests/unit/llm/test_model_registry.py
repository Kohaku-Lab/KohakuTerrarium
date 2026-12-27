"""The facts of models.dev: what is read of them, and how seldom it is asked."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from kohakuterrarium.llm import model_registry
from kohakuterrarium.llm.model_registry import (
    disk_cache_path,
    known_model,
    load_index,
    lookup,
    reset,
)
from kohakuterrarium.llm.senses import senses_of
from tests.helpers.loop_tasks import background_work_done

MINUTE, HOUR, DAY = 60.0, 3600.0, 86400.0


def _sees_pictures(name):
    return senses_of(SimpleNamespace(model=name)).pictures


class Registry:
    """models.dev: counts the requests and answers what it is told to."""

    def __init__(self):
        self.requests = []
        self.failing = False
        self.gate = None
        self.payload = {"openai": {"models": {"m": {"limit": {"context": 1000}}}}}

    async def answer(self, request):
        self.requests.append(request)
        if self.gate:
            await self.gate.wait()
        if self.failing:
            raise httpx.ConnectError("no network")
        if request.headers.get("if-none-match") == '"1"':
            return httpx.Response(304)
        return httpx.Response(200, json=self.payload, headers={"ETag": '"1"'})

    @property
    def checks(self) -> int:
        """How often models.dev was asked; after a failure so is the copy of KT."""
        return sum(one.url.host == "models.dev" for one in self.requests)

    async def load(self, **options):
        """The size of the model as it is known, once every request has ended."""
        index = await load_index(httpx.MockTransport(self.answer), **options)
        await background_work_done()
        return index["m"].max_context if index else None


class Clock:
    now = 1_000_000.0

    def time(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    made = Clock()
    monkeypatch.setattr(model_registry, "time", made)
    return made


@pytest.fixture(autouse=True)
def registry(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    reset()
    yield Registry()
    reset()


def _modes(**bodies):
    modes = {name: {"provider": {"body": body}} for name, body in bodies.items()}
    return {"experimental": {"modes": modes}}


def _tier(name):
    return {"service_tier": name}


def _efforts(*values):
    return [{"type": "toggle"}, "junk", {"type": "effort", "values": list(values)}]


@pytest.mark.parametrize(
    "row, facts",
    [
        (
            {"limit": {"context": 1050000, "input": 922000, "output": 128000}},
            {"max_context": 1050000, "max_output": 128000},
        ),
        ({"limit": {"input": 9, "output": 5}}, {"max_context": None, "max_output": 5}),
        ({"limit": {"context": 0, "output": -5}}, None),
        ({"limit": {"context": True}}, None),
        ("not a row", None),
        ({"name": "nothing but a name"}, None),
        (
            {"modalities": {"input": ["Text", "pdf"], "output": ["Text"]}},
            {"input_modalities": ("text", "pdf"), "output_modalities": ("text",)},
        ),
        (
            {"reasoning": True, "reasoning_options": _efforts("Low", "max", "low")},
            {"reasoning_levels": ("low", "max")},
        ),
        ({"reasoning": False, "reasoning_options": _efforts("low")}, None),
        (
            _modes(
                flex=_tier("flex"), fast=_tier("priority"), ultrafast=_tier("ultrafast")
            ),
            {"speed_tiers": (("fast", "priority"), ("ultrafast", "ultrafast"))},
        ),
        (_modes(fast={"priority": "x"}, ultrafast={**_tier("u"), "more": 1}), None),
    ],
)
async def test_a_row_of_the_catalog(registry, row, facts):
    registry.payload = {"openai": {"models": {"m": row}}}
    transport = httpx.MockTransport(registry.answer)
    index = await load_index(transport)
    if facts is None:
        assert index == {}
        return
    assert {name: getattr(index["m"], name) for name in facts} == facts
    reset()  # read again from the disk
    registry.failing = True
    assert await load_index(transport) == index


async def test_the_maker_of_a_model_goes_before_those_who_host_it(registry):
    registry.payload = {
        "reseller": {"models": {"other": {"limit": {"context": 1}}}},
        "alibaba": {"models": {"kimi-k3": {"limit": {"context": 131072}}}},
        "moonshotai": {
            "models": {
                "kimi-k3": {
                    "limit": {"context": 256000},
                    "modalities": {"input": ["text"]},
                },
                "sees": {"modalities": {"input": ["text", "image"]}},
            }
        },
    }
    index = await load_index(httpx.MockTransport(registry.answer))
    assert set(index) == {"kimi-k3", "sees"}
    for name in ("kimi-k3", "KIMI-K3", "moonshotai/Kimi-K3"):
        assert lookup(index, name).max_context == known_model(name).max_context
        assert lookup(index, name).max_context == 256000
    assert lookup(index, "unknown") is None
    assert [_sees_pictures(n) for n in ("kimi-k3", "sees", "unknown", None)] == [
        *(False, True, True, True)
    ]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(403, text="blocked"),
        httpx.Response(200, text="not json ["),
        httpx.Response(200, json=[1, 2]),
    ],
)
async def test_an_answer_that_is_no_catalog(response):
    assert await load_index(httpx.MockTransport(lambda request: response)) == {}


async def test_it_is_asked_once_a_day_and_only_for_what_changed(registry, clock):
    assert await registry.load() == 1000
    request = registry.requests[0]
    assert str(request.url) == "https://models.dev/api.json"
    assert request.headers["user-agent"].startswith("KohakuTerrarium/")
    assert not {"authorization", "if-none-match"} & set(request.headers)
    for passed, by_the_user, asked in (
        (DAY - 1, False, 1),
        (1, False, 2),
        (HOUR - 1, True, 2),
        (1, True, 3),
        (DAY, False, 4),
    ):
        clock.now += passed
        assert await registry.load(refresh=by_the_user) == 1000
        assert len(registry.requests) == asked
        reset()  # a restart asks no more often
        assert await registry.load(refresh=by_the_user) == 1000
        assert len(registry.requests) == asked
    assert registry.requests[-1].headers["if-none-match"] == '"1"'


@pytest.mark.parametrize("known", [False, True])
async def test_after_a_failure_it_waits_twice_as_long(registry, clock, known):
    if known:
        await registry.load()
        clock.now += DAY
    registry.failing = True
    size = 1000 if known else None
    waits = [10, 20, 40, 80, 160, 320, 640, 1280, 1440, 1440]
    for wait in waits:
        asked = registry.checks
        assert await registry.load() == size
        assert registry.checks == asked + 1
        if known:
            reset()  # the wait outlives a restart
        clock.now += wait * MINUTE - 1
        assert await registry.load(refresh=True) == size
        assert registry.checks == asked + 1
        clock.now += 1
    registry.failing = False
    assert await registry.load() == (size or 1000)
    clock.now += DAY
    registry.failing = True
    await registry.load()
    clock.now += 10 * MINUTE
    asked = registry.checks
    await registry.load()
    assert registry.checks == asked + 1, "a success starts the waits anew"


@pytest.mark.parametrize("failing", [False, True])
async def test_all_who_need_it_at_once_share_one_request(registry, clock, failing):
    registry.failing, registry.gate = failing, asyncio.Event()
    transport = httpx.MockTransport(registry.answer)
    callers = [asyncio.create_task(load_index(transport)) for _ in range(5)]
    while not registry.requests:
        await asyncio.sleep(0.001)
    registry.gate.set()
    found = await asyncio.gather(*callers)
    assert all(index is found[0] or index == {} for index in found)
    assert registry.checks == 1
    if failing:
        clock.now += 10 * MINUTE  # one failure, one step
        await registry.load()
        assert registry.checks == 2


async def test_an_old_copy_answers_while_a_new_one_is_fetched(registry, clock):
    await registry.load()
    reset()
    clock.now += DAY
    disk_cache_path().write_text(
        disk_cache_path().read_text().replace('"etag": "\\"1\\""', '"etag": null')
    )
    registry.payload["openai"]["models"]["m"]["limit"]["context"] = 2000
    assert await registry.load() == 1000
    assert await registry.load() == 2000
    assert [path.name for path in disk_cache_path().parent.iterdir()] == [
        disk_cache_path().name
    ]


@pytest.mark.parametrize("copy", ["{not json", '{"models": {"m": {"who_knows": 1}}}'])
async def test_a_copy_that_cannot_be_read_is_fetched_again(registry, copy):
    disk_cache_path().parent.mkdir(parents=True, exist_ok=True)
    disk_cache_path().write_text(copy)
    assert await registry.load() == 1000


def test_a_copy_that_another_process_saves_later_is_found(clock):
    words_only = {
        "fetched_at": clock.now,
        "models": {"m": {"input_modalities": ["text"]}},
    }
    assert _sees_pictures("m")
    assert not disk_cache_path().parent.exists()
    disk_cache_path().parent.mkdir(parents=True)
    for copy, pictures in (("{not json", True), (json.dumps(words_only), False)):
        disk_cache_path().write_text(copy)
        assert _sees_pictures("m") is pictures


async def test_a_download_that_never_ends_is_given_up(registry, monkeypatch):
    monkeypatch.setattr(model_registry, "_FETCH_BUDGET", 0.05)
    registry.gate = asyncio.Event()
    assert await registry.load() is None


def test_every_event_loop_of_a_process_can_ask(registry):
    transport = httpx.MockTransport(registry.answer)
    first = asyncio.run(load_index(transport))
    assert first and asyncio.run(load_index(transport)) is first
