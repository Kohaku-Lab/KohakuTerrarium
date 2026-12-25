"""``cli/gem/chat.py``: connecting a chat app, and who is heard in it."""

import io

import pytest

from kohakuterrarium.cli.gem import chat as chat_module
from kohakuterrarium.utils.wording.language import LANGUAGES, prefer

from tests.unit.cli.gem.conftest import run

CHAT = "/api/gems/ruby/chat"
APP = {
    "name": "discord",
    "title": "Discord",
    "package": "kt-biome",
    "steps": ["Open [the page](https://x.y) and press **New**."],
}
PLACE = {
    "key": "l1/9/8",
    "id": "9/8",
    "address": "#work",
    "where": "Office",
    "kind": "group",
    "everybody": False,
    "people": {"1": "Ann"},
    "passers_by": {"2": "Eve"},
    "problem": None,
}
LINK = {
    "id": "l1",
    "app": "discord",
    "name": "Rubybot",
    "owner": "Ann",
    "invite_url": "https://invite",
    "pair": {"code": "c0de", "url": "https://t/start=c0de"},
    "state": "connected",
    "problems": [],
    "places": [],
}


@pytest.mark.parametrize(
    ("problem", "words"),
    [
        (
            {
                "text": "The chat app did not answer (ConnectError). Look whether this "
                "computer is online, then try again.",
                "key": "no_answer",
                "values": {"error": "ConnectError"},
            },
            "有沒有連上網路",
        ),
        (
            {"text": "Discord does not know it.", "key": "token", "values": {"n": "3"}},
            "這裡 (https://x)不認得這個 token，第 3 次",
        ),
    ],
    ids=["the words of KT", "the words of the package"],
)
def test_what_a_chat_app_refuses_is_said_in_the_language_of_the_user(
    server, typed, capsys, problem, words
):
    _asked, answers = server
    app = {
        **APP,
        "errors_i18n": {
            "zh-TW": {"token": "[這裡](https://x)不認得這個 token，第 {n} 次"}
        },
    }
    refused = {"detail": problem["text"], "problem": problem}
    answers[CHAT] = (200, {"apps": [app], "links": []})
    answers[f"{CHAT}/links"] = (400, refused)
    prefer("zh-TW")
    try:
        assert run("connect", "ruby") == 1
    finally:
        prefer(None)
    said = capsys.readouterr().err
    assert words in said and problem["text"] not in said


@pytest.fixture
def typed(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(" secret \n"))
    monkeypatch.setattr(chat_module, "system_language", lambda: "zh-TW")
    monkeypatch.setattr(chat_module.time, "sleep", lambda _seconds: None)


def test_connect_waits_for_the_first_word(server, typed, capsys):
    asked, answers = server
    looks = iter([[], [], [{**LINK, "places": [PLACE]}]])
    answers[CHAT] = lambda: (200, {"apps": [APP], "links": next(looks)})
    answers[f"{CHAT}/links"] = (
        200,
        {**LINK, "problems": [{"text": "Click [Save](https://s)."}]},
    )
    assert run("connect", "ruby") == 0
    body = {"app": "discord", "token": "secret", "language": "zh-TW"}
    assert asked[1] == ("POST", f"{CHAT}/links", body)
    out, err = capsys.readouterr()
    assert "1. Open the page (https://x.y) and press New." in err
    assert "! Click Save (https://s)." in err and "https://invite" in err
    assert "https://t/start=c0de" in err and "knows you: c0de" in err
    assert "#work in Office  a group" in out
    assert "secret" not in out + err


def test_connect_without_an_app(server, typed, capsys):
    _, answers = server
    answers[CHAT] = (200, {"apps": [], "links": []})
    assert run("connect", "ruby") == 1
    assert "kt install @kt-biome" in capsys.readouterr().err
    answers[CHAT] = (200, {"apps": [APP, {**APP, "name": "tele"}], "links": []})
    assert run("connect", "ruby") == 1
    assert "--app: discord, tele" in capsys.readouterr().err


@pytest.mark.parametrize("said", ["2", "tele", "TELEGRAM"])
def test_who_sits_at_a_terminal_picks_the_app_and_reads_its_steps(
    server, typed, capsys, monkeypatch, said
):
    asked, answers = server
    terminal = io.StringIO(f"{said}\n")
    terminal.isatty = lambda: True
    monkeypatch.setattr("sys.stdin", terminal)
    monkeypatch.setattr(chat_module.getpass, "getpass", lambda _question: "secret")
    tele = {**APP, "name": "tele", "title": "Telegram"}
    tele["steps_i18n"] = {"zh-TW": ["打開 **BotFather**。"], "ja": ["開く"]}
    answers[CHAT] = (200, {"apps": [APP, tele], "links": []})
    answers[f"{CHAT}/links"] = (200, {**LINK, "app": "tele", "places": [PLACE]})
    assert run("connect", "ruby") == 0
    assert asked[1][2]["app"] == "tele"
    err = capsys.readouterr().err
    assert "1. 打開 BotFather。" in err and "開く" not in err


@pytest.mark.parametrize("language", LANGUAGES[1:])
def test_the_places_are_told_in_the_language_of_the_user(server, capsys, language):
    _, answers = server
    crowd = {**PLACE, "everybody": True, "people": {}}
    mine = {**PLACE, "kind": "mine", "people": {}, "where": ""}
    links = [
        {**LINK, "places": [crowd, mine]},
        {**LINK, "state": "connecting"},
        {**LINK, "state": "problem"},
    ]
    answers[CHAT] = (200, {"apps": [], "links": links})
    prefer(language)
    try:
        assert run("chat", "ruby") == 0
        assert run("connect", "ruby") == 1
        answers[CHAT] = (200, {"apps": [], "links": []})
        assert run("chat", "ruby") == 0
    finally:
        prefer(None)
    out, err = capsys.readouterr()
    for english in ("heard", "nobody", "everybody", "connected", "a group", "Not in"):
        assert english not in out
    assert "#work" in out and "installed package" not in err
    assert "kt install @kt-biome" in err


def test_who_is_heard(server, capsys):
    asked, answers = server
    answers[CHAT] = (200, {"apps": [], "links": [{**LINK, "places": [PLACE]}]})
    where = f"{CHAT}/links/l1/places/9/8"
    answers[where] = answers[f"{CHAT}/links/l1"] = (200, {})
    assert run("chat", "ruby") == 0
    out = capsys.readouterr().out
    assert "heard: Ann" in out and "not heard: Eve" in out
    changes = [
        (("--hear", "eve"), {"people": {"1": "Ann", "2": "Eve"}}),
        (("--ignore", "Ann"), {"people": {}}),
        (("--kind", "mine"), {"kind": "mine"}),
        (("--everybody", "on"), {"everybody": True}),
        (("--collect", "3"), {"collect_seconds": 3}),
        (("--typing", "off"), {"shows_typing": False}),
    ]
    for words, body in changes:
        asked.clear()
        assert run("chat", "ruby", "--place", "work", *words) == 0
        assert asked[1] == ("PATCH", where.replace("9/8", "9%2F8"), body)
    assert run("chat", "ruby", "--place", "#work", "--forget") == 0
    assert asked[-2][0] == "DELETE"
    assert run("chat", "ruby", "--disconnect", "rubybot") == 0
    assert asked[-2][:2] == ("DELETE", f"{CHAT}/links/l1")
    capsys.readouterr()
    assert run("chat", "ruby", "--hear", "Eve") == 1
    assert "--place" in capsys.readouterr().err
    assert run("chat", "ruby", "--place", "#work", "--hear", "Bob") == 1
    assert "Those who did: Eve" in capsys.readouterr().err


@pytest.mark.parametrize("piped", ["a1:s3cret\n", "a1\ns3cret\n"])
def test_a_token_in_two_parts(server, typed, capsys, monkeypatch, piped):
    """Asked for one by one at a terminal; a script gives it in one line or two."""
    asked, answers = server
    app = {**APP, "token_parts": ["AppID", "AppSecret"]}
    answers[CHAT] = (200, {"apps": [app], "links": []})
    answers[f"{CHAT}/links"] = (200, {**LINK, "places": [PLACE]})
    monkeypatch.setattr("sys.stdin", io.StringIO(piped))
    assert run("connect", "ruby") == 0
    terminal = io.StringIO(" a1 \n")
    terminal.isatty = lambda: True
    monkeypatch.setattr("sys.stdin", terminal)
    questions = []
    secret = lambda question: questions.append(question) or "s3cret"  # noqa: E731
    monkeypatch.setattr(chat_module.getpass, "getpass", secret)
    assert run("connect", "ruby", "--app", "discord") == 0
    sent = [body["token"] for method, _, body in asked if method == "POST"]
    assert (sent, questions) == (["a1:s3cret", "a1:s3cret"], ["AppSecret: "])


def test_what_waits_and_how_to_link_a_group(server, capsys):
    _, answers = server
    why = {"text": "Only after you wrote.", "key": "window", "values": {}}
    place = {**PLACE, "waits": {"count": 2, "why": why}}
    link = {**LINK, "place_code": "c0de42", "places": [place]}
    answers[CHAT] = (200, {"apps": [APP], "links": [link]})
    assert run("chat", "ruby") == 0
    out = capsys.readouterr().out
    assert "@Rubybot c0de42" in out
    assert "knows you: c0de" in out, "for who left kt gems connect too early"
    assert "to be sent: 2. Only after you wrote." in out
