"""Connecting by a sign-in: which way it takes, and what the browser and KT say."""

import asyncio

import pytest

from kohakuterrarium.llm.codex.sign_in import browser, flow
from kohakuterrarium.llm.codex.sign_in.flow import oauth_login
from kohakuterrarium.studio.setup.connect import attempt as attempt_mod
from kohakuterrarium.studio.setup.connect import openrouter
from kohakuterrarium.studio.setup.connect.attempt import Attempt
from kohakuterrarium.studio.setup.connect.request import ConnectRequest, Target
from kohakuterrarium.studio.setup.problems import SetupProblem, problem
from tests.helpers.logins.fake_codex_issuer import fake_codex_issuer, query_of, visit


@pytest.fixture
def issuer(monkeypatch):
    """The sign-in runs for real against loopback; the checks after it are left out."""

    async def connect(self, target: Target, wanted=""):
        self._emit("done", signed_in=target.signed_in, key=target.key)

    monkeypatch.setattr(attempt_mod, "oauth_login", oauth_login)
    monkeypatch.setattr(Attempt, "_connect_model", connect)
    with fake_codex_issuer(monkeypatch) as fake:
        yield fake


async def _run(kind, *, same_computer, answer="code=the-code"):
    """The events of an attempt and what the browser got at its end."""
    request = ConnectRequest(kind, kind, same_computer=same_computer)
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


async def test_a_refused_codex_sign_in_is_a_problem_with_its_reason(issuer):
    (_, end), page = await _run(
        "codex", same_computer=True, answer="error=access_denied"
    )
    found = end["problem"]
    assert found["id"] == "sign_in_failed"
    assert "did not allow it. (access_denied)" in found["detail"]
    assert [a["id"] for a in found["actions"]] == ["retry", "other_way"]
    assert page[0] == 400


async def test_nobody_signing_in_says_so_for_each_way(issuer, monkeypatch):
    monkeypatch.setattr(browser, "SECONDS", 0.05)
    request = ConnectRequest("codex", "codex", same_computer=True)
    events = [event async for event in Attempt(request).events()]
    assert events[-1]["problem"]["id"] == "sign_in_failed"
    assert "Nobody finished" in events[-1]["problem"]["detail"]

    async def late(**_):
        raise TimeoutError

    monkeypatch.setattr(attempt_mod, "oauth_login", late)
    request = ConnectRequest("codex", "codex")
    events = [event async for event in Attempt(request).events()]
    assert events[-1]["problem"]["id"] == "code_expired"


async def test_openrouter_tells_the_browser_how_it_ended(issuer, monkeypatch):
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
