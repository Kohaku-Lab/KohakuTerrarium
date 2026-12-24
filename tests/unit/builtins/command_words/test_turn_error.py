"""What a terminal says of a turn that failed because no model is connected."""

import pytest

from kohakuterrarium.builtins.command_words.turn_error import said_error
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN, DeferredLLMProvider
from kohakuterrarium.llm.recovery.refusal import Refusal


async def _failed(reason: str) -> str:
    with pytest.raises(RuntimeError) as failed:
        await DeferredLLMProvider(reason).chat_complete([])
    return str(failed.value)


@pytest.mark.parametrize(
    ("reason", "why"),
    [(f"{NO_MODEL_CHOSEN}. Run kt login.", False), ("The key is empty", True)],
)
async def test_without_a_model_it_names_the_command_that_connects_one(
    monkeypatch, reason, why
):
    monkeypatch.setenv("LC_ALL", "zh_TW.UTF-8")
    heading, text = said_error("RuntimeError", await _failed(reason), "/setup")
    assert "RuntimeError" not in heading and "no usable model" not in heading + text
    assert "/setup" in text and "send the message" not in text
    assert ("The key is empty" in text) is why
    assert "kt login" not in text


@pytest.mark.parametrize("again", [False, True])
def test_a_program_that_is_signed_out_is_told_with_its_own_command(monkeypatch, again):
    monkeypatch.setenv("LC_ALL", "en_US.UTF-8")
    refusal = Refusal(
        "sign_in",
        "Claude Code",
        "claude-code",
        note="The plan ends on Friday.",
        command="claude auth login",
        again=again,
    ).to_dict()
    # "/login" of ktui and "kt login" cannot sign in to it.
    heading, text = said_error("X", "x", "/login", refusal=refusal)
    assert "Claude Code" in heading and "claude auth login" in text
    assert "/login" not in text and "kt login" not in text and "said" not in text
    assert "The plan ends on Friday." in text
    assert ("Your message is kept" in text) is not again


@pytest.mark.parametrize(
    ("setup", "command"), [("/login", "/login"), ("kt setup", "kt login codex")]
)
def test_a_login_that_ran_out_leads_to_a_new_one(monkeypatch, setup, command):
    monkeypatch.setenv("LC_ALL", "en_US.UTF-8")
    refusal = Refusal("expired", "ChatGPT", "codex").to_dict()
    heading, text = said_error("LoginExpiredError", "x", setup, refusal=refusal)
    assert "ChatGPT" in heading and "expired" in heading
    assert command in text and "Your message is kept" in text


def test_any_other_failure_stays_as_it_is():
    assert said_error("Stopped", "refused") == ("Stopped", "refused")
