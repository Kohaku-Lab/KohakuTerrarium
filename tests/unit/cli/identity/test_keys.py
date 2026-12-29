"""The key of a provider: typed where nobody sees it, stored, deleted."""

import pytest

from kohakuterrarium.cli import main
from kohakuterrarium.llm.profiles.api_keys import get_api_key

WAYS = {"set": "config key set openai", "login": "login openai"}


@pytest.fixture
def kt(monkeypatch, capsys):
    def run(line) -> tuple[int, str]:
        monkeypatch.setattr("sys.argv", ["kt", *line.split()])
        return main(), capsys.readouterr().out

    return run


@pytest.mark.parametrize("way", WAYS)
def test_a_key_is_never_shown_while_it_is_typed(kt, monkeypatch, way):
    # ``input`` shows what is typed.
    monkeypatch.setattr("builtins.input", lambda _text: pytest.fail("shown"))
    monkeypatch.setattr("getpass.getpass", lambda _text: "typed-secret")
    code, said = kt(WAYS[way])
    assert code == 0 and "typed-secret" not in said
    assert get_api_key("openai") == "typed-secret"


@pytest.mark.parametrize("stop", [EOFError, KeyboardInterrupt])
@pytest.mark.parametrize("way", WAYS)
def test_a_question_that_is_left_stores_nothing(kt, monkeypatch, way, stop):
    def leave(_text):
        raise stop

    monkeypatch.setattr("getpass.getpass", leave)
    code, said = kt(WAYS[way])
    assert code == 0 and "Cancelled" in said and get_api_key("openai") == ""


def test_an_unknown_provider_is_answered_with_the_known_ones(kt, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _text: "y")
    for line in ("config key set ghost sk-x", "config key delete ghost"):
        code, said = kt(line)
        assert code == 1 and "no provider 'ghost'" in said and "openrouter" in said
        # Those are signed in to and take no key.
        assert "codex" not in said and "grok-subscription" not in said


@pytest.mark.parametrize("given", ["", " sk-x", " sk-x --name Work"])
@pytest.mark.parametrize(
    ("provider", "way"),
    [("grok-subscription", "kt setup --source grok-cli"), ("codex", "kt login codex")],
)
def test_who_signs_in_elsewhere_is_told_the_way_and_keeps_no_key(
    kt, monkeypatch, provider, way, given
):
    monkeypatch.setattr("getpass.getpass", lambda _text: pytest.fail("asked"))
    code, said = kt(f"config key set {provider}{given}")
    assert code == 1 and way in said and "saved" not in said
    assert get_api_key(provider) == ""


def test_several_keys_are_named_ordered_and_deleted_one_by_one(kt, monkeypatch):
    asked = []
    monkeypatch.setattr("builtins.input", lambda text: asked.append(text) or "y")
    kt("config key set openai sk-first-0001")
    kt("config key set openai sk-second-0002 --name Work")
    assert get_api_key("openai") == "sk-first-0001"
    # Which one is to go is not guessed.
    code, said = kt("config key delete openai")
    assert code == 1 and "Key 1, Work" in said and not asked
    assert kt("config key first openai work")[0] == 0
    assert get_api_key("openai") == "sk-second-0002"
    assert kt("config key rotate openai off")[0] == 0
    kt("config key set openai sk-third-0003 --name Work")
    code, said = kt("config key list")
    lines = [line.split() for line in said.splitlines()]
    [at] = [at for at, words in enumerate(lines) if words[:1] == ["openai"]]
    assert lines[at][-2:] == ["Work", "sk-t...0003"]
    assert lines[at + 1] == ["Key", "1", "sk-f...0001"]
    assert "only the first" in " ".join(lines[at + 2])
    assert kt("config key delete openai --name Work")[0] == 0
    assert "(Work)" in asked[0] and get_api_key("openai") == "sk-first-0001"
