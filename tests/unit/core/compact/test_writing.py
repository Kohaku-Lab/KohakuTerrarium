"""The model that writes a summary when it reads less than the creature's own."""

import re
import types
from collections import Counter

import pytest

from kohakuterrarium.core.compact import writing
from kohakuterrarium.core.compact.text import EARLIER_SUMMARY_PREFIX, split_for_summary
from kohakuterrarium.core.compact.writing import MAX_SUMMARY_SPLITS, SummaryWriting
from kohakuterrarium.core.conversation.slips import WORKING_SLIP
from kohakuterrarium.core.conversation.text_size import text_tokens


class _Model:
    """Refuses a request over ``window`` tokens, as a provider does."""

    def __init__(self, model: str, window: int):
        self.model, self.provider_name = model, "acme"
        self._profile_max_context = window
        self.config = types.SimpleNamespace(max_tokens=None)
        self.last_usage: dict[str, int] = {}
        self.asked: list[str] = []
        self.breaks = self.answer_was_cut = False
        self.most = 0

    async def chat(self, messages, *, max_tokens, **_):
        text = messages[1]["content"]
        self.asked.append(text)
        self.most = max_tokens
        sent = sum(text_tokens(m["content"]) for m in messages)
        if sent + max_tokens > self._profile_max_context:
            raise RuntimeError("prompt is too long: 9 tokens > 5")
        self.last_usage = {"prompt_tokens": sent, "completion_tokens": 7}
        yield f"<{len(self.asked)}>"
        if self.breaks:
            raise ConnectionError("cut")


@pytest.fixture
def cheap(monkeypatch):
    model = _Model("cheap", 32_000)
    monkeypatch.setattr(writing, "create_llm_from_profile_name", lambda name: model)
    return model


async def test_a_window_thirty_times_smaller_reads_everything_unrefused(cheap):
    own = _Model("big", 1_000_000)
    lines = [f"line {i:05d} " + "word " * 12 for i in range(40_000)]
    written = SummaryWriting(own, 16_000, 1_000_000)
    summary = await written.write("\n".join(lines), "acme/cheap")
    assert summary.startswith(f"<{len(cheap.asked)}>") and not written.failed
    asked = "\n".join(cheap.asked)
    assert Counter(re.findall(r"line \d{5}", asked)) == {line[:10]: 1 for line in lines}
    assert written.used["completion_tokens"] == 7 * len(cheap.asked) and not own.asked


async def test_the_creatures_own_model_is_not_asked_twice(cheap):
    cheap._profile_max_context = 1
    own = _Model("cheap", 32_000)
    # A preset of another name that is the same model.
    with pytest.raises(RuntimeError, match="too long"):
        await SummaryWriting(own, 500, 1).write("a", "acme/cheap-high")
    assert len(cheap.asked) == 1 and not own.asked
    # Another model of its own does write.
    own.model = "big"
    written = SummaryWriting(own, 500, 1)
    assert await written.write("a", "acme/cheap") == "<1>"
    assert written.told()["failed_model"]["model"] == "acme/cheap"
    assert await SummaryWriting(own, 500, 1).write("a", "inherit") == "<2>"
    assert len(cheap.asked) == 2


async def test_the_tokens_of_a_try_that_broke_off_are_counted_once(cheap):
    cheap.breaks = True
    own = _Model("big", 32_000)
    written = SummaryWriting(own, 500, 32_000)
    assert await written.write("a", "acme/cheap") == "<1>"
    assert written.failed and written.used["completion_tokens"] == 14
    # A refused request took nothing; the usage of the one before stays out.
    cheap._profile_max_context = 1
    refused = SummaryWriting(own, 500, 1)
    assert await refused.write("a", "acme/cheap") == "<2>"
    assert refused.failed and refused.used["completion_tokens"] == 7


async def test_a_summary_that_was_cut_is_written_by_the_creatures_own_model(cheap):
    cheap.answer_was_cut = True
    own = _Model("big", 256_000)
    written = SummaryWriting(own, 16_000, 256_000)
    assert await written.write("a", "acme/cheap") == "<1>" and own.asked
    assert "cut off" in written.told()["failed_model"]["error"]
    # Nobody else could do it better: half a summary is more than none.
    own.model = "cheap"
    written = SummaryWriting(own, 16_000, 256_000)
    assert await written.write("a", "acme/cheap") == "<2>" and not written.failed


@pytest.mark.parametrize(
    "window, limit, most",
    [
        (256_000, 65_536, 64_000),
        (256_000, 20_000, 20_000),
        (256_000, None, 16_000),
        (120_000, 65_536, 61_000),
    ],
)
async def test_reasoning_has_room_beside_the_summary(window, limit, most):
    own = _Model("big", window)
    own.config.max_tokens = limit
    text = "word " * 40_000 if window < 200_000 else "a"
    await SummaryWriting(own, 16_000, window).write(text, "inherit")
    assert most * 0.9 <= own.most <= most


class _Narrow:
    """Refuses a request whose text is longer than ``room`` characters."""

    def __init__(self, room, error="prompt is too long: 9 tokens > 5"):
        self.room, self.error = room, error
        self.asked: list[str] = []

    async def chat(self, messages, **_):
        text = messages[1]["content"].removeprefix("Summarize this conversation:\n\n")
        self.asked.append(text)
        if len(text) > self.room:
            raise RuntimeError(self.error)
        yield f"<{len(self.asked)}>"


async def test_an_input_over_the_window_is_summarized_in_parts():
    text = "\n".join(f"line {i:03d} " + "x" * 30 for i in range(40))
    llm = _Narrow(len(text) // 2 + 120)
    assert await SummaryWriting(llm, 500, 32_000).write(text, "inherit") == "<3>"
    head, tail = [asked for asked in llm.asked if len(asked) <= llm.room]
    # Every line reaches the model exactly once, in order.
    assert tail.startswith(EARLIER_SUMMARY_PREFIX + "<2>\n")
    assert head + tail.removeprefix(EARLIER_SUMMARY_PREFIX + "<2>") == text


@pytest.mark.parametrize(
    "error, tries",
    [("prompt is too long: 9 tokens > 5", MAX_SUMMARY_SPLITS + 1), ("API down", 1)],
)
async def test_only_a_refusal_for_length_is_tried_in_parts_and_not_for_ever(
    error, tries
):
    llm = _Narrow(0, error)
    with pytest.raises(RuntimeError, match=error[:8]):
        await SummaryWriting(llm, 500, 32_000).write("a\n" * 4000, "inherit")
    assert len(llm.asked) == tries


async def test_a_summary_never_quotes_a_note_meant_for_the_model():
    class Quoting:
        async def chat(self, messages, **_):
            for part in ("### Goal\n", WORKING_SLIP[:40], WORKING_SLIP[40:], "\n\nB"):
                yield part

    written = SummaryWriting(Quoting(), 500, 32_000)
    assert await written.write("a", "inherit") == "### Goal\n\n\nB"


@pytest.mark.parametrize(
    "text, parts",
    [
        ("aaaa\nbb\ncccccccc", ("aaaa\nbb", "\ncccccccc")),
        ("abcdef", ("abc", "def")),
        ("a", ("a", "")),
        ("", ("", "")),
    ],
)
def test_a_text_is_cut_at_the_line_break_nearest_the_middle(text, parts):
    assert split_for_summary(text) == parts
