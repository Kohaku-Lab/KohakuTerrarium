"""What the tutorial says and does in demo mode, once per language.

The practice files and the messages the user sends are here too, because the
answers are about them.
"""

from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.llm.demo.script import de, en, ja, ko, zh_cn, zh_tw

CHANNEL = "review"
CHECK_TOOL = "practice_check"
CHECK_DONE = "practice_check: no problem found"

_WORDS = {
    "en": en.WORDS,
    "zh-CN": zh_cn.WORDS,
    "zh-TW": zh_tw.WORDS,
    "ja": ja.WORDS,
    "ko": ko.WORDS,
    "de": de.WORDS,
}


@dataclass(frozen=True)
class Call:
    """A tool call; it really runs."""

    tool: str
    args: dict[str, Any]


@dataclass(frozen=True)
class Reply:
    """One answer; ``refused`` replaces the text when the user said no to the call before."""

    text: str = ""
    calls: tuple[Call, ...] = ()
    refused: str = ""


@dataclass(frozen=True)
class Part:
    """The replies, in order, to a message that contains ``answers``."""

    answers: str
    replies: tuple[Reply, ...]


@dataclass(frozen=True)
class Script:
    """Everything of one language; ``send`` are the messages of the user by name."""

    files: dict[str, str]
    list_file: str
    send: dict[str, str]
    parts: tuple[Part, ...] = field(repr=False)
    free: str = ""


def language(lang: str) -> str:
    """``lang`` when there is a script in it, else English."""
    return lang if lang in _WORDS else "en"


def script(lang: str) -> Script:
    """The script in ``lang``."""
    words = _WORDS[language(lang)]
    notes, *_ = words["files"]
    talk = {"channel": CHANNEL}
    parts = (
        Part(
            words["send_look"],
            (
                Reply(calls=(Call("glob", {"pattern": "*"}),)),
                Reply(calls=(Call("read", {"path": notes}),)),
                Reply(words["look"]),
            ),
        ),
        Part(
            words["send_list"],
            (
                Reply(
                    calls=(
                        Call(
                            "write",
                            {"path": words["list_file"], "content": words["list"]},
                        ),
                    )
                ),
                Reply(words["written"], refused=words["not_written"]),
            ),
        ),
        Part(
            words["send_review"],
            (
                Reply(
                    calls=(Call("send_channel", {**talk, "message": words["please"]}),)
                ),
                Reply(words["asked"]),
            ),
        ),
        Part(
            words["please"],
            (
                Reply(calls=(Call("read", {"path": notes}),)),
                Reply(
                    calls=(Call("send_channel", {**talk, "message": words["found"]}),)
                ),
                Reply(words["answered"]),
            ),
        ),
        Part(words["found"], (Reply(words["heard"]),)),
        Part(
            words["send_check"],
            (
                Reply(
                    words["checking"],
                    calls=(Call(CHECK_TOOL, {"run_in_background": True}),),
                ),
            ),
        ),
        Part(words["send_meanwhile"], (Reply(words["meanwhile"]),)),
        Part(CHECK_DONE, (Reply(words["checked"]),)),
    )
    return Script(
        files=words["files"],
        list_file=words["list_file"],
        send={
            name.removeprefix("send_"): text
            for name, text in words.items()
            if name.startswith("send_")
        },
        parts=parts,
        free=words["free"],
    )


__all__ = [
    "CHANNEL",
    "CHECK_DONE",
    "CHECK_TOOL",
    "Call",
    "Part",
    "Reply",
    "Script",
    "language",
    "script",
]
