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
