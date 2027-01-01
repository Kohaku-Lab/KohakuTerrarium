"""What was said between a creature and its user, read from the events of a session."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.builtins.kt_ui.markup import may_open_block, split_message
from kohakuterrarium.core.budget import COST_REACHED
from kohakuterrarium.core.controller.messages import STOPPED
from kohakuterrarium.core.spoken import SpokenText
from kohakuterrarium.session.history.inbound import MORE_ALLOWED, as_shown
from kohakuterrarium.session.store.events.carried import is_carried
from kohakuterrarium.session.store.events.digest import job_of
from kohakuterrarium.utils.wording.answered import answered_in, answered_line

# Stands for a block that only KT can draw.
SHOWN_IN_KT = "[→ KT]"
# The source of the picture of an emoji or sticker, whose name is in the text.
SYMBOL = "symbol"
# Folders of artifacts that hold what a tool has made.
MADE = ("generated_images/", "generated_videos/")
# What stands at the end of a text and may still become a link, a picture or a sticker.
_UNFINISHED_TAG = re.compile(r"(?:<ui(?:\s[^<>\n]*)?>?\s*)?(?:</?[a-z_]*)?$")
_UNFINISHED = re.compile(r"[ \t]*(?:!|!?\[[^\[\]\n]*(?:\](?:\([^()\n]*)?)?)$")
_PICTURE = re.compile(r"!\[([^\]\n]*)\]\(\s*<?([^)>\n]+?)>?(?:\s+\"[^\"\n]*\")?\s*\)")


@dataclass(frozen=True)
class Said:
    """Words of the user or the creature; ``key`` is the ``pending_id`` they came with."""

    event: int
    text: str
    by_user: bool = False
    key: str = ""
    # More follows in the same turn.
    quiet: bool = False
    # Addresses of pictures and videos that belong to it.
    files: tuple[str, ...] = ()


@dataclass(frozen=True)
class TurnOver:
    """A turn has ended; without an answer it has ``failed`` or was ``stopped``."""

    event: int
    failed: bool = False
    stopped: bool = False
    # Whether the user had a part in it.
    with_user: bool = True
    # The money limit that ended it, with ``limit`` and ``more`` in dollars.
    money: dict[str, str] | None = None


@dataclass(frozen=True)
class HasRead:
    """The creature goes on after words of the user, so it knows them."""

    event: int


# What a creature does itself.
GOES_ON = ("assistant_round_start", "text_chunk", "tool_call", "subagent_call")


def _is_cut(event: dict) -> bool:
    """Whether somebody stopped the answer that ``event`` ends."""
    message = event.get("message") or {}
    return bool((message.get("metadata") or {}).get(STOPPED))


class Conversation:
    """Reads events in order and keeps what belongs to user and creature.

    A turn is the creature's own unless something in it shows that it is for the
    user: a message of the user, from there on, or the end of a job that was started
    for the user. A message that waits for its answer keeps the turn for the user
    when something else comes in between. What a new branch repeats was said before.
    One object reads a session on, call by call.
    """

    def __init__(self) -> None:
        # Whether what is said now is for the user.
        self._to_user = False
        # Whether the user has written and has no answer yet.
        self._asked = False
        # Whether the creature has done nothing since the user wrote.
        self._unread = False
        # Jobs that were started for the user.
        self._jobs: set[str] = set()
        # Where another object can go on: the end of the last whole turn.
        self.settled: dict[str, Any] = {}
        self._words = SpokenText()
        # What was made in this turn and is not in a message yet.
        self._made: list[str] = []
        self._calls = False
        self._error = self._stop = False
        self._answered = False
        self._money: dict[str, str] | None = None
        # Whether a money limit keeps words of the user from their answer.
        self._held = False

    @property
    def with_user(self) -> bool:
        """Whether what the creature says now is for the user."""
        return self._to_user

    def written(self, unread: str) -> str:
        """The answer for the user as far as it can be shown while it is written.

        ``unread`` is what the creature has said since the last event.
        """
        if self._calls or not self._to_user:
            return ""
        return pictures_of(growing_text(self._words.text + unread))[0]

    def read(self, events: Iterable[dict[str, Any]]) -> list[Said | HasRead | TurnOver]:
        """What the next events of the session say."""
        said: list[Said | HasRead | TurnOver] = []
        for event in events:
            number = int(event.get("event_id") or 0)
            carried = is_carried(event)
            found = [] if carried else said
            if self._unread and event.get("type") in GOES_ON:
                self._unread = False
                found.append(HasRead(number))
            match event.get("type"):
                case "user_input" | "user_input_injected":
                    self._to_user, self._answered = True, False
                    self._asked = self._unread = True
                    key = str(event.get("pending_id") or "")
                    text = user_words(event.get("content"))
                    found.append(Said(number, text, by_user=True, key=key))
                case "inbound_message" if self._held and is_more(event):
                    self._to_user, self._held = True, False
                case (
                    "inbound_message" | "trigger_fired" | "activity:wire_inbound"
                ) if not self._asked:
                    self._to_user = False
                case "activity:background_result":
                    done = {str(job.get("job_id")) for job in event.get("jobs") or ()}
                    if done & self._jobs:
                        self._to_user = True
                    self._jobs -= done
                case "assistant_round_start":
                    self._words, self._calls = SpokenText(), False
                case "text_chunk":
                    self._words.add(str(event.get("content") or ""))
                case "tool_call" | "subagent_call":
                    self._calls = True
                    self._words.part()
                    if self._to_user:
                        self._jobs.add(job_of(event))
                case "tool_result" if not carried:
                    self._made += made_by(event)
                case "assistant_image" if not carried:
                    self._made.append(str(event.get("url") or ""))
                case "assistant_message" if not _is_cut(event):
                    text, files = pictures_of(shown_text(self._words.text))
                    self._words = SpokenText()
                    self._answered = not self._calls
                    self._asked = self._asked and self._calls
                    if not self._calls:
                        files += [url for url in self._made if url not in files]
                        self._made = []
                    if self._to_user and (text or files):
                        found.append(
                            Said(number, text, quiet=self._calls, files=tuple(files))
                        )
                    self._calls = False
                case "processing_error":
                    self._error, self._money = True, money_of(event)
                case "activity:interrupt":
                    self._stop = True
                case "processing_end":
                    if self._made and self._to_user:
                        found.append(Said(number, "", files=tuple(self._made)))
                    self._made = []
                    stopped = self._stop and not self._answered
                    failed = self._error and not self._answered and not stopped
                    money = self._money if failed else None
                    self._held = bool(money and (self._to_user or self._held))
                    found.append(
                        TurnOver(number, failed, stopped, self._to_user, money)
                    )
                    self._words, self._answered = SpokenText(), False
                    self._error, self._stop, self._money = False, False, None
                    self._to_user = self._asked = False
                    self.settled = {"event": number, "ts": event.get("ts") or 0}
        return said


def is_more(event: dict[str, Any]) -> bool:
    """Whether the creature goes on as the user allowed more than its limit."""
    return as_shown(event).get("trigger_id") == MORE_ALLOWED


def money_of(event: dict[str, Any]) -> dict[str, str] | None:
    """The limit in dollars that an error is about, and what one step adds to it."""
    parts = event.get("stop_parts") or {}
    if not str(parts.get("code") or "").startswith(COST_REACHED):
        return None
    return {name: str(parts.get(name) or "") for name in ("limit", "more")}


def symbol_label(token: str) -> str:
    """The words before the picture of an emoji or sticker."""
    return f"{token} is this picture:"


def without_symbols(content: list[Any]) -> list[Any]:
    """The parts of a message without such pictures and their labels."""
    kept: list[Any] = []
    for part in content:
        meta = (part.get("meta") or {}) if isinstance(part, dict) else {}
        if not str(meta.get("source_type") or "").startswith(f"{SYMBOL}:"):
            kept.append(part)
        elif kept and kept[-1] == {
            "type": "text",
            "text": symbol_label(str(meta.get("source_name") or "")),
        }:
            kept.pop()
    return kept


def user_words(content: Any) -> str:
    """The text of a user message, with the names of what is attached."""
    if not isinstance(content, list):
        return str(content or "").strip()
    lines = []
    for part in without_symbols(content):
        if not isinstance(part, dict):
            continue
        match part.get("type"):
            case "text":
                lines.append(str(part.get("text") or ""))
            case "file" if (said := answered_in(part)) is not None:
                lines.append(answered_line(said))
            case "file":
                name = (part.get("file") or {}).get("name") or "file"
                lines.append(f"[file: {name}]")
            case "image_url":
                name = (part.get("meta") or {}).get("source_name") or "picture"
                lines.append(f"[picture: {name}]")
    return "\n".join(line for line in lines if line.strip()).strip()


def made_by(event: dict[str, Any]) -> list[str]:
    """Addresses of the pictures and videos a tool has made, not of those it read."""
    details = event.get("tool_metadata")
    artifacts = details.get("artifacts") if isinstance(details, dict) else None
    return [
        str(artifact["url"])
        for artifact in artifacts or ()
        if str(artifact.get("relative_path") or "").startswith(MADE)
        and artifact.get("url")
    ]


def pictures_of(text: str) -> tuple[str, list[str]]:
    """``text`` with the names of its pictures, and their addresses on this computer."""
    files: list[str] = []

    def take(found: re.Match) -> str:
        name, address = found.groups()
        if re.match(r"(https?|data):", address):
            return found.group(0)
        files.append(address)
        return f"[{name}]" if name else ""

    return _PICTURE.sub(take, text).strip(), list(dict.fromkeys(files))


def shown_text(text: str) -> str:
    """The text of an answer without the blocks that only KT can draw."""
    parts = (
        segment["text"] if segment["kind"] == "markdown" else SHOWN_IN_KT
        for segment in split_message(text)
    )
    return "\n".join(part.strip("\n") for part in parts if part.strip()).strip()


def growing_text(text: str) -> str:
    """The same for an answer that is not complete: what stays the beginning of it."""
    text = _UNFINISHED_TAG.sub("", text)
    segments = split_message(text, final=False)
    if segments and segments[-1]["kind"] != "markdown":
        if not segments[-1]["closed"]:
            text = "".join(
                part["text"] if part["kind"] == "markdown" else f"{part['source']}\n"
                for part in segments[:-1]
            )
    else:
        before, line_end, line = text.rpartition("\n")
        text = before if may_open_block(line) else before + line_end + line
    return _UNFINISHED.sub("", shown_text(text))


__all__ = [
    "SYMBOL",
    "Conversation",
    "Said",
    "TurnOver",
    "growing_text",
    "shown_text",
    "symbol_label",
    "user_words",
    "without_symbols",
]
