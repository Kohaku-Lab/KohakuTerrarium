"""Subscriptions: ChatGPT and Grok until the login ends, and the GLM Coding Plan.

Driven through the HTTP and WebSocket API as the page does it. Only the servers
of OpenAI, xAI and Zhipu are stand-ins, on loopback ports; the login files, the SDK and
the providers are the real ones.
"""

import base64
import json
import re
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.ws import changes as ws_changes
from kohakuterrarium.llm.codex import rate_limits
from kohakuterrarium.llm.grok.auth import XAI_HOST
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.utils.config_dir import config_dir
from tests.helpers.logins.fake_chatgpt import (
    PIXEL,
    FakeChatGPT,
    calls,
    fake_chatgpt,
    says,
)
from tests.helpers.logins.fake_codex_issuer import query_of, visit
from tests.helpers.logins.fake_glm import card, fake_glm, refuses
from tests.helpers.logins.fake_grok import FILES, VIDEO, FakeGrok, fake_grok

pytestmark = [pytest.mark.timeout(60), pytest.mark.real_llm_provider]

SETTINGS = "/api/settings"
# What xAI takes for a second of its standard video model.
PER_SECOND = 0.08
CREATURE = """\
name: painter
system_prompt: "You draw what is asked."
retry_policy: {base_delay: 0, jitter: 0}
outage: {first_wait: 0.05}
input: {type: none}
output: {type: stdout}
"""
CHATGPT = CREATURE + """\
llm: codex/gpt-6.1-sol
tools:
  - name: image_gen
  - name: web_search
    backend: codex
"""
GROK = CREATURE + """\
llm: grok-subscription/grok-4.7-subscription
"""
USAGE = {
    "plan_type": "pro",
    "rate_limit": {
        "primary_window": {
            "used_percent": 40,
            "limit_window_seconds": 18000,
            "reset_at": 1900000000,
        }
    },
    "credits": {"has_credits": True, "unlimited": False, "balance": 12},
    "rate_limit_reset_credits": {"available_count": 3},
    "additional_rate_limits": [
        {
            "metered_feature": "codex-review",
            "rate_limit": {"primary_window": {"used_percent": 5}},
        }
    ],
}
CREDIT = {
    "id": "credit-1",
    "reset_type": "primary",
    "status": "available",
    "granted_at": "2026-12-01T00:00:00Z",
}


@pytest.fixture
def chatgpt(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeChatGPT]:
    rate_limits.clear_cache()
    with fake_chatgpt(monkeypatch) as fake:
        yield fake
    rate_limits.clear_cache()


@pytest.fixture
def grok(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FakeGrok]:
    with fake_grok(monkeypatch, tmp_path) as fake:
        fake.picture = PIXEL
        yield fake


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[TestClient]:
    folder = tmp_path / "sessions"
    folder.mkdir()
    monkeypatch.setenv("KT_SESSION_DIR", str(folder))
    set_service(LocalTerrariumService(Terrarium(session_dir=str(folder))))
    with TestClient(create_app()) as test_client:
        yield test_client
    set_service(None)


def _sign_in(client: TestClient, way: str) -> list[dict]:
    """Sign in as the page does; a page of the browser is visited at once."""
    seen = []
    with client.stream(
        "POST", f"{SETTINGS}/codex-login-stream", params={"way": way}
    ) as answer:
        for line in answer.iter_lines():
            seen.append(json.loads(line))
            if url := seen[-1].get("url"):
                asked = query_of(url)
                back = f"{asked['redirect_uri']}?code=the-code&state={asked['state']}"
                assert visit(back)[0] == 200
    assert seen[-1]["event"] == "completed", seen
    return seen


def _open_chat(client: TestClient, tmp_path: Path, config: str = CHATGPT):
    folder = tmp_path / "painter"
    folder.mkdir()
    (folder / "config.yaml").write_text(config, encoding="utf-8")
    started = client.post(
        "/api/sessions/active/agents", json={"config_path": str(folder)}
    )
    assert started.status_code == 200, started.text
    ids = started.json()
    where = f"sessions/{ids['session_id']}/creatures/{ids['agent_id']}"
    return where, client.websocket_connect(f"/ws/{where}/chat")


def _turn(ws, message: str) -> str:
    """The text of one turn, with what comes after its work in the background."""
    ws.send_json({"type": "input", "content": message})
    text = ""
    while True:
        frame = ws.receive_json()
        match frame.get("type"):
            case "text":
                text += frame["content"]
            case "processing_end" if not frame.get("awaiting_background"):
                return text


def _made(client: TestClient, where: str) -> dict:
    """The pictures and videos of the session as the Cost section gets them."""
    session = where.split("/")[1]
    answer = client.get(
        f"/api/sessions/{session}/summary", params={"only": "subagents"}
    )
    assert answer.status_code == 200, answer.text
    return answer.json()["totals"]["subagents"]


def _refusal(ws, message: str) -> dict:
    """What the page is told of a turn that the service refuses."""
    ws.send_json({"type": "input", "content": message})
    while True:
        frame = ws.receive_json()
        if refusal := frame.get("refusal"):
            return refusal
        assert frame.get("type") != "processing_end", "the turn was not refused"


def _saved_login() -> dict:
    return json.loads((config_dir() / "codex-auth.json").read_text(encoding="utf-8"))


def _identity(account: str) -> str:
    """An identity token as OpenAI gives it, which names the account."""
    claims = {"https://api.openai.com/auth": {"chatgpt_account_id": account}}
    said = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
    return f"header.{said.rstrip('=')}.signature"


def _renews_to(chatgpt: FakeChatGPT, access: str) -> None:
    """The current login ends now; its refresh token gives ``access``."""
    chatgpt.good = {access}
    renewed = {"access_token": access, "refresh_token": f"r-{access}"}
    chatgpt.issuer.token = (200, {**renewed, "expires_in": 3600})


def test_chatgpt_from_the_sign_in_to_a_login_that_ends(
    client: TestClient,
    chatgpt: FakeChatGPT,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert client.get(f"{SETTINGS}/codex-status").json() == {"authenticated": False}
    usage = client.get(f"{SETTINGS}/codex-usage").json()
    assert usage["status"] == "not_logged_in"
    left = client.get("/api/usage/plan?provider=codex").json()
    assert left == {"status": "no_data", "windows": []}
    refused = client.post(f"{SETTINGS}/codex-reset-consume", json={})
    assert refused.status_code == 401

    # The code first, then the page of the browser: both end in the same login.
    chatgpt.issuer.token[1]["id_token"] = _identity("account-7")
    shown, *_, done = _sign_in(client, "code")
    assert (shown["event"], shown["user_code"]) == ("device_code", "ABCD-1234")
    assert done["event"] == "completed"
    assert _sign_in(client, "browser")[-1]["event"] == "completed"
    assert client.get(f"{SETTINGS}/codex-status").json() == {
        "authenticated": True,
        "expired": False,
    }

    chatgpt.usage = None
    assert client.get(f"{SETTINGS}/codex-usage").json()["status"] == "no_data_yet"

    # What the plan has left, as the server says it now.
    chatgpt.usage = USAGE
    chatgpt.credits = None
    credits = client.get(f"{SETTINGS}/codex-usage").json()["reset_credits"]
    assert credits == {"available_count": 3, "credits": []}
    chatgpt.credits = {"available_count": 1, "credits": [CREDIT, "not a credit"]}
    usage = client.get(f"{SETTINGS}/codex-usage").json()
    assert chatgpt.account == "account-7"
    plan, review = usage["snapshots"]
    assert (usage["status"], usage["source"]) == ("ok", "live")
    assert (plan["plan_type"], plan["credits"]["balance"]) == ("pro", "12")
    assert plan["primary"] == {
        "used_percent": 40.0,
        "window_minutes": 300,
        "resets_at": 1900000000,
    }
    assert (review["limit_id"], review["primary"]["used_percent"]) == (
        "codex_review",
        5.0,
    )
    left = client.get("/api/usage/plan?provider=codex").json()
    assert left["status"] == "ok"
    assert [(w["name"], w["minutes"], w["used_percent"]) for w in left["windows"]] == [
        ("", 300, 40.0),
        ("", None, 5.0),
    ]
    credits = usage["reset_credits"]
    assert credits["available_count"] == 1
    assert [credit["id"] for credit in credits["credits"]] == ["credit-1"]
    for code, outcome in (
        ("reset", "reset"),
        ("nothing_to_reset", "nothingToReset"),
        ("no_credit", "noCredit"),
        ("already_redeemed", "alreadyRedeemed"),
    ):
        chatgpt.outcome = code
        spent = client.post(
            f"{SETTINGS}/codex-reset-consume",
            json={"idempotency_key": "once", "credit_id": "credit-1"},
        )
        assert spent.json() == {"outcome": outcome, "idempotency_key": "once"}
        assert chatgpt.requests.pop() == (
            "consume",
            {"redeem_request_id": "once", "credit_id": "credit-1"},
        )
    unnamed = client.post(f"{SETTINGS}/codex-reset-consume", json={"credit_id": ""})
    assert unnamed.status_code == 422 and not chatgpt.requests
    # Without a key KT makes one and tells it, so that a second try spends nothing more.
    spent = client.post(f"{SETTINGS}/codex-reset-consume", json={}).json()
    assert spent["idempotency_key"]
    sent = {"redeem_request_id": spent["idempotency_key"]}
    assert chatgpt.requests.pop() == ("consume", sent)
    # A login that ended is told as such, everything else as a fault over there.
    for outcome, told in ((None, 502), (503, 502), (401, 401)):
        chatgpt.outcome = outcome
        spent = client.post(f"{SETTINGS}/codex-reset-consume", json={})
        assert spent.status_code == told
    chatgpt.requests.clear()

    where, chat = _open_chat(client, tmp_path)
    with chat as ws:
        chatgpt.turns = [says("Good morning.")]
        assert _turn(ws, "hello") == "Good morning."
        assert chatgpt.asked[-1][0] == "socket"

        # The server ends the login early: the turn goes on with a renewed one.
        _renews_to(chatgpt, "second")
        chatgpt.turns = [
            calls("image_gen", prompt="a red fish"),
            [*says("It is drawn.", "commentary"), *says("Here is the fish.")],
        ]
        assert _turn(ws, "draw a fish") == "It is drawn.\n\nHere is the fish."
        assert (_saved_login()["access_token"], _saved_login()["refresh_token"]) == (
            "second",
            "r-second",
        )
        assert chatgpt.accounts["generations"] == "account-7"
        drawn = client.get(f"/api/{where}/history").text
        assert "generated_images" in drawn

        # Drawing over the picture that is in the chat, again with an ended login.
        # The socket closes in the middle of it: the turn goes on over HTTP.
        chatgpt.sockets = False
        _renews_to(chatgpt, "third")
        chatgpt.turns = [
            calls("image_gen", prompt="now blue", num_last_images_to_include=1),
            says("Now it is blue."),
        ]
        assert _turn(ws, "make it blue") == "Now it is blue."
        # The socket only took what is new; HTTP gets each message as it came.
        (_, added), (way, whole) = chatgpt.asked[-2:]
        assert added["previous_response_id"] and "It is drawn." not in str(added)
        assert way == "http"
        assert [
            (item["phase"], item["content"][0]["text"])
            for item in whole["input"]
            if item.get("role") == "assistant"
        ] == [
            ("final_answer", "Good morning."),
            ("commentary", "It is drawn."),
            ("final_answer", "Here is the fish."),
        ]
        (made, first), (edited, second) = chatgpt.requests
        assert (made, first["prompt"]) == ("generations", "a red fish")
        assert (edited, second["prompt"]) == ("edits", "now blue")
        assert "data:image/png;base64," in json.dumps(second)
        # Both are counted, with what they cost by API; the plan pays them.
        made = _made(client, where)
        assert (made["pictures"], made["covered_media"], made["unpriced_media"]) == (
            2,
            2,
            0,
        )
        by_tokens = 2 * (100 * 5 + 1000 * 30) / 1_000_000
        assert made["covered_usd"] == made["cost_usd"] == pytest.approx(by_tokens)

        # A search whose login ends after the model asked for it.
        def asks_for_a_search():
            _renews_to(chatgpt, "fourth")
            return calls("web_search", query="axolotl gills")

        chatgpt.headers = {
            "x-codex-primary-used-percent": "61.5",
            "x-codex-primary-window-minutes": "300",
            "x-codex-review-primary-used-percent": "7",
            "x-codex-credits-has-credits": "true",
            "x-codex-credits-unlimited": "false",
            "x-codex-promo-message": "Twice the limits this week",
        }
        found = says("Axolotls keep their gills.")
        found[0]["content"][0]["annotations"] = [
            {
                "type": "url_citation",
                "url": "https://example.org/axolotl?utm_source=openai",
                "title": "Axolotl",
                "start_index": 0,
                "end_index": 8,
            }
        ]
        looked = {
            "type": "web_search_call",
            "action": {
                "type": "search",
                "query": "axolotl gills",
                "sources": [
                    {"type": "url", "url": "https://example.org/axolotl"},
                    {"type": "url", "url": "https://example.com/gills"},
                ],
            },
        }
        chatgpt.turns = [
            asks_for_a_search,
            [looked, *found],
            says("They keep them for life."),
        ]
        assert _turn(ws, "do they keep gills?") == "They keep them for life."
        asked, search, answered = chatgpt.asked[-3:]
        assert {way for way, _ in (asked, search, answered)} == {"http"}
        assert search[1]["tool_choice"] == {"type": "web_search"}
        result = json.dumps(answered[1]["input"])
        assert "1. [Axolotl](https://example.org/axolotl" in result
        assert "2. [example.com](https://example.com/gills)" in result
        assert "3. [" not in result

        # The login has to be renewed while its server is down: the turn waits.
        _renews_to(chatgpt, "after the wait")
        chatgpt.issuer.down = 6
        chatgpt.turns = [says("Here again.")]
        assert _turn(ws, "still there?") == "Here again."
        assert chatgpt.issuer.down == 0

        # It is refused for good: the page leads to the sign-in, not to a wait.
        chatgpt.good = set()
        chatgpt.issuer.token = (400, {"error": "invalid_grant"})
        # The page hears that the turn can go on long before its next look.
        monkeypatch.setattr(ws_changes, "BEAT_SECONDS", 3600.0)
        session = where.split("/")[1]
        with client.websocket_connect("/ws/changes") as news:
            news.send_json({"watch": [f"session:{session}"]})
            assert news.receive_json()["type"] == "watching"
            asked = len(chatgpt.issuer.requests)
            refusal = _refusal(ws, "and now?")
            assert (refusal["kind"], refusal["service"]) == ("expired", "ChatGPT")
            assert "note" not in refusal and "said" not in refusal
            assert len(chatgpt.issuer.requests) == asked + 1
            cut_off = False
            while not cut_off:
                assert news.receive_json()["type"] == "changed"
                open_now = client.get(f"/api/sessions/active/{session}").json()
                cut_off = open_now["creatures"][0]["turn"].get("cut_off")

    # A token refused before its time is renewed for the usage as well, and only a login
    # that cannot be renewed is told as ended.
    assert client.get(f"{SETTINGS}/codex-usage").json()["status"] == "auth_expired"
    _renews_to(chatgpt, "for the usage")
    login = config_dir() / "codex-auth.json"
    stale = {**_saved_login(), "access_token": "refused", "expires_at": 9e9}
    login.write_text(json.dumps(stale), encoding="utf-8")
    usage = client.get(f"{SETTINGS}/codex-usage").json()
    assert (usage["status"], usage["source"]) == ("ok", "live")
    assert _saved_login()["access_token"] == "for the usage"

    # The usage page is down: what the last answers said is shown in its place.
    chatgpt.usage = None
    usage = client.get(f"{SETTINGS}/codex-usage").json()
    assert (usage["status"], usage["source"]) == ("ok", "cache")
    assert usage["promo_message"] == "Twice the limits this week"
    assert [s["primary"]["used_percent"] for s in usage["snapshots"]] == [61.5, 7.0]

    # Nothing renews the login any more: the page says so before anybody writes.
    chatgpt.issuer.token = (400, {"error": "invalid_grant"})
    login.write_text(json.dumps({**_saved_login(), "expires_at": 1}), encoding="utf-8")
    assert client.get(f"{SETTINGS}/codex-status").json()["expired"] is True
    assert client.get(f"{SETTINGS}/codex-usage").json()["status"] == "auth_expired"


def _connect(client: TestClient, request: dict, bring=None) -> list[dict]:
    """The events of an attempt of the setup page; ``bring`` gives what is pasted."""
    seen, name = [], ""
    with client.stream("POST", "/api/setup/connect", json=request) as answer:
        for line in answer.iter_lines():
            event = json.loads(line)
            name = event.get("attempt", name)
            if event["type"] in ("ping", "attempt"):
                continue
            seen.append(event)
            for status, code in bring(event) if event["type"] == "sign_in" else ():
                body = {"attempt": name, "code": code}
                pasted = client.post("/api/setup/code", json=body)
                assert pasted.status_code == status, pasted.text
    return seen


def test_chatgpt_from_a_server_far_away_for_an_account_without_the_first_model(
    client, chatgpt
):
    """The setup page signs in once, whatever is refused after it, and counts the
    account as connected only when a model has answered."""
    chatgpt.issuer.user_code = (404, {})
    chatgpt.models = ["gpt-6.2-sol", "gpt-6-luna"]
    chatgpt.withheld = {"gpt-6.2-sol"}
    chatgpt.sockets = False
    request = {"kind": "codex"}
    problem = _connect(client, request)[-1]["problem"]
    way = problem["actions"][0]
    assert (problem["id"], way["id"]) == ("sign_in_failed", "by_browser")

    def bring(event):
        """The address of the page itself first, then the one at which it ended."""
        query = query_of(event["url"])
        ended = f"{query['redirect_uri']}?code=the-code&state={query['state']}"
        return [(400, event["url"].partition("&state=")[0]), (200, ended)]

    request |= way["set"]
    problem = _connect(client, request, bring)[-1]["problem"]
    assert problem["id"] == "model_unavailable"
    assert "with a ChatGPT account" in problem["said"]["text"]
    choose = problem["actions"][0]
    assert (choose["id"], choose["models"]) == ("choose_model", ["gpt-6-luna"])
    view = client.get("/api/setup").json()
    assert view["needed"] and not view["connected"]

    chatgpt.turns = [says("ok")]
    request |= {"model": choose["models"][0], **choose["set"]}
    events = _connect(client, request)
    assert "sign_in" not in {event["type"] for event in events}
    assert events[-1]["model"] == "codex/gpt-6-luna", events[-1]
    assert client.get("/api/setup").json()["connected"]
    exchanges = [path for path, _ in chatgpt.issuer.requests if path == "/oauth/token"]
    assert len(exchanges) == 1


def test_the_login_of_the_codex_command_is_used_and_stays_its_own(
    client: TestClient, chatgpt: FakeChatGPT, tmp_path: Path
) -> None:
    path = login_consent.login_path(login_consent.CODEX_CLI)
    path.parent.mkdir(parents=True, exist_ok=True)
    theirs = {
        "OPENAI_API_KEY": None,
        "tokens": {
            "access_token": "access",
            "refresh_token": "theirs",
            "id_token": "identity",
            "account_id": "account-1",
        },
        "last_refresh": "2026-01-01T00:00:00.000000Z",
        "kept_by_the_command": {"a": 1},
    }
    path.write_text(json.dumps(theirs), encoding="utf-8")
    assert client.get(f"{SETTINGS}/codex-status").json() == {"authenticated": False}

    login_consent.choose("codex")
    assert client.get(f"{SETTINGS}/codex-status").json() == {
        "authenticated": True,
        "expired": True,
    }
    _renews_to(chatgpt, "renewed")
    _, chat = _open_chat(client, tmp_path)
    with chat as ws:
        chatgpt.turns = [says("Hello from their login.")]
        assert _turn(ws, "hello") == "Hello from their login."
    assert chatgpt.issuer.requests[-1][1]["refresh_token"] == "theirs"
    assert client.get(f"{SETTINGS}/codex-usage").status_code == 200
    assert chatgpt.account == "account-1"

    # The command finds a login that works, and everything else it had written.
    now = json.loads(path.read_text(encoding="utf-8"))
    assert now["tokens"] == {
        **theirs["tokens"],
        "access_token": "renewed",
        "refresh_token": "r-renewed",
    }
    assert now["kept_by_the_command"] == {"a": 1}
    assert now["last_refresh"][:4] == time.strftime("%Y", time.gmtime())
    assert not (config_dir() / "codex-auth.json").exists()


def test_grok_with_the_login_of_its_command_until_that_cannot_renew_it(
    client: TestClient, grok: FakeGrok, tmp_path: Path
) -> None:
    def usage() -> dict:
        return client.get(f"{SETTINGS}/grok-usage").json()

    grok.signs_in("first")
    auth = grok.home / "auth.json"
    logins = json.loads(auth.read_text(encoding="utf-8"))
    both = {"cursor::session": {"key": "cursor"}, **logins}
    auth.write_text(json.dumps(both), encoding="utf-8")
    grok.good = {"first"}
    assert client.get(f"{SETTINGS}/grok-status").json()["authenticated"] is False
    assert usage()["status"] == "not_logged_in"
    # A key is no way in, so none is kept.
    key = {"provider": "grok-subscription", "key": "unused"}
    refused = client.post(f"{SETTINGS}/keys", json=key)
    assert refused.status_code == 400 and "grok login" in refused.json()["detail"]

    login_consent.choose("grok-subscription")
    status = client.get(f"{SETTINGS}/grok-status").json()
    assert (status["authenticated"], status["source"]) == (True, "grok-cli")
    assert "first" not in json.dumps(status)
    assert usage()["window"]["used_percent"] == 12.5
    assert grok.versions == {"1.2.3"}

    # The server ends the login early: the command is asked for the next one.
    grok.ends_login("second")
    grok.used = 30.0
    assert usage()["window"]["used_percent"] == 30.0

    where, chat = _open_chat(client, tmp_path, GROK)
    with chat as ws:
        grok.turns = ["Good morning."]
        assert _turn(ws, "hello") == "Good morning."
        grok.ends_login("third")
        grok.turns = [("image_gen", {"prompt": "a red fish"}), "Here it is."]
        assert _turn(ws, "draw a fish") == "Here it is."

        # The picture that KT keeps is what the next request draws over.
        history = client.get(f"/api/{where}/history").text
        picture = re.search(r"/api/sessions/[^\"\\]+?\.png", history).group()
        assert client.get(picture).content == base64.b64decode(PIXEL)
        grok.ends_login("fourth")
        grok.turns = [
            (
                "grok_image_gen",
                {"prompt": "now blue", "action": "edit", "image_url": picture},
            ),
            "Blue now.",
        ]
        assert _turn(ws, "make it blue") == "Blue now."
        edit = next(r for r in reversed(grok.requests) if r[1] == "/v1/images/edits")
        assert edit[2] == "fourth"
        assert edit[3]["image"]["url"] == f"data:image/png;base64,{PIXEL}"

        # A video takes a while, then KT fetches and keeps it; it is paid by now, so
        # a server that fails for a moment is asked again.
        done = {"url": f"https://{FILES}/video.mp4", "duration": 5}
        grok.video = [{"status": "pending"}, 503, {"status": "done", "video": done}]
        grok.failed_downloads = 1
        film = {"prompt": "it swims", "input_image": picture, "duration": 5}
        grok.turns = [("video_gen", film), "It swims."]
        assert _turn(ws, "let it swim") == "It swims."
        history = client.get(f"/api/{where}/history").text
        video = re.search(r"/api/sessions/[^\"\\]+?\.mp4", history).group()
        assert client.get(video).content == VIDEO
        assert (FILES, "/video.mp4", "") in [r[:3] for r in grok.requests]

        # The dollars that xAI names, and five seconds by its list.
        made = _made(client, where)
        assert (made["pictures"], made["videos"], made["covered_media"]) == (2, 1, 3)
        assert made["covered_usd"] == pytest.approx(2 * 0.04 + 5 * PER_SECOND)

        # What xAI refuses to film is said to the creature.
        grok.video = [{"status": "failed", "error": {"code": "moderated"}}]
        grok.turns = [("video_gen", {"prompt": "no"}), "It was refused."]
        assert _turn(ws, "and this") == "It was refused."
        assert "code=moderated" in json.dumps(grok.chats[-1]["messages"][-1])
        assert _made(client, where)["videos"] == 1

        # The command has no newer login: the one of OpenCode takes over.
        grok.good = {"open"}
        login = {"xai": {"access": "open", "expires": (time.time() + 86400) * 1000}}
        login_consent.login_path(login_consent.OPENCODE).write_text(json.dumps(login))
        login_consent.choose("grok-subscription")
        assert usage()["status"] == "auth_expired"
        grok.turns = ["Still here."]
        assert _turn(ws, "are you there?") == "Still here."
        assert grok.requests[-1][:3] == (XAI_HOST, "/v1/chat/completions", "open")


def test_glm_shows_its_quota_and_uses_the_card_that_was_asked_for(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def left(provider: str = "glm-coding") -> dict:
        return client.get("/api/usage/plan", params={"provider": provider}).json()

    def use(card_id: str, provider: str = "glm-coding") -> dict:
        body = {"provider": provider, "card": card_id}
        answer = client.post("/api/usage/plan/reset-card", json=body)
        assert answer.status_code == 200, answer.text
        return answer.json()

    with fake_glm(monkeypatch) as glm:
        assert left() == {"status": "no_data", "windows": []}
        assert use("week:DIRECT:3") == {"outcome": "gone"}
        assert not glm.hosts

        key = {"provider": "glm-coding", "key": "glm-key"}
        assert client.post(f"{SETTINGS}/keys", json=key).status_code == 200
        backends = client.get(f"{SETTINGS}/backends").json()["backends"]
        assert [one["name"] for one in backends if one["plan_windows"]] == [
            "glm-coding"
        ]
        # A key that is paid by use has no plan, so nothing is said of one.
        assert left() == {"status": "no_data", "windows": []}

        until = (time.time() + 3600) * 1000
        glm.limits = [
            {"type": "TIME_LIMIT", "unit": 5, "number": 1, "percentage": 3},
            {"type": "TOKENS_LIMIT", "unit": 3, "number": 5, "percentage": 88}
            | {"nextResetTime": until},
            {"type": "TOKENS_LIMIT", "unit": 6, "number": 1, "percentage": 41},
        ]
        glm.five_hour = [card(1, "2099-03-01 23:59:59")]
        glm.week = [
            card(2, "2099-02-01 23:59:59"),
            card(3, "2099-01-01 23:59:59"),
            card(4, "2098-01-01 23:59:59", available=False),
        ]
        told = left()
        assert told["status"] == "ok"
        assert [
            (one["minutes"], one["used_percent"], one["resets_at"])
            for one in told["windows"]
        ] == [(300, 88, pytest.approx(until / 1000)), (10080, 41, None)]
        assert [one["id"] for one in told["reset_cards"]] == [
            "week:DIRECT:3",
            "week:DIRECT:2",
            "five_hour:DIRECT:1",
        ]
        # Looking uses none.
        assert glm.used == []

        assert use("week:DIRECT:3") == {"outcome": "used"}
        sent = glm.used.pop()
        assert sent.pop("requestId")
        assert sent == {
            "targetType": "PERSONAL",
            "resetType": "WEEK",
            "recordId": 3,
            "grantType": "DIRECT",
        }
        # It is asked for a second time, as from another page: no other card goes for it.
        assert use("week:DIRECT:3") == {"outcome": "gone"}
        assert glm.used == []

        glm.next_use = refuses("重置卡不可用")
        refused = {"outcome": "refused", "message": "重置卡不可用"}
        assert use("five_hour:DIRECT:1") == refused
        glm.next_use = 502
        assert use("five_hour:DIRECT:1") == {"outcome": "unknown"}
        glm.next_use = {}
        assert use("five_hour:DIRECT:1") == {"outcome": "unknown"}
        assert len(glm.used) == 3

        # The international site is a provider of one's own, here with the plan of a team.
        body = {
            "name": "zai-plan",
            "backend_type": "anthropic",
            "base_url": "https://api.z.ai/api/anthropic",
        }
        assert client.post(f"{SETTINGS}/backends", json=body).status_code == 200
        key = {"provider": "zai-plan", "key": "glm-key"}
        assert client.post(f"{SETTINGS}/keys", json=key).status_code == 200
        glm.hosts.clear()
        glm.team_limits, glm.limits = glm.limits[1:], []
        assert [one["minutes"] for one in left("zai-plan")["windows"]] == [300, 10080]
        assert glm.hosts == {"api.z.ai"}

        glm.key = "another"
        assert left() == {"status": "unavailable", "windows": []}
        assert use("five_hour:DIRECT:1")["outcome"] == "refused"
