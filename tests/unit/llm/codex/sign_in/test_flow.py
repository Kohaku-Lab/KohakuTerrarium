"""Signing in to Codex against a login server on loopback."""

import asyncio
import base64
import hashlib
import json
import socket

import pytest

from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.codex.sign_in import browser, code, flow

# the original: every test gets one that refuses in its place
from kohakuterrarium.llm.codex.sign_in.flow import oauth_login
from kohakuterrarium.llm.sign_in.failure import SignInFailed
from kohakuterrarium.utils.config_dir import config_dir
from tests.helpers.fake_codex_issuer import fake_codex_issuer, query_of, visit


@pytest.fixture
def issuer(monkeypatch):
    monkeypatch.setattr(flow, "has_browser", lambda: True)
    with fake_codex_issuer(monkeypatch) as fake:
        yield fake


class _Person:
    """Follows what the sign-in shows; ``answer`` completes the page in the browser."""

    def __init__(self, answer="code=the-code"):
        self.answer = answer
        self.url = ""
        self.codes: list[tuple] = []
        self.page = None

    def on_browser_url(self, url):
        self.url = url
        query = query_of(url)
        back = f"{query['redirect_uri']}?{self.answer}&state={query['state']}"
        self.page = asyncio.create_task(asyncio.to_thread(visit, back))

    async def on_device_code(self, *shown):
        self.codes.append(shown)

    async def sign_in(self, **options):
        return await asyncio.wait_for(
            oauth_login(
                on_browser_url=self.on_browser_url,
                on_device_code=self.on_device_code,
                **{"open_browser": False, **options},
            ),
            20,
        )


async def test_the_browser_sign_in_sends_what_the_login_server_expects(issuer):
    person = _Person()
    tokens = await person.sign_in()
    query = query_of(person.url)
    state, challenge = query.pop("state"), query.pop("code_challenge")
    back = f"http://127.0.0.1:{browser.PORTS[0]}/auth/callback"
    assert person.url.startswith(f"{issuer.url}/oauth/authorize?")
    assert query == {
        "response_type": "code",
        "client_id": "app_EMoamEEZ73f0CkXaXp7hrann",
        "redirect_uri": back,
        "scope": "openid profile email offline_access",
        "code_challenge_method": "S256",
        "id_token_add_organizations": "true",
        "codex_cli_simplified_flow": "true",
        "originator": "kohakuterrarium",
    }
    assert len(state) >= 43
    [(path, sent)] = issuer.requests
    digest = hashlib.sha256(sent.pop("code_verifier").encode()).digest()
    assert base64.urlsafe_b64encode(digest).decode().rstrip("=") == challenge
    assert path == "/oauth/token"
    assert sent == {
        "grant_type": "authorization_code",
        "client_id": query["client_id"],
        "code": "the-code",
        "redirect_uri": back,
    }
    assert (await person.page)[0] == 200
    assert person.codes == []
    saved = CodexTokens.load(config_dir() / "codex-auth.json")
    assert saved.access_token == tokens.access_token == "access"
    assert (saved.refresh_token, saved.id_token) == ("refresh", "identity")


def test_the_ports_are_those_the_login_server_accepts():
    assert browser.PORTS == (1455, 1457)


async def test_the_browser_opens_unless_the_caller_shows_the_page(issuer, monkeypatch):
    opened = []

    async def open_page(url):
        opened.append(url)

    monkeypatch.setattr(flow, "open_page", open_page)
    person = _Person()
    await person.sign_in(open_browser=True)
    assert opened == [person.url]
    await _Person().sign_in()
    assert len(opened) == 1


async def test_with_one_port_taken_the_other_is_used_and_with_both_the_code(issuer):
    with socket.socket() as first, socket.socket() as second:
        first.bind(("127.0.0.1", browser.PORTS[0]))
        first.listen()
        person = _Person()
        await person.sign_in()
        assert f":{browser.PORTS[1]}/" in query_of(person.url)["redirect_uri"]
        second.bind(("127.0.0.1", browser.PORTS[1]))
        second.listen()
        person = _Person()
        await person.sign_in(way="browser")
    assert person.url == ""
    assert person.codes == [(f"{issuer.url}/codex/device", "ABCD-1234", 900)]


@pytest.mark.parametrize(
    "way, here, by_code",
    [("", True, False), ("", False, True), ("code", True, True)]
    + [("browser", False, False)],
)
async def test_only_one_way_is_shown(issuer, monkeypatch, way, here, by_code):
    monkeypatch.setattr(flow, "has_browser", lambda: here)
    person = _Person()
    await person.sign_in(way=way)
    assert (bool(person.codes), bool(person.url)) == (by_code, not by_code)
    asked = [path for path, _ in issuer.requests if "deviceauth" in path]
    assert bool(asked) == by_code


@pytest.mark.parametrize("ways", [("browser", "browser"), ("code", "browser")])
async def test_a_new_sign_in_ends_the_earlier_one(issuer, ways):
    issuer.confirmations = [(403, {})]
    shown = asyncio.Queue()
    options = {"open_browser": False, "on_browser_url": shown.put}
    options["on_device_code"] = lambda *code: shown.put(code)
    first = asyncio.create_task(oauth_login(way=ways[0], **options))
    await asyncio.wait_for(shown.get(), 5)
    person = _Person()
    await person.sign_in(way=ways[1])
    with pytest.raises(SignInFailed, match="took the place") as ended:
        await asyncio.wait_for(first, 5)
    assert ended.value.kind == "replaced"
    # the earlier one gave its port back first
    back = query_of(person.url)["redirect_uri"]
    assert f":{browser.PORTS[0]}/" in back


async def test_of_three_at_once_the_last_one_stays(issuer):
    people = [_Person("none=1"), _Person("none=1"), _Person()]
    ended = await asyncio.gather(
        *(person.sign_in(way="browser") for person in people), return_exceptions=True
    )
    assert [getattr(end, "kind", "") for end in ended] == ["replaced", "replaced", ""]
    assert ended[2].access_token == "access"


async def test_a_cancelled_sign_in_frees_its_port_and_stays_cancelled(issuer):
    shown = asyncio.Event()
    login = asyncio.create_task(
        oauth_login(
            way="browser", open_browser=False, on_browser_url=lambda _: shown.set()
        )
    )
    await asyncio.wait_for(shown.wait(), 5)
    login.cancel()
    with pytest.raises(asyncio.CancelledError):
        await login
    with socket.socket() as s:
        s.bind(("127.0.0.1", browser.PORTS[0]))


async def test_an_unknown_way_is_refused():
    with pytest.raises(ValueError, match="telepathy"):
        await oauth_login(way="telepathy")


async def test_a_refused_exchange_saves_nothing_and_says_why(issuer):
    issuer.token = (400, {"error": {"message": "code already used"}})
    person = _Person()
    with pytest.raises(SignInFailed, match="HTTP 400: code already used"):
        await person.sign_in()
    status, html = await person.page
    assert status == 400 and "code already used" in html
    assert not (config_dir() / "codex-auth.json").exists()


async def test_a_login_that_cannot_be_saved_is_no_success(issuer, monkeypatch):
    def full(self, path=None):
        raise OSError("disk full")

    monkeypatch.setattr(CodexTokens, "save", full)
    person = _Person()
    with pytest.raises(SignInFailed, match="could not be saved.*disk full"):
        await person.sign_in()
    assert (await person.page)[0] == 400


async def test_a_login_server_out_of_reach_is_said(issuer, monkeypatch):
    monkeypatch.setattr(code.auth, "ISSUER", "http://127.0.0.1:1")
    with pytest.raises(SignInFailed) as failed:
        await _Person().sign_in(way="code")
    assert failed.value.kind == "unreachable"


async def test_the_code_waits_until_it_is_confirmed(issuer, monkeypatch):
    pauses = []

    async def sleep(seconds):
        pauses.append(seconds)

    monkeypatch.setattr(code.asyncio, "sleep", sleep)
    done = issuer.confirmations[0]
    issuer.confirmations = [(403, {}), (404, {}), (429, {}), done]
    tokens = await code.code_login(_Person().on_device_code)
    assert tokens.access_token == "access"
    assert pauses == [1, 1, 6]
    path, sent = issuer.requests[-1]
    assert path == "/oauth/token" and sent["code_verifier"] == "their-verifier"
    assert sent["redirect_uri"] == f"{issuer.url}/deviceauth/callback"
    asked = [
        body for path, body in issuer.requests if path.endswith("deviceauth/token")
    ]
    assert asked[0] == {"device_auth_id": "device", "user_code": "ABCD-1234"}


@pytest.mark.parametrize(
    "answer, kind",
    [((404, {}), "code_off"), ((500, {}), "refused"), ((200, {}), "no_code")]
    + [((200, ["odd"]), "no_code")],
)
async def test_no_code_is_a_failure(issuer, answer, kind):
    issuer.user_code = answer
    with pytest.raises(SignInFailed) as failed:
        await _Person().sign_in(way="code")
    assert failed.value.kind == kind


async def test_a_refused_or_late_confirmation_ends_the_wait(issuer, monkeypatch):
    issuer.confirmations = [(400, {"error": "denied"})]
    with pytest.raises(SignInFailed, match="HTTP 400: denied"):
        await _Person().sign_in(way="code")
    monkeypatch.setattr(code, "SECONDS", 0)
    with pytest.raises(TimeoutError, match="not confirmed"):
        await _Person().sign_in(way="code")


async def test_without_anyone_to_show_it_the_log_says_where_to_go(issuer, monkeypatch):
    said = []
    monkeypatch.setattr(
        flow.logger, "warning", lambda text, **values: said.append(json.dumps(values))
    )
    await asyncio.wait_for(oauth_login(way="code"), 20)
    assert "ABCD-1234" in said[0] and "/codex/device" in said[0]
