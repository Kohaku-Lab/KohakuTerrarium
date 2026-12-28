"""Connecting by a sign-in: which way it takes, and what the browser and KT say."""

import asyncio
import threading

import pytest

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.llm.codex import auth
from kohakuterrarium.llm.codex.sign_in import browser, flow
from kohakuterrarium.llm.codex.sign_in.flow import oauth_login
from kohakuterrarium.studio.setup import problems, state
from kohakuterrarium.studio.setup.connect import attempt as attempt_mod
from kohakuterrarium.studio.setup.connect import openrouter
from kohakuterrarium.studio.setup.connect.attempt import Attempt
from kohakuterrarium.studio.setup.connect.request import ConnectRequest, Target
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.problems import SetupProblem, problem
from tests.helpers.logins.fake_codex_issuer import fake_codex_issuer, query_of, visit
from tests.helpers.network.ports import free_ports


@pytest.fixture
def issuer(monkeypatch):
    """The sign-in runs for real against loopback; the checks after it are left out."""

    async def connect(self, target: Target, wanted=""):
        self._emit("done", signed_in=target.signed_in, key=target.key)

    monkeypatch.setattr(attempt_mod, "oauth_login", oauth_login)
    monkeypatch.setattr(Attempt, "_connect_model", connect)
    with fake_codex_issuer(monkeypatch) as fake:
        yield fake


async def _run(kind, *, same_computer, answer="code=the-code", way=""):
    """The events of an attempt and what the browser got at its end."""
    request = ConnectRequest(kind, kind, same_computer=same_computer, way=way)
    events, page = [], None
    async for event in Attempt(request).events():
        events.append(event)
        if event["type"] == "sign_in" and not event.get("code"):
            query = query_of(event["url"])
            back = query.get("redirect_uri") or query["callback_url"]
            url = f"{back}?{answer}&state={query['state']}"
            page = asyncio.create_task(asyncio.to_thread(visit, url))
    return [e for e in events if e["type"] != "check"], page and await page


async def test_on_this_computer_codex_signs_in_with_the_browser(issuer, monkeypatch):
    monkeypatch.setattr(flow, "has_browser", lambda: False)
    (shown, done), page = await _run("codex", same_computer=True)
    assert "code" not in shown and shown["paste"] is False
    assert shown["seconds"] == browser.SECONDS
    assert done["type"] == "done" and done["signed_in"]
    assert page[0] == 200


async def test_from_elsewhere_codex_signs_in_with_a_code(issuer):
    (shown, done), page = await _run("codex", same_computer=False)
    assert (shown["code"], shown["seconds"]) == ("ABCD-1234", 900)
    assert "gave you this code, cancel" in shown["text"]["text"]
    assert done["type"] == "done" and page is None


REGION = {"error": {"message": "Country, region, or territory not supported"}}
SPENT = {"error": "invalid_grant", "error_description": "The code was used"}
NO_CODEX = "error=access_denied&error_description=missing_codex_entitlement"


@pytest.mark.parametrize(
    ("answer", "token", "name", "said", "first"),
    [
        ("error=access_denied", None, "sign_in_failed", "did not allow", "retry"),
        (NO_CODEX, None, "no_access", "entitlement", "new_code"),
        ("", (403, REGION), "region", "territory not supported", "set_proxy"),
        ("", (403, "<title>Moment</title>"), "kept_out", "Moment", "set_proxy"),
        ("", (400, SPENT), "sign_in_failed", "The code was used", "retry"),
        ("", (200, {"odd": 1}), "sign_in_failed", "incomplete", "retry"),
        ("", (503, {}), "service_down", "HTTP 503", "retry"),
    ],
)
async def test_a_sign_in_that_fails_says_why_and_what_leads_on(
    issuer, monkeypatch, answer, token, name, said, first
):
    monkeypatch.setattr(problems, "known_proxy", lambda _url: "")
    issuer.token = token or issuer.token
    (_, end), page = await _run(
        "codex", same_computer=True, answer=answer or "code=the-code"
    )
    found = end["problem"]
    assert (found["id"], found["actions"][0]["id"]) == (name, first)
    shown = [found["title"], found["cause"], found["said"] or {"text": ""}]
    assert said in " ".join(one["text"] for one in shown)
    assert page[0] == 400


async def test_a_browser_that_gets_through_where_kt_does_not_points_to_the_proxy(
    issuer, monkeypatch
):
    monkeypatch.setattr(problems, "known_proxy", lambda _url: "")
    monkeypatch.setattr(auth, "ISSUER", f"http://127.0.0.1:{free_ports(1)[0]}")
    (_, end), _ = await _run("codex", same_computer=True)
    found = end["problem"]
    assert (found["id"], found["actions"][0]["id"]) == ("unreachable", "set_proxy")
    assert "Your browser got through" in found["cause"]["text"]


async def test_the_address_at_which_the_browser_ended_can_be_brought_back(issuer):
    """A KT on another computer, for an account that may not sign in with a code."""
    issuer.user_code = (404, {})
    (end,), _ = await _run("codex", same_computer=False)
    way = end["problem"]["actions"][0]
    assert (way["id"], way["set"]) == ("by_browser", {"way": "paste"})

    for same_computer in (False, True):
        request = ConnectRequest(
            "codex", same_computer=same_computer, **{} if same_computer else way["set"]
        )
        attempt, events = Attempt(request), []
        async for event in attempt.events():
            events.append(event)
            if event["type"] != "sign_in":
                continue
            assert event["field"] == "address" and event["paste"] is not same_computer
            query = query_of(event["url"])
            back = f"{query['redirect_uri']}?code=the-code&state="
            for wrong in ("the-code", event["url"].partition("?")[0], f"{back}other"):
                with pytest.raises(InvalidRequestError, match="another page"):
                    attempt.paste_code(wrong)
            attempt.paste_code(f" {back}{query['state']}\n")
        assert events[-1]["type"] == "done", events[-1]


async def test_nobody_signing_in_says_so_for_each_way(issuer, monkeypatch):
    monkeypatch.setattr(browser, "SECONDS", 0.05)
    request = ConnectRequest("codex", "codex", same_computer=True)
    events = [event async for event in Attempt(request).events()]
    assert events[-1]["problem"]["id"] == "sign_in_failed"
    assert "Nobody finished" in events[-1]["problem"]["cause"]["text"]

    async def late(**_):
        raise TimeoutError

    monkeypatch.setattr(attempt_mod, "oauth_login", late)
    request = ConnectRequest("codex", "codex")
    events = [event async for event in Attempt(request).events()]
    assert events[-1]["problem"]["id"] == "code_expired"


async def test_openrouter_tells_the_browser_how_it_ended(issuer, monkeypatch):
    openrouter.keep_waiting("")

    async def exchange(code, verifier):
        assert code == "the-code" and len(verifier) >= 43
        return "sk-or-new"

    monkeypatch.setattr(openrouter, "_exchange", exchange)
    (shown, done), (status, html) = await _run("openrouter", same_computer=True)
    assert query_of(shown["url"])["callback_url"].startswith("http://localhost:")
    assert done["key"] == "sk-or-new"
    assert status == 200 and "KohakuTerrarium can use OpenRouter now" in html

    async def used(code, verifier):
        raise problem("code_expired", "new_code", "other_way")

    monkeypatch.setattr(openrouter, "_exchange", used)
    (_, end), (status, html) = await _run("openrouter", same_computer=True)
    assert end["problem"]["id"] == "code_expired"
    assert status == 400 and "You are signed in" not in html


async def test_a_denied_openrouter_sign_in_is_a_problem():
    async def show(url, paste):
        query = query_of(url)
        back = f"{query['callback_url']}?error=access_denied&state={query['state']}"
        asyncio.get_running_loop().run_in_executor(None, visit, back)

    with pytest.raises(SetupProblem) as failed:
        await openrouter.sign_in(show, None, same_computer=True)
    assert failed.value.problem.id == "sign_in_failed"


@pytest.mark.parametrize("held", ["begins", "is looked for"])
async def test_a_sign_in_that_begins_is_the_one_every_page_finds(held, monkeypatch):
    """A page looks what is being connected while another one begins a sign-in."""
    flow, reached, go_on = SetupFlow(), threading.Event(), threading.Event()
    write, read = state.update, state.load

    def hold():
        reached.set()
        assert go_on.wait(30)

    def update(**changes):
        write(**changes)
        if held == "begins" and changes.get("trying"):
            hold()

    def load():
        if held == "is looked for" and not reached.is_set():
            hold()
        return read()

    async def begin():
        return await flow.begin_attempt(ConnectRequest("openrouter"))

    async def waits(self):
        self._code = asyncio.get_running_loop().create_future()
        await self._code

    monkeypatch.setattr(Attempt, "_connect", waits)
    monkeypatch.setattr(state, "update", update)
    monkeypatch.setattr(state, "load", load)
    first, second = begin, flow.attempt
    if held == "is looked for":
        first, second = second, first
    one = asyncio.create_task(first())
    await asyncio.to_thread(reached.wait)
    other = asyncio.create_task(second())
    # The second one gets as far as it can before the first goes on.
    await asyncio.wait({other}, timeout=0.2)
    go_on.set()
    found = await asyncio.gather(one, other)
    begun = found[held == "is looked for"]
    assert begun.running and await flow.attempt() is begun
    if held == "begins":
        assert found[1] is begun
    (await flow.attempt()).paste_code("the-code")
    await flow.end_attempt()
