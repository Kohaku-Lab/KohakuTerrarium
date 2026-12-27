"""The lists of packages: which source answers, what is kept, which version is taken."""

import asyncio
import logging
import threading

import httpx
import pytest
import yaml
from packaging.version import Version

from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.packages.marketplace.types import (
    IncompatibleFrameworkError,
    InvalidSpecError,
    MarketplaceNotFoundError,
    MarketplaceUnavailableError,
)
from tests.helpers.loop_witness import LoopWitness

OFFICIAL, FORK = marketplace.DEFAULT_SOURCE_URL, "https://fork.test/r.yaml"


def _package(name, *versions, **fields):
    return {
        "name": name,
        "repo": f"https://example.com/{name}",
        "description": "",
        "tags": [],
        "author": "Kohaku-Lab",
        "framework": ">=1.5.0,<2.0.0",
        "versions": [
            {"tag": tag, "released": "2031-01-01", **more} for tag, more in versions
        ],
        **fields,
    }


BIOME = _package(
    "kt-biome", ("v1.2.0", {}), ("v1.1.0", {"yanked": True}), ("v1.0.0", {})
)
TEMPLATE = _package(
    "kt-template", ("main", {}), description="Starter", tags=["Template"]
)


class _Internet:
    """The sources that answer, and what was asked of them."""

    def __init__(self):
        self.lists = {OFFICIAL: [BIOME, TEMPLATE]}
        self.asked = []

    def answer(self, request):
        url = str(request.url)
        self.asked.append(url)
        if url not in self.lists:
            return httpx.Response(404)
        text = yaml.safe_dump({"schema_version": 1, "packages": self.lists[url]})
        etag = str(hash(text))
        if request.headers.get("If-None-Match") == etag:
            return httpx.Response(304)
        return httpx.Response(200, text=text, headers={"ETag": etag})


@pytest.fixture(autouse=True)
def internet(tmp_path, monkeypatch):
    internet = _Internet()
    client = httpx.AsyncClient
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("KT_MARKETPLACE_SOURCES", raising=False)
    monkeypatch.delenv("KT_MARKETPLACE_CACHE_TTL", raising=False)
    monkeypatch.setattr(
        marketplace.httpx,
        "AsyncClient",
        lambda **options: client(
            **options | {"transport": httpx.MockTransport(internet.answer)}
        ),
    )
    _runs(monkeypatch, "1.5.0")
    marketplace.invalidate_cache()
    yield internet
    marketplace.invalidate_cache()


def _runs(monkeypatch, version):
    """This KohakuTerrarium is of ``version``."""
    current = version and Version(version)
    monkeypatch.setattr(marketplace, "_current_framework_version", lambda: current)


async def _names(**options):
    return [entry.name for entry in await marketplace.fetch_marketplace(**options)]


BOTH = ["kt-biome", "kt-template"]


@pytest.mark.parametrize(
    "spec, parts",
    [
        ("@kt-biome", (None, "kt-biome", None)),
        ("@kt-biome@v1.2.0", (None, "kt-biome", "v1.2.0")),
        ("@myfork/kt-biome", ("myfork", "kt-biome", None)),
        ("@myfork/kt-biome@v0.1", ("myfork", "kt-biome", "v0.1")),
        ("kt-biome", None),
        ("https://github.com/o/r", None),
        ("@", None),
    ],
)
def test_the_parts_of_an_address(spec, parts):
    assert marketplace.is_spec(spec) is spec.startswith("@")
    if parts:
        assert marketplace.parse_spec(spec) == parts
        return
    with pytest.raises(InvalidSpecError):
        marketplace.parse_spec(spec)


def test_the_sources_of_the_user(monkeypatch):
    def listed():
        return [(source.alias, source.url) for source in marketplace.list_sources()]

    assert listed() == [("default", OFFICIAL)]
    marketplace.add_source(FORK, alias="fork")
    assert listed() == [("default", OFFICIAL), ("fork", FORK)]
    for url, alias, words in (
        ("", "x", ""),
        (FORK, "other", "already configured"),
        ("https://other.test/r.yaml", "fork", "Alias already in use"),
    ):
        with pytest.raises(ValueError, match=words):
            marketplace.add_source(url, alias=alias)
    monkeypatch.setenv("KT_MARKETPLACE_SOURCES", "https://a.test/x, https://b.test/y")
    assert [url for _, url in listed()] == ["https://a.test/x", "https://b.test/y"]
    monkeypatch.delenv("KT_MARKETPLACE_SOURCES")
    assert marketplace.remove_source("fork") and not marketplace.remove_source("fork")
    marketplace.add_source(FORK)
    assert marketplace.remove_source(FORK)
    marketplace.add_source(FORK)
    marketplace.reset_sources()
    assert listed() == [("default", OFFICIAL)]


async def test_a_list_is_asked_for_again_when_it_is_old_or_the_sources_change(
    internet, monkeypatch, tmp_path
):
    assert await _names() == await _names() == BOTH
    assert internet.asked == [OFFICIAL]
    assert await _names(force=True) == BOTH, "not modified since"
    assert len(internet.asked) == 2
    # another process reads what this one kept
    monkeypatch.setattr(marketplace, "_memory_cache", None)
    assert await _names() == BOTH and len(internet.asked) == 2
    monkeypatch.setenv("KT_MARKETPLACE_CACHE_TTL", "0")
    await _names()
    assert len(internet.asked) == 3
    monkeypatch.setenv("KT_MARKETPLACE_CACHE_TTL", "soon")
    internet.lists[FORK] = []
    marketplace.add_source(FORK)
    await _names()
    assert internet.asked[3:] == [OFFICIAL, FORK]

    monkeypatch.setattr(marketplace, "_memory_cache", None)
    (tmp_path / "marketplace" / "cache.json").write_text("not json")
    assert await _names() == BOTH


async def test_a_source_that_does_not_answer(internet):
    lists, internet.lists = internet.lists, {}
    with pytest.raises(MarketplaceUnavailableError):
        await _names()
    internet.lists = dict(lists)
    marketplace.add_source(FORK, alias="fork")
    assert await _names() == BOTH
    [(source, why)] = marketplace.unanswered_sources()
    assert source.alias == "fork" and "404" in why
    internet.lists = {FORK: [_package("own", ("v1", {}))]}
    assert await _names(force=True) == [*BOTH, "own"], "the stored list is used"
    internet.lists |= lists
    await _names(force=True)
    assert marketplace.unanswered_sources() == []


async def test_a_broken_entry_costs_only_itself(internet):
    internet.lists[OFFICIAL] = [
        "junk",
        {"repo": "without a name"},
        {"name": "without versions"},
        {"name": "odd", "versions": ["junk", {"released": "never"}]},
        BIOME,
    ]
    assert await _names() == ["kt-biome"]


async def test_the_first_source_wins_a_name_unless_another_is_asked_for(internet):
    marketplace.add_source(FORK, alias="fork")
    internet.lists[FORK] = [_package("kt-biome", ("main", {}), repo="https://f/b")]
    shown = await marketplace.search()
    assert [(e.name, e.source_alias) for e in shown] == [
        ("kt-biome", "default"),
        ("kt-template", "default"),
    ]
    for spec, alias in (("@kt-biome", "default"), ("@fork/kt-biome", "fork")):
        entry, version = await marketplace.resolve(spec)
        assert entry.source_alias == alias
        assert marketplace.install_url(entry, version) == entry.repo
    assert entry.repo == "https://f/b"
    with pytest.raises(MarketplaceNotFoundError):
        await marketplace.resolve("@fork/kt-template")


@pytest.mark.parametrize(
    "asked, found",
    [
        ({"query": "BIOME"}, ["kt-biome"]),
        ({"query": "starter"}, ["kt-template"]),
        ({"tag": "template"}, ["kt-template"]),
        ({"author": "kohaku-lab"}, BOTH),
        ({"query": "biome", "tag": "template"}, []),
    ],
)
async def test_search(asked, found):
    assert [entry.name for entry in await marketplace.search(**asked)] == found


OLDER = _package(
    "p",
    ("v3", {"framework": "<2.5", "yanked": True}),
    ("v2", {"framework": ">=9"}),
    ("v1", {"framework": ">=2"}),
)
BARE = _package("p", ("1.1.0", {}), ("1.0.0", {}), ("v1.0.0", {}), ("next", {}))
ODD = _package("p", ("v1", {}), framework="not a range")


@pytest.mark.parametrize(
    "package, runs, spec, tag",
    [
        (BIOME, "1.5.0", "@kt-biome", "v1.2.0"),
        (BIOME, "1.5.0", "@kt-biome@v1.1.0", "v1.1.0"),
        (BIOME, "1.5.0", "@kt-biome@v99", MarketplaceNotFoundError),
        # the v before the number is no difference, but the very tag goes first
        (BIOME, "1.5.0", "@kt-biome@1.1.0", "v1.1.0"),
        (BARE, "1.5.0", "@p@v1.1.0", "1.1.0"),
        (BARE, "1.5.0", "@p@v1.0.0", "v1.0.0"),
        (BARE, "1.5.0", "@p@vnext", MarketplaceNotFoundError),
        (BIOME, "1.5.0", "@nope", MarketplaceNotFoundError),
        # its author has not tried it here: taken all the same
        (BIOME, "2.5.0", "@kt-biome", "v1.2.0"),
        (BIOME, "2.5.0", "@kt-biome@v1.0.0", "v1.0.0"),
        (BIOME, None, "@kt-biome", "v1.2.0"),
        (ODD, "1.5.0", "@p", "v1"),
        # an older one that names this KohakuTerrarium goes before the newest
        (OLDER, "2.4.0", "@p", "v1"),
        (OLDER, "1.0.0", "@p", "v2"),
        (
            {**OLDER, "versions": OLDER["versions"][:1]},
            "1.0.0",
            "@p",
            IncompatibleFrameworkError,
        ),
    ],
)
async def test_the_version_that_is_taken(
    internet, monkeypatch, package, runs, spec, tag
):
    internet.lists[OFFICIAL] = [package]
    _runs(monkeypatch, runs)
    if isinstance(tag, type):
        with pytest.raises(tag):
            await marketplace.resolve(spec)
        return
    assert (await marketplace.resolve(spec))[1].tag == tag


@pytest.mark.parametrize(
    ("running", "fits"),
    [
        ("2.2.7", ["<3.0.0", ">=2.2.0,<4.0.0"]),
        ("3.0.0rc1", [">=2.2.0,<4.0.0", ">=3.0.0,<4.0.0", ">=3.0.0rc1"]),
        ("3.0.0rc2.dev20261230", [">=2.2.0,<4.0.0", ">=3.0.0,<4.0.0", ">=3.0.0rc1"]),
        ("3.0.0", [">=2.2.0,<4.0.0", ">=3.0.0,<4.0.0", ">=3.0.0rc1"]),
    ],
)
def test_a_candidate_takes_the_packages_of_its_release(monkeypatch, running, fits):
    current = Version(running)
    monkeypatch.setattr(marketplace, "_current_framework_version", lambda: current)
    limits = ["<3.0.0", ">=2.2.0,<4.0.0", ">=3.0.0,<4.0.0", ">=3.0.0rc1", ">=4"]
    assert [limit for limit in limits if marketplace.tried_with(limit)] == fits


async def test_a_version_nobody_tried_with_this_kt_is_said(monkeypatch, caplog):
    _runs(monkeypatch, "2.5.0")
    monkeypatch.setattr(logging.getLogger("kohakuterrarium"), "propagate", True)
    entry, version = await marketplace.resolve("@kt-biome")
    assert not marketplace.fits(entry, version)
    assert "taking the newest" in caplog.text
    note = marketplace.untried_note(entry.name, version.tag, entry.framework)
    for part in ("kt-biome", "v1.2.0", "2.5.0", ">=1.5.0,<2.0.0"):
        assert part in note
    assert marketplace.untried_note("x", "v1", ">=2.0") == ""


async def test_the_stored_lists_are_read_and_written_off_the_loop(monkeypatch):
    witness = LoopWitness(asyncio.get_running_loop())
    for name in ("_load_disk_cache", "_save_disk_cache"):
        real = getattr(marketplace, name)

        def observed(*given, real=real):
            witness.observe()
            return real(*given)

        monkeypatch.setattr(marketplace, name, observed)
    await _names()
    assert len(witness.results) == 2 and witness.never_blocked


async def test_lists_forgotten_while_they_are_read_stay_forgotten(
    internet, monkeypatch
):
    await _names()
    monkeypatch.setattr(marketplace, "_memory_cache", None)
    entered, release = threading.Event(), threading.Event()
    load = marketplace._load_disk_cache

    def slow_load():
        loaded = load()
        entered.set()
        release.wait(10)
        return loaded

    monkeypatch.setattr(marketplace, "_load_disk_cache", slow_load)
    fetch = asyncio.create_task(_names())
    await asyncio.to_thread(entered.wait, 10)
    marketplace.invalidate_cache()
    release.set()
    assert await fetch == BOTH
    monkeypatch.setattr(marketplace, "_load_disk_cache", load)
    internet.lists[OFFICIAL] = [TEMPLATE]
    assert await _names() == ["kt-template"]


async def test_the_forms_for_code_without_a_loop_say_what_to_use_in_one():
    for ask in (
        lambda: marketplace.resolve_sync("@kt-biome"),
        lambda: marketplace.fetch_marketplace_sync(),
        lambda: marketplace.search_sync("kt"),
    ):
        with pytest.raises(RuntimeError, match="await"):
            ask()
    entry, _ = await asyncio.to_thread(marketplace.resolve_sync, "@kt-biome")
    assert entry.name == "kt-biome"
