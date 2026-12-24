"""What a terminal says of a turn that failed because no model is connected."""

import pytest

from kohakuterrarium.builtins.command_words.turn_error import said_error
from kohakuterrarium.llm.deferred_provider import NO_MODEL_CHOSEN, DeferredLLMProvider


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


def test_any_other_failure_stays_as_it_is():
    assert said_error("Stopped", "refused") == ("Stopped", "refused")
