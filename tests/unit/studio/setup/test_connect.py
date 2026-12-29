"""Connecting a model against a local server: checked first, saved only then."""

import asyncio
import json
import ssl
import threading
import time
from datetime import datetime

import httpx
import pytest

from kohakuterrarium.llm import endpoint
from kohakuterrarium.llm.profiles import backends, login_consent
from kohakuterrarium.llm.profiles.api_keys import save_api_key, stored_key
from kohakuterrarium.llm.profiles.resolve import (
    get_default_model,
    get_preset,
    save_backend,
    set_default_model,
)
from kohakuterrarium.llm.profiles.types import LLMBackend
from kohakuterrarium.studio.setup import problems, readiness, state
from kohakuterrarium.studio.setup.connect import address
from kohakuterrarium.studio.setup.connect.attempt import Attempt
from kohakuterrarium.studio.setup.connect.look import look
from kohakuterrarium.studio.setup.connect.request import ConnectRequest
from kohakuterrarium.studio.setup.problems import SetupProblem
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.outside import transports
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.models.model_manners import MANNERS

pytestmark = pytest.mark.real_llm_provider

KEY = "sk-proj-secret-canary-1234567890"


@pytest.fixture
def server(monkeypatch):
    # The local server is there, however long this computer takes to reach it.
    monkeypatch.setattr(endpoint, "_KNOCK_SECONDS", 20.0)
    with fake_model_server() as fake:
        yield fake


@pytest.fixture
def openai(server, monkeypatch):
    """The provider ``openai``, living at the local server."""
    login_consent.ensure_recorded()
    built_in = backends._built_in_providers

    def moved():
        known = built_in()
        known["openai"].base_url = server.base_url
        return known

    monkeypatch.setattr(backends, "_built_in_providers", moved)
    server.key = KEY
    server.models = ["gpt-5.6-sol", "gpt-other"]
    return server


def _files() -> dict[str, bytes]:
    # A running KT has settled which logins it may read before anybody connects.
    login_consent.ensure_recorded()
    return {
        path.relative_to(config_dir()).as_posix(): path.read_bytes()
        for path in config_dir().rglob("*")
        if path.is_file() and "logs" not in path.parts and path.suffix != ".lock"
    }


async def _run(*args, lang="en", **kwargs):
    request = ConnectRequest(*args, **kwargs)
    return [event async for event in Attempt(request, lang).events()]


def _problem(events):
    assert events[-1]["type"] == "problem", events[-1]
    return events[-1]["problem"]


async def test_a_key_is_checked_in_three_steps_and_then_saved_with_its_model(openai):
    events = await _run("key", key=f"  {KEY}\n")
    assert events[-1]["type"] == "done", events[-1]
    assert [
        e["check"] for e in events if e["type"] == "check" and e["state"] == "ok"
    ] == ["service", "answer"]
    notice = next(i for i, e in enumerate(events) if e["type"] == "notice")
    assert "one short request to OpenAI" in events[notice]["text"]["text"]
    assert events[-1]["model"] == get_default_model() == "openai/gpt-5.6-sol"
    assert stored_key("openai") == KEY
    assert len(openai.chats) == 1 and not openai.chats[0].get("tools")
    assert KEY not in json.dumps(events)
    assert readiness.connected(state.load())


@pytest.mark.parametrize(
    ("listed", "started"),
    [
        (["gpt-5.6-sol", "gpt-6.2-sol", "gpt-6-luna"], "gpt-6.2-sol"),
        (["gpt-5.6-luna", "gpt-6-luna"], "gpt-6-luna"),
        (["gpt-other", "gpt-5.4"], "gpt-5.4"),
    ],
)
async def test_the_start_is_the_best_model_the_account_really_has(
    openai, listed, started
):
    openai.models = listed
    assert (await _run("key", key=KEY))[-1]["model"] == f"openai/{started}"


OWN = "deepseek/deepseek-flash"


@pytest.mark.parametrize(
    ("chosen", "login", "worked", "after"),
    [
        (True, "stored", False, OWN),
        (True, "", True, "openai/gpt-5.6-sol"),
        # Nobody chose it: the only key stands in, and OpenAI would come before it.
        (False, "stored", True, OWN),
        (False, "variable", True, OWN),
        (False, "variable", False, "openai/gpt-5.6-sol"),
    ],
)
async def test_a_default_that_works_stays_when_a_provider_is_connected(
    openai, monkeypatch, chosen, login, worked, after
):
    if chosen:
        set_default_model(OWN)
    if login == "stored":
        save_api_key("deepseek", "sk-0123456789")
    if login == "variable":
        monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-0123456789")
    state.update(first_answer=worked)
    end = (await _run("key", key=KEY))[-1]
    assert (end["model"], end["stays"]) == ("openai/gpt-5.6-sol", after == OWN)
    assert get_default_model() == after


async def test_a_wrong_key_changes_nothing_and_never_shows_the_key(openai):
    before = _files()
    wrong = "sk-proj-wrong-canary-1234567890"
    events = await _run("key", key=wrong)
    problem = _problem(events)
    assert problem["id"] == "key_rejected"
    assert [a["id"] for a in problem["actions"]] == [
        "edit_key",
        "key_page",
        "other_way",
    ]
    assert _files() == before
    assert "canary" not in json.dumps(events)
    assert openai.chats == []


@pytest.mark.parametrize(
    ("status", "body", "headers", "expected"),
    [
        (429, {"message": "slow down"}, {"Retry-After": "42"}, "rate_limited"),
        (429, {"message": "x", "code": "insufficient_quota"}, {}, "no_credit"),
        (402, {"message": "Insufficient Balance"}, {}, "no_credit"),
        (404, {"message": "x", "code": "model_not_found"}, {}, "model_unavailable"),
        (403, {"message": "x", "code": "unsupported_country"}, {}, "region"),
        (503, {"message": "overloaded"}, {}, "service_down"),
        (403, {"message": "Not with this key"}, {}, "key_limited"),
        (401, {"message": "Missing scopes: model.request"}, {}, "key_limited"),
        (403, "<html><title>Just a moment...</title></html>", {}, "kept_out"),
        (418, {"message": "I am a teapot"}, {}, "refused"),
    ],
)
async def test_a_refused_request_is_named_and_sent_only_once(
    openai, status, body, headers, expected
):
    before = _files()
    page = isinstance(body, str)
    openai.chat_error = (status, body if page else {"error": body})
    openai.headers = headers
    problem = _problem(await _run("key", key=KEY))
    assert problem["id"] == expected
    # What the service wrote is there to read, in one line and without a web page.
    own = "Just a moment..." if page else body["message"]
    assert problem["said"]["text"].endswith(f"HTTP {status} · {own}")
    assert len(openai.chats) == 1
    assert _files() == before
    if expected == "rate_limited":
        assert "42" in problem["cause"]["text"]
    if expected == "model_unavailable":
        choose = next(a for a in problem["actions"] if a["id"] == "choose_model")
        assert choose["models"] == ["gpt-other"], "the one that failed is offered"


async def test_a_used_up_limit_does_not_keep_a_person_from_starting(openai):
    until = time.time() + 7200
    error = {"message": "x", "code": "usage_limit_reached", "resets_at": until}
    openai.chat_error = (429, {"error": error})
    events = await _run("key", key=KEY)
    assert events[-1]["type"] == "done", events[-1]
    assert stored_key("openai") == KEY
    told = events[-1]["text"]["text"]
    assert "used up" in told and f"{datetime.fromtimestamp(until):%H:%M}" in told
    said = [e["text"]["text"] for e in events if e["type"] == "check"]
    assert not any("answered" in text for text in said) and "Connected" not in told


async def test_a_key_that_may_not_list_models_can_still_ask_one(openai):
    """A restricted key of OpenAI is right, and only its answer tells."""
    scopes = {"message": "Missing scopes: api.model.read"}
    openai.list_error = (403, {"error": scopes})
    assert (await _run("key", key=KEY))[-1]["type"] == "done"

    # Without the list, KT offers the models it knows itself.
    openai.chat_error = (404, {"error": {"message": "x", "code": "model_not_found"}})
    choose = _problem(await _run("key", key=KEY))["actions"][0]
    assert choose["id"] == "choose_model" and "gpt-6.3-astra" in choose["models"]


async def test_a_key_at_the_wrong_company_leads_to_the_right_one(openai):
    problem = _problem(await _run("key", "openai", key="sk-0123456789"))
    assert problem["id"] == "key_rejected"
    other = next(a for a in problem["actions"] if a["id"] == "choose_provider")
    offered = {one["id"] for one in other["providers"]}
    assert "deepseek" in offered and "openai" not in offered
    # A key that tells whose it is goes there, whatever was chosen before.
    assert (await _run("key", "deepseek", key=KEY))[-1]["model"].startswith("openai/")


async def test_the_anthropic_client_does_not_repeat_the_request_either(
    server, monkeypatch
):
    built_in = backends._built_in_providers

    def moved():
        known = built_in()
        known["anthropic"].base_url = server.base_url.removesuffix("/v1")
        return known

    monkeypatch.setattr(backends, "_built_in_providers", moved)
    server.models = ["claude-sonnet-5-6"]
    server.chat_error = (429, {"error": {"type": "rate_limit_error", "message": "x"}})
    problem = _problem(await _run("key", key="sk-ant-api03-canary-12345678"))
    assert problem["id"] == "rate_limited"
    assert len(server.chats) == 1


async def test_leaving_while_the_model_thinks_saves_nothing(openai):
    before = _files()
    openai.hold = threading.Event()
    events = Attempt(ConnectRequest("key", key=KEY)).events()
    async for event in events:
        if event.get("check") == "answer":
            break
    while not openai.chats:
        await asyncio.sleep(0.01)
    await events.aclose()
    openai.hold.set()
    assert _files() == before


async def test_a_key_of_several_companies_is_not_tried_anywhere(openai):
    problem = _problem(await _run("key", key="sk-0123456789"))
    assert problem["id"] == "key_ambiguous"
    offered = [p["id"] for p in problem["actions"][0]["providers"]]
    assert {"openai", "deepseek", "mimo"} <= set(offered)
    assert openai.requests == []


async def test_an_environment_key_is_used_but_not_copied(openai, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    events = await _run("env", "openai")
    assert events[-1]["type"] == "done"
    assert stored_key("openai") == ""
    assert not any(KEY.encode() in content for content in _files().values())
    monkeypatch.setenv("OPENAI_API_KEY", " ")
    assert _problem(await _run("env", "openai"))["id"] == "key_empty"


async def test_a_local_server_gets_its_real_room_and_keeps_its_name(server):
    server.models, server.loaded_context = ["qwen3:8b"], 4096
    typed = server.base_url.removeprefix("http://") + "/chat/completions/"
    events = await _run("server", "ollama", base_url=typed)
    assert events[-1]["model"] == get_default_model() == "ollama/qwen3:8b"
    note = next(e for e in events if e["type"] == "note")
    assert "4,096" in note["text"]["text"]
    profile = get_preset("qwen3:8b", "ollama")
    assert (profile.max_context, profile.base_url) == (4096, server.base_url)
    again = await _run("server", base_url=server.base_url)
    assert again[-1]["model"] == "ollama/qwen3:8b"


async def test_a_server_with_several_models_asks_which(server):
    before = _files()
    server.models = ["a", "b"]
    events = await _run("server", base_url=server.base_url)
    assert events[-1] == {
        "type": "models",
        "models": ["a", "b"],
        "title": events[-1]["title"],
        "set": {},
    }
    assert server.chats == [] and _files() == before
    chosen = await _run("server", base_url=server.base_url, model="b")
    notice = next(event for event in chosen if event["type"] == "notice")
    assert f"to 127.0.0.1:{server.port} to see" in notice["text"]["text"]
    assert chosen[-1]["type"] == "done" and server.chats[-1]["model"] == "b"
    # nothing is said about a login: a server of one's own has none
    checks = list(dict.fromkeys(e["check"] for e in chosen if e["type"] == "check"))
    assert checks == ["service", "answer"]


async def test_a_server_without_models_suggests_one(server):
    server.models = []
    problem = _problem(await _run("server", "ollama", base_url=server.base_url))
    assert problem["id"] == "no_models"
    assert problem["actions"][0]["command"].startswith("ollama pull ")


@pytest.mark.parametrize(
    ("api", "typed", "path"),
    [
        ("", "/v1", "/v1/chat/completions"),
        ("", "/anthropic", "/anthropic/v1/messages"),
        ("anthropic", "/v1", "/v1/messages"),
        ("responses", "/v1", "/v1/responses"),
    ],
)
async def test_an_own_address_speaks_the_kind_of_api_it_has(server, api, typed, path):
    server.key = "own-canary-123"
    url = server.base_url.removesuffix("/v1") + typed
    events = await _run("server", base_url=url, key=server.key, api=api)
    assert events[-1]["type"] == "done", events[-1]
    assert next(p for p, _, body in server.requests if body) == path
    assert stored_key(get_default_model().split("/")[0]) == server.key
    assert "canary" not in json.dumps(events)


def _lose_the_reason(monkeypatch) -> None:
    """As when the garbage collector runs between a greeting of TLS and its reason."""
    greet = ssl.SSLObject.do_handshake

    def greeted(tls):
        try:
            return greet(tls)
        except ssl.SSLWantReadError:
            raise
        except ssl.SSLError:
            pass
        raise _reason_lost()

    monkeypatch.setattr(ssl.SSLObject, "do_handshake", greeted)


def _reason_lost() -> ssl.SSLError:
    return ssl.SSLError(1, "A failure in the SSL library occurred (_ssl.c:1011)")


@pytest.mark.parametrize(
    "tls_gets", ["", "end", "reset", "silence", "alert", "reason lost"]
)
async def test_an_address_with_the_wrong_one_of_http_and_https_is_corrected(
    server, monkeypatch, tls_gets
):
    server.tls_gets = tls_gets
    if tls_gets == "silence":
        monkeypatch.setattr(transports, "CONNECT_S", 0.5)
    if tls_gets == "reason lost":
        server.tls_gets = ""
        _lose_the_reason(monkeypatch)
    typed = server.base_url.replace("http:", "https:")
    events = await _run("server", base_url=typed)
    assert events[-1]["type"] == "done", events[-1]
    provider = get_default_model().partition("/")[0]
    assert backends.load_backends()[provider].base_url == server.base_url

    # A service that has moved to https is asked there.
    with fake_model_server() as gone:
        at = f"127.0.0.1:{gone.port}"
    server.list_error = server.chat_error = (308, {})
    server.headers = {"Location": f"https://{at}/v1/chat/completions"}
    problem = _problem(await _run("server", base_url=server.base_url))
    assert (problem["id"], problem["title"]["values"]["host"]) == ("server_down", at)


@pytest.mark.parametrize("fault", [ssl.SSLEOFError, ssl.SSLWantReadError, _reason_lost])
def test_a_far_service_that_ends_the_greeting_is_not_reached(fault):
    """A filter on the way does that; no certificate was seen."""
    error = httpx.ConnectError("")
    error.__cause__ = fault()
    found = problems.explain(
        error, provider="openai", base_url="https://api.openai.com/v1"
    )
    assert found.id == "unreachable"


async def test_in_a_container_this_computer_is_the_container(server, monkeypatch):
    monkeypatch.setattr(problems, "in_container", lambda: True)
    with fake_model_server() as gone:
        url = gone.base_url
    problem = _problem(await _run("server", base_url=url))
    assert "host.docker.internal" in problem["cause"]["text"]
    assert problem["actions"][0]["id"] == "edit_address"


async def test_an_address_without_its_end_is_completed(server):
    server.behave(MANNERS["qwen"])
    typed = server.base_url.removesuffix("/v1")
    events = await _run("server", base_url=typed)
    assert events[-1]["type"] == "done", events[-1]
    provider, _, model = get_default_model().partition("/")
    assert get_preset(model, provider).base_url == server.base_url
    notes = [e["text"]["text"] for e in events if e["type"] == "note"]
    assert any(server.base_url in text for text in notes)


@pytest.mark.parametrize(
    ("typed", "first"),
    [
        ("https://api.z.ai", "https://api.z.ai/api/paas/v4"),
        ("https://openrouter.ai/v1", "https://openrouter.ai/api/v1"),
        ("https://api.z.ai/api/paas/v4", "https://api.z.ai/api/paas/v4"),
        ("https://x.example/v1beta", "https://x.example/v1beta"),
    ],
)
def test_a_known_company_is_asked_where_its_api_is(typed, first):
    assert address.places(typed)[0] == first


@pytest.mark.parametrize("odd", [False, True])
async def test_an_address_of_something_else_is_named_before_any_model(server, odd):
    before = _files()
    server.behave(MANNERS["lmstudio"])
    server.odd = odd
    url = server.base_url.removesuffix("/v1") + "/lms/v1"
    problem = _problem(await _run("server", base_url=url, model="test-model"))
    assert problem["id"] == "address_wrong"
    assert url in problem["title"]["text"]
    assert [a["id"] for a in problem["actions"]] == ["edit_address", "other_way"]
    assert _files() == before


async def test_a_server_that_loads_or_has_no_tools_connects_and_says_so(server):
    server.behave(MANNERS["llamacpp"])
    refusal = {"message": "tools param requires --jinja flag", "code": 500}
    server.script.append(Answer(status=500, error=refusal))
    events = await _run("server", base_url=server.base_url)
    assert events[-1]["type"] == "done", events[-1]
    texts = " ".join(e["text"]["text"] for e in events if "text" in e)
    assert "still loads its model" in texts and "--jinja" in texts
    assert [bool(chat.get("tools")) for chat in server.chats] == [True, False]


async def test_a_saved_provider_is_looked_at_without_asking_a_model(server):
    server.behave(MANNERS["qwen"])
    server.models, server.key = ["qwen-max", "qwen-plus", "other"], "own-canary-123"
    typed = server.base_url.removesuffix("/v1")
    save_backend(LLMBackend("mine", "openai", base_url=typed))

    found = await look("mine")
    assert not found["ok"] and "needs a key" in found["title"]
    save_api_key("mine", "wrong-canary")
    found = await look("mine")
    assert not found["ok"] and "does not accept this key" in found["title"]
    assert "canary" not in json.dumps(found)

    save_api_key("mine", server.key)
    found = await look("mine")
    assert found["ok"] and server.base_url in found["cause"]
    assert backends.load_backends()["mine"].base_url == server.base_url
    assert (await look("mine", "qwen-plus"))["ok"]
    found = await look("mine", "qwen-pls")
    assert not found["ok"] and "qwen-plus" in found["cause"]
    assert server.chats == []


async def test_a_stopped_server_is_told_from_a_missing_network(server):
    with fake_model_server() as gone:
        url = gone.base_url
    problem = _problem(await _run("server", "ollama", base_url=url))
    assert problem["id"] == "server_down"
    assert problem["title"]["values"]["host"] == url.split("/")[2]
    # what to start, and nothing of the raw error
    commands = [a["command"] for a in problem["actions"] if "command" in a]
    assert commands == ["ollama serve"]
    assert not problem["detail"]


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("192.168.1.5:8000", "http://192.168.1.5:8000/v1"),
        ("https://x.example/api/v1/", "https://x.example/api/v1"),
        (" http://h/v1/models ", "http://h/v1"),
        ("nas:8000", "http://nas:8000/v1"),
        # a key never travels openly because nobody typed https
        ("api.x.example/v1", "https://api.x.example/v1"),
    ],
)
def test_addresses_as_people_type_them(typed, expected):
    assert address.normalize(typed) == expected


@pytest.mark.parametrize(
    ("url", "name"),
    [
        ("http://192.168.1.5:8000/v1", "server-192-168-1-5"),
        ("https://api.x.example/v1", "x-example"),
        ("https://api.openai/v1", "openai-2"),
    ],
)
def test_a_new_provider_is_named_after_its_address(url, name):
    assert address.backend_for(url).name == name


@pytest.mark.parametrize(
    "typed", ["", "ftp://x", "http://u:p@h/v1", "http://a b", "h:x", "htp:/x"]
)
def test_unusable_addresses_are_refused(typed):
    with pytest.raises(SetupProblem) as error:
        address.normalize(typed)
    assert error.value.problem.id == "address_invalid"


async def test_a_borrowed_login_is_remembered_only_when_it_works():
    path = login_consent.login_path("codex-cli")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}")
    problem = _problem(await _run("codex-cli"))
    assert problem["id"] == "login_missing"
    # That program is not asked again: KT signs in itself.
    assert problem["actions"][0]["set"]["kind"] == "codex"
    assert not login_consent.allowed("codex-cli")


def test_the_key_is_in_no_representation():
    assert KEY not in repr(ConnectRequest("key", key=KEY))
