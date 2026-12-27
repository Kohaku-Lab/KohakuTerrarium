"""A key of a company: tried at the sites of that company and at no other address."""

import json
from collections import Counter
from dataclasses import replace
from urllib.parse import urlsplit

import pytest

from kohakuterrarium.llm.discovery import endpoints
from kohakuterrarium.llm.profiles import companies
from kohakuterrarium.llm.profiles.api_keys import stored_key
from kohakuterrarium.llm.profiles.backends import is_builtin_backend, load_backends
from kohakuterrarium.llm.profiles.resolve import get_default_model, save_backend
from kohakuterrarium.studio.identity.llm.backends import list_backends
from kohakuterrarium.studio.setup.connect.attempt import Attempt
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from tests.helpers.models.fake_model_server import fake_model_server

pytestmark = pytest.mark.real_llm_provider

WORLD, CHINA = "world-canary-12345", "china-canary-12345"
MODELS = {"moonshot": ["kimi-a", "kimi-b"], "minimax": ["MiniMax-M4"]}


@pytest.fixture
def at_home(monkeypatch):
    """Companies whose sites are servers of the test: ``[international, China]`` each."""
    servers = {}

    def move(name, *fakes):
        known = companies.PROVIDERS[name]
        sites = tuple(
            replace(site, base_url=fake.base_url)
            for site, fake in zip(known.sites, fakes)
        )
        monkeypatch.setitem(companies.PROVIDERS, name, replace(known, sites=sites))
        servers[name] = fakes

    with (
        fake_model_server() as kimi,
        fake_model_server() as kimi_china,
        fake_model_server() as minimax,
        fake_model_server() as minimax_china,
        fake_model_server() as mistral,
    ):
        move("moonshot", kimi, kimi_china)
        move("minimax", minimax, minimax_china)
        move("mistral", mistral)
        monkeypatch.setitem(endpoints.CATALOG_ENDPOINTS, "minimax", minimax.base_url)
        monkeypatch.setitem(endpoints.OTHER_SITES, "minimax", (minimax_china.base_url,))
        for name in ("moonshot", "minimax"):
            for fake, key in zip(servers[name], (WORLD, CHINA)):
                fake.key, fake.models = key, MODELS[name]
        mistral.key = WORLD
        yield servers


async def _run(*args, lang="en", **kwargs):
    request = ConnectRequest(*args, **kwargs)
    return [event async for event in Attempt(request, lang).events()]


def _asked(servers) -> set[str]:
    """The companies that heard anything."""
    return {name for name, fakes in servers.items() if any(f.requests for f in fakes)}


def _shown(name):
    return next(one for one in list_backends() if one["name"] == name)


@pytest.mark.parametrize("name", ["moonshot", "minimax"])
@pytest.mark.parametrize(
    ("key", "at", "site"), [(WORLD, 0, "international"), (CHINA, 1, "china")]
)
async def test_a_key_works_whichever_site_of_its_company_made_it(
    at_home, name, key, at, site
):
    model = MODELS[name][0]
    chosen = {"model": model} if name == "moonshot" else {}
    done = (await _run("key", name, key=key, lang="zh-TW", **chosen))[-1]
    assert done["type"] == "done", done
    # It is told and shown which one it was, and later requests go there.
    word = {"international": "國際站", "china": "中國站"}[site]
    assert word in done["connected"]["text"]
    assert (_shown(name)["site"], _shown(name)["base_url"]) == (
        site,
        at_home[name][at].base_url,
    )
    assert stored_key(name) == key
    assert at_home[name][at].chats and not at_home[name][1 - at].chats
    assert _asked(at_home) == {name}
    # A company KT brings models of keeps them at its other site.
    assert is_builtin_backend(load_backends()[name]) == (name == "minimax")


async def test_a_key_that_no_site_takes_stays_with_its_company(at_home):
    events = await _run("key", "moonshot", key="wrong-canary-12345", lang="zh-TW")
    problem = events[-1]["problem"]
    assert problem["id"] == "key_rejected"
    assert "月之暗面" in problem["title"]["text"]
    assert all(word in problem["cause"]["text"] for word in ("國際站", "中國站"))
    assert all(fake.requests for fake in at_home["moonshot"])
    assert _asked(at_home) == {"moonshot"}
    assert "canary" not in json.dumps(events)
    assert stored_key("moonshot") == "" and "moonshot" not in load_backends()


async def test_a_site_out_of_reach_neither_stops_the_other_nor_blames_the_key(
    at_home, monkeypatch
):
    known = companies.PROVIDERS["moonshot"]
    with fake_model_server() as gone:
        away = gone.base_url

    def with_away(at):
        sites = list(known.sites)
        sites[at] = replace(sites[at], base_url=away)
        moved = replace(known, sites=tuple(sites))
        monkeypatch.setitem(companies.PROVIDERS, "moonshot", moved)

    with_away(1)
    problem = (await _run("key", "moonshot", key=CHINA))[-1]["problem"]
    assert problem["id"] == "server_down"
    with_away(0)
    done = (await _run("key", "moonshot", key=CHINA, model="kimi-a"))[-1]
    assert done["type"] == "done", done


async def test_a_new_company_asks_which_model_and_leaves_the_default(at_home):
    first = (await _run("key", "moonshot", key=WORLD))[-1]
    assert first["models"] == MODELS["moonshot"]
    await _run("key", "moonshot", key=WORLD, model="kimi-b")
    assert get_default_model() == "moonshot/kimi-b"

    mistral = at_home["mistral"][0]
    mistral.models = ["large", "small"]
    asked = (await _run("key", "mistral", key=WORLD))[-1]
    # Who has a default is asked for a model of this provider, not for that of KT.
    assert asked["title"]["key"] != first["title"]["key"]
    done = (await _run("key", "mistral", key=WORLD, model="small"))[-1]
    assert done["stays"] and get_default_model() == "moonshot/kimi-b"


async def test_a_company_that_lists_nothing_is_used_by_the_name_of_a_model(at_home):
    mistral = at_home["mistral"][0]
    mistral.list_error = (403, {"error": {"message": "not with this key"}})
    problem = (await _run("key", "mistral", key=WORLD))[-1]["problem"]
    assert problem["id"] == "no_list"
    assert [one["id"] for one in problem["actions"]] == ["choose_model", "other_way"]
    done = (await _run("key", "mistral", key=WORLD, model="typed"))[-1]
    assert (done["type"], done["model"]) == ("done", "mistral/typed")


async def test_an_account_without_models_is_told_so_and_keeps_nothing(at_home):
    at_home["mistral"][0].models = []
    problem = (await _run("key", "mistral", key=WORLD))[-1]["problem"]
    assert problem["id"] == "no_models"
    assert problem["actions"][0]["url"] == companies.info("mistral").key_page
    assert "running" not in problem["cause"]["text"], "said of an own server"
    assert stored_key("mistral") == ""


async def test_a_key_of_the_environment_finds_its_site_and_stays_there(
    at_home, monkeypatch
):
    monkeypatch.setenv("MINIMAX_API_KEY", CHINA)
    done = (await _run("env", "minimax"))[-1]
    assert done["type"] == "done", done
    assert _shown("minimax")["site"] == "china"
    assert stored_key("minimax") == ""


async def test_a_key_for_an_own_address_does_not_go_to_the_company(at_home):
    with fake_model_server() as relay:
        relay.key = "relay-canary-12345"
        moved = replace(load_backends()["minimax"], base_url=relay.base_url)
        save_backend(moved)
        events = await _run("key", "minimax", key=WORLD)
        assert events[-1]["problem"]["id"] == "key_rejected"
        assert relay.requests and _asked(at_home) == set()


def test_no_two_companies_have_an_address_in_common():
    hosts = Counter()
    for known in companies.PROVIDERS.values():
        urls = [urlsplit(site.base_url) for site in known.sites]
        assert all(url.scheme == "https" for url in urls), known.id
        hosts.update({url.hostname for url in urls})
    assert [host for host, count in hosts.items() if count > 1] == []
