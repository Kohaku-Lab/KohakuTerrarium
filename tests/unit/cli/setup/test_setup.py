"""``kt setup``: by questions, by flags, and only looking."""

import json
from pathlib import Path

import pytest

from kohakuterrarium.cli.commands import build_parser
from kohakuterrarium.cli.setup import command, prompts
from kohakuterrarium.cli.setup.prompts import Left
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.errors import PackageError
from kohakuterrarium.llm.profiles import backends, login_consent
from kohakuterrarium.llm.profiles.api_keys import stored_key
from kohakuterrarium.llm.profiles.resolve import get_default_model
from kohakuterrarium.packages.resolve import resolve_package_path
from kohakuterrarium.studio.lessons.kept import choose_way
from kohakuterrarium.studio.setup import approvals, start, state
from kohakuterrarium.studio.setup.detect import local_servers, logins
from kohakuterrarium.studio.setup.flow import SetupFlow
from tests.helpers.models.fake_model_server import fake_model_server

pytestmark = pytest.mark.real_llm_provider

KEY = "sk-proj-secret-canary-1234567890"


@pytest.fixture
def server(monkeypatch, tmp_path):
    """The provider ``openai`` at a local server; nothing else on this computer."""
    built_in = backends._built_in_providers
    with fake_model_server() as fake:

        def moved():
            known = built_in()
            known["openai"].base_url = fake.base_url
            return known

        monkeypatch.setattr(backends, "_built_in_providers", moved)
        monkeypatch.setattr(local_servers, "_ADDRESSES", {})
        monkeypatch.setattr(logins.shutil, "which", lambda _name: None)
        monkeypatch.setenv("GROK_HOME", str(tmp_path / "grok"))
        fake.key = KEY
        fake.models = ["gpt-5.6-sol"]
        yield fake


@pytest.fixture
def answers(monkeypatch):
    """What the user types, in order; running out of it is the end of input."""
    choose_way("creature")
    typed: list[str] = []

    def read(question=""):
        print(question)
        if not typed:
            raise EOFError
        return typed.pop(0)

    monkeypatch.setattr("builtins.input", read)
    monkeypatch.setattr(prompts.getpass, "getpass", read)
    monkeypatch.setattr(command, "in_terminal", lambda: True)
    monkeypatch.setattr("webbrowser.open", lambda _url: True)
    return typed


@pytest.fixture
def opened(monkeypatch):
    """What setup starts at the end, and where."""
    calls: list[tuple[str, Path]] = []

    def open_creature(creature):
        calls.append((creature, Path.cwd()))
        return 0

    monkeypatch.setattr(command, "open_creature", open_creature)
    return calls


def _setup(*flags: str) -> int:
    args = build_parser().parse_args(["setup", "--lang", "en", *flags])
    return command.setup_cli(args)


def _numbers(printed: str, title: str) -> list[str]:
    rows = [row for row in printed.splitlines() if row.endswith(title)]
    return [row.strip().split(".")[0] for row in rows]


def _number(capsys, title: str) -> str:
    """The number setup prints before ``title``."""
    return _numbers(capsys.readouterr().out, title)[0]


def test_a_wrong_key_is_corrected_in_place_and_the_first_session_opens(
    server, answers, opened, capsys, tmp_path, monkeypatch
):
    """The ready-made creatures cannot be fetched either, and an own one is taken."""

    def ensure(spec):
        raise PackageError("no network")

    monkeypatch.setattr(start, "ensure", ensure)
    monkeypatch.chdir(tmp_path)
    assert _setup() == 1
    choice = _number(capsys, "Paste an API key")
    # Something else was asked for and never came: that is enough for now.
    state.update(asked=("agy",))
    ways = ["2", "2", "1", "2", ""]
    answers += [choice, "sk-proj-wrong-0123456789", "1", KEY, *ways]
    assert _setup() == 0
    printed = capsys.readouterr().out
    assert "Google Antigravity is not fully installed yet" in printed
    assert "OpenAI does not accept this key" in printed
    assert "one short request to OpenAI" in printed
    assert KEY not in printed and "wrong-0123" not in printed
    assert "mozilla.org" not in printed
    assert get_default_model() == "openai/gpt-5.6-sol"
    assert "Do creatures ask before they change something?" in printed
    assert not approvals.asks() and approvals.answered()
    assert "kt-biome could not be installed" in printed and "no network" in printed
    assert opened == [(start.OWN_CREATURE, tmp_path)]
    assert answers == []


def test_somebody_new_may_want_a_gems_first_and_is_asked_once(
    server, answers, opened, capsys
):
    choose_way("")
    assert _setup() == 1
    printed = capsys.readouterr().out
    assert "What would you like first?" in printed and "Paste an API key" not in printed
    answers += ["2"]
    assert _setup() == 1
    choice = _number(capsys, "Paste an API key")
    choose_way("")
    answers += ["2", choice, KEY, "n"]
    assert _setup() == 0
    printed = capsys.readouterr().out
    assert "kt gems new" in printed and "Do creatures ask" not in printed
    assert opened == [] and answers == []
    answers += ["y"]
    assert _setup() == 0, "it left again, and a model is connected already"
    printed = capsys.readouterr().out
    assert "Paste an API key" in printed and "What would you like first?" not in printed


def test_how_to_begin_is_not_asked_of_who_has_chosen_already(
    server, answers, opened, capsys, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    state.update(begun=True, start="own")
    assert _setup() == 1
    answers += [_number(capsys, "Paste an API key"), KEY, "1", ""]
    assert _setup() == 0
    assert opened == [(start.OWN_CREATURE, tmp_path)] and answers == []
    config = load_agent_config(resolve_package_path(start.OWN_CREATURE))
    assert {"read", "write", "edit", "bash"} <= {tool.name for tool in config.tools}


@pytest.mark.parametrize("typed", ["nas:8000", "x.example/v1"])
def test_an_address_elsewhere_is_asked_for_its_api_and_key(
    server, answers, capsys, monkeypatch, typed
):
    _setup()
    sent = []

    def connect(self, request, lang):
        sent.append((request.base_url, request.api, request.key))
        raise Left

    monkeypatch.setattr(SetupFlow, "connect", connect)
    more = [] if typed == "nas:8000" else ["4", "k"]
    title = "My own server or another provider"
    answers += [_number(capsys, title), typed, *more]
    assert _setup() == 1
    assert sent == [(typed, "anthropic" if more else "", "k" if more else "")]


def test_from_the_home_folder_the_first_session_opens_in_the_practice_folder(
    server, answers, opened, capsys, monkeypatch
):
    monkeypatch.chdir(Path.home())
    _setup()
    choice = _number(capsys, "Paste an API key")
    answers += [choice, KEY, "1", "2", "n"]
    assert _setup() == 0 and opened == []
    assert f"kt ui {start.OWN_CREATURE}" in capsys.readouterr().out
    answers += ["y", choice, KEY, "y"]
    assert _setup() == 0
    assert opened[0][1] == start.practice_folder().resolve()


def test_leaving_saves_nothing_and_says_how_to_continue(
    server, answers, opened, capsys
):
    assert _setup() == 1
    assert "Continue with: kt setup" in capsys.readouterr().out
    assert get_default_model() == "" and opened == []


def test_later_can_be_chosen_wherever_setup_asks_how_to_go_on(
    server, answers, opened, capsys, tmp_path, monkeypatch
):
    """Before a model is connected and after it: what is connected stays."""
    monkeypatch.chdir(tmp_path)
    assert _setup() == 1
    printed = capsys.readouterr().out
    later = _numbers(printed, "Not now")
    key = _numbers(printed, "Paste an API key")
    answers += later
    assert _setup() == 1
    assert "Continue with: kt setup" in capsys.readouterr().out
    assert get_default_model() == ""

    answers += [*key, KEY, "1"]
    assert _setup() == 0
    printed = capsys.readouterr().out
    later = _numbers(printed, "Not now")
    answers += ["y", *key, KEY, later[-1]]
    assert _setup() == 0
    assert get_default_model() == "openai/gpt-5.6-sol" and opened == []


def test_a_borrowed_login_is_read_when_it_is_picked(server, answers, capsys):
    path = login_consent.login_path("codex-cli")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}")
    assert _setup() == 1
    printed = capsys.readouterr().out
    assert "Login information found" in printed and "when you choose it" in printed
    assert "could not be read" not in printed
    answers += ["1"]
    assert _setup() == 1
    assert "✗" in capsys.readouterr().out or not login_consent.allowed("codex-cli")


def test_who_is_connected_is_asked_before_starting_over(server, answers, capsys):
    answers += [""]
    state.update(creature="")
    assert _setup("--source", "key", "--key-env", "UNSET_VARIABLE") == 2
    assert "UNSET_VARIABLE is empty" in capsys.readouterr().out


def test_flags_connect_without_a_question(server, monkeypatch, capsys):
    monkeypatch.setenv("MY_KEY", KEY)
    flags = ("--source", "key", "--key-env", "MY_KEY", "--start", "own", "--json")
    assert _setup(*flags) == 0
    printed = capsys.readouterr().out
    assert json.loads(printed)["model"] == "openai/gpt-5.6-sol"
    assert stored_key("openai") == KEY and KEY not in printed
    assert state.load().creature == start.OWN_CREATURE
    assert _setup("--check") == 0
    assert "Connected: openai/gpt-5.6-sol" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("flags", "missing"),
    [
        (("--source", "key"), "--key-env"),
        (("--source", "env"), "--provider"),
        (("--source", "server"), "--url"),
    ],
)
def test_a_missing_flag_is_named(server, capsys, flags, missing):
    assert _setup(*flags) == 2
    assert missing in capsys.readouterr().out


def test_a_server_with_several_models_needs_the_model_flag(server, capsys):
    server.key, server.models = None, ["a", "b"]
    address = server.base_url.replace("127.0.0.1", "localhost")
    flags = ("--source", "server", "--url", address)
    assert _setup(*flags) == 2
    assert "a, b" in capsys.readouterr().out
    assert _setup(*flags, "--model", "b") == 0
    assert server.chats[-1]["model"] == "b"


def test_without_a_terminal_it_never_waits(server, monkeypatch, capsys):
    monkeypatch.setattr(command, "in_terminal", lambda: False)
    assert _setup() == 2
    assert "--source" in capsys.readouterr().err


def test_the_state_is_readable_by_programs(server, capsys):
    assert _setup("--check", "--json") == 1
    view = json.loads(capsys.readouterr().out)
    assert view["needed"] is True and view["step"] == "model"
    assert {source["kind"] for source in view["other"]} >= {"codex", "key", "address"}


def test_the_lessons_open_from_the_list_and_by_a_flag(
    server, answers, monkeypatch, capsys
):
    opened, leaves = [], []
    monkeypatch.setattr(command, "open_lessons", lambda *at: opened.append(at) or 0)
    monkeypatch.setattr(
        command, "ktui_unavailable", lambda: "missing" if leaves else ""
    )
    assert _setup() == 1
    answers += [_number(capsys, "Try the demo without a model")]
    assert _setup() == 0
    assert state.load().lesson == "creature" and answers == []
    leaves.append(True)
    assert _setup("--tutorial") == 0
    assert "What is in this folder?" in capsys.readouterr().out
    assert state.load().lesson == "", "the plain chat shows no lessons"
    folder = str(start.practice_folder())
    assert opened == [(opened[0][0], folder)] * 2 and opened[0][0].endswith("guide")


def test_approvals_are_set_without_a_source(server, capsys):
    assert _setup("--approvals", "free") == 0
    assert not approvals.asks()
    assert "Works without asking" in capsys.readouterr().out
    assert _setup("--approvals", "ask") == 0 and approvals.asks()


def test_a_consent_is_taken_back(server, capsys):
    login_consent.allow("grok-cli")
    assert _setup("--forget", "grok-cli") == 0
    assert not login_consent.allowed("grok-cli")
