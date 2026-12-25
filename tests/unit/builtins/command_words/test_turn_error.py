"""What a terminal says of a turn that failed because no model is connected."""

import pytest

from kohakuterrarium.builtins.command_words.turn_error import (
    said_beside,
    said_error,
    said_service_error,
)
from kohakuterrarium.builtins.plugins.budget.money import reached
from kohakuterrarium.core.budget import BudgetAxis
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN, DeferredLLMProvider
from kohakuterrarium.utils.refusal import Refusal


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


@pytest.mark.parametrize(
    ("locale", "error", "tool", "before"),
    [
        (
            "de_DE",
            "File not found: a b.txt. Files of that name: x",
            "read",
            "a b.txt ist",
        ),
        ("de_DE", "conflict: it changed", "drive_update", "Der Drive"),
        ("de_DE", "conflict: main changed", "bash", ""),
        ("de_DE", "File not found: a.txt", "", ""),
        ("en_US", "File not found: a.txt", "read", ""),
    ],
)
def test_what_kt_says_of_a_failed_call_stands_before_the_text_of_the_tool(
    monkeypatch, locale, error, tool, before
):
    monkeypatch.setenv("LC_ALL", f"{locale}.UTF-8")
    first, _, rest = said_service_error(error, tool).partition("\n")
    assert (
        (first.startswith(before), rest) == (True, error) if before else first == error
    )


@pytest.mark.parametrize("onward", ["/more", "alt+m"])
@pytest.mark.parametrize("answer", ["", "So far so good."])
def test_a_side_conversation_at_the_money_limit_names_the_way_on(
    monkeypatch, onward, answer
):
    monkeypatch.setenv("LC_ALL", "zh_TW.UTF-8")
    stop = reached(BudgetAxis("cost", used=2.0, soft=1.9, hard=2.0), 2.0)
    ended = {"error": stop.reason, "stop_parts": dict(stop.parts)}
    said = said_beside(answer, ended, onward=onward)
    assert said.startswith(answer)
    assert "$2.00" in said and onward in said
    assert "limit" not in said and "allows more" not in said


def test_the_answer_of_a_side_conversation_stands_as_it_is():
    assert said_beside("Fine.", {"error": None}) == "Fine."
