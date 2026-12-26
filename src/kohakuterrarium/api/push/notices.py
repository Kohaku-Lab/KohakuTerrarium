"""What a device is sent: a notification in its language, or that one is over.

The page gives the words when it switches a device on, with ``{target}``, ``{summary}``,
``{tool}`` and ``{name}`` in them. A device that ``answers`` gets the parts of a notification
too, and how to answer it without a page. Pure functions.
"""

import hashlib
import json
from typing import Any
from urllib.parse import quote, urlsplit

from kohakuterrarium.api.push.devices import PushDevice
from kohakuterrarium.api.push.items import (
    CRASHED,
    CUT_OFF,
    ENDED,
    GEMS,
    GIVEN,
    NOW,
    OUTSIDE,
    TOLD,
    UNEXPECTED,
    WAITS,
    WORKS,
    Item,
)
from kohakuterrarium.utils.wording.plain import plain_text

# How the texts begin that say what cut a turn off.
_CUT_OFF = {CUT_OFF: "cutOff", CRASHED: "crashed", UNEXPECTED: "ended"}
# The texts a page gives, and how long one may be.
WORDS = (
    "waitingTitle",
    "waitingBody",
    "waitingBodySummary",
    "allowTool",
    "cutOffBody",
    "cutOffMany",
    "crashedBody",
    "crashedMany",
    "endedBody",
    "endedMany",
    "completedTitle",
    "completedBody",
    "completedBodySummary",
    "stoppedTitle",
    "stoppedBody",
    "toldBody",
    "toldMore",
    "givenSession",
    "givenPearl",
    "answered",
    "now",
    "worksBody",
    "testTitle",
    "testBody",
)
MOST_WORDS = 300
# The most of a question or an answer that goes out.
SUMMARY = 240
_NAME = 80
_SIDE = 40
TEST = "test"
# A push service takes 4096 bytes, of which the seal needs some.
MOST_BYTES = 3800
_OPTION = 60


def _short(text: str, most: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= most else text[: most - 1].rstrip() + "…"


def _say(device: PushDevice, word: str, **values: str) -> str:
    """The text of ``word``; a value never stands for another place holder."""
    text = device.words.get(word, "")
    parts = text.replace("}", "{").split("{")
    return "".join(
        values.get(part, "") if at % 2 else part for at, part in enumerate(parts)
    )


def _target(item: Item, device: PushDevice) -> str:
    """The session, who in it and which generation of it, as the page names them."""
    session, who = _short(item.session, _NAME), _short(item.called or item.who, _NAME)
    # A device of before has no word for "now".
    side = _short(item.side.replace(NOW, _say(device, "now"), 1).strip(" ·"), _SIDE)
    names = (session, who, side)
    return " · ".join(dict.fromkeys(name for name in names if name))


def _packed(content: dict) -> bytes:
    return json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode()


def _words_of(item: Item, device: PushDevice, said: str) -> tuple[str, str]:
    """Title and text. Of an approval only the tool is named, never what it would do."""
    target, preview = _target(item, device), device.wants.get("preview", False)
    if item.kind == TOLD:
        text = _short(plain_text(item.text), SUMMARY) if preview else ""
        more = _say(device, "toldMore", n=str(item.more)) if item.more else ""
        first = text or _say(device, "toldBody", target=target)
        return target, "\n".join(part for part in (first, more) if part)
    if item.kind == GIVEN:
        name, copy = _short(item.who, _NAME), _short(item.session, _NAME)
        word = "givenPearl" if item.how == "pearl" else "givenSession"
        # A device of before has no words for it.
        return _say(device, word, name=name) or name, copy
    if item.kind == WORKS:
        return target, _say(device, "worksBody", target=target)
    if item.how in _CUT_OFF:
        word = _CUT_OFF[item.how] + ("Many" if item.more else "Body")
        # A device of before has no words for it.
        text = _say(device, word, target=target, n=str(item.more + 1))
        text = text or _say(device, "waitingBody", target=target)
        return _say(device, "waitingTitle"), text
    if item.kind == WAITS:
        title, short, long = "waitingTitle", "waitingBody", "waitingBodySummary"
        said = plain_text(item.text)
        if item.tool:
            said = _say(device, "allowTool", tool=item.tool)
    elif item.how == "completed":
        title, short, long = "completedTitle", "completedBody", "completedBodySummary"
        said = plain_text(said)
    else:
        title, short, long, said = "stoppedTitle", "stoppedBody", "stoppedBody", ""
    summary = _short(said, SUMMARY) if preview else ""
    word = long if summary else short
    return _say(device, title), _say(device, word, target=target, summary=summary)


def opening(
    item: Item, device: PushDevice, said: str = "", *, away: bool = False
) -> bytes:
    """The notification about ``item``; ``said`` is the beginning of the answer.

    ``away``: a tap opens another server than the one its session runs in, which knows
    the session only by its file.
    """
    title, body = _words_of(item, device, said)
    asks = item.id if item.kind == WAITS else ""
    away = away and bool(item.saved)
    scope = item.saved if away else item.scope
    about = {"id": item.id, "scope": scope, "asks": asks}
    about["place"] = place_of(item, away=away)
    about |= {"do": "show", "title": title, "body": body}
    if not device.wants.get("answers"):
        return _packed(about)
    return _fitted(about | _parts(item, device, said))


def place_of(item: Item, *, away: bool = False) -> list[str]:
    """Where a tap leads, as the page names its places; ``away`` as in :func:`opening`."""
    scope = item.saved if away else item.scope
    if item.kind == WAITS:
        return ["waiting", item.id, scope]
    if item.place:
        return list(item.place)
    if item.scope.startswith(GEMS):
        return ["gems", item.scope.removeprefix(GEMS)]
    return ["history" if away else "session", scope]


def _parts(item: Item, device: PushDevice, said: str) -> dict[str, Any]:
    """Who says what where, and since when; ``tag``: one takes the place of another with
    the same. ``ask``: where an answer goes and its options, when words are an answer.
    """
    tag = item.id
    if item.kind == WORKS:
        # The end of the turn comes under this one.
        tag = ENDED + tag.removeprefix(WORKS)
    parts: dict[str, Any] = {
        "kind": item.kind,
        "tag": tag,
        "who": _short(item.called or item.who, _NAME),
        "session": _short(item.session, _NAME),
        "at": item.at,
    }
    if not device.wants.get("preview"):
        return parts
    words = said if item.how == "completed" else item.text
    if item.tool:
        words = _say(device, "allowTool", tool=item.tool)
    parts["says"] = _short(plain_text(words), SUMMARY)
    if item.choices is not None and (to := _answer_path(item)):
        options = [[one["id"], _short(one["label"], _OPTION)] for one in item.choices]
        parts["ask"] = {"to": to, "options": options}
    return parts


def _answer_path(item: Item) -> str:
    question = quote(item.id, safe="")
    if item.scope.startswith(OUTSIDE):
        asker = quote(item.scope.removeprefix(OUTSIDE), safe="")
        return f"api/symbionts/{asker}/questions/{question}"
    session = quote(item.saved or item.scope, safe="")
    return f"api/sessions/{session}/questions/{question}/answer"


def _fitted(message: dict[str, Any]) -> bytes:
    """The message with as many options as a push service takes, ``more`` for the others."""
    packed, options = _packed(message), message.get("ask", {}).get("options")
    while len(packed) > MOST_BYTES and options:
        options.pop()
        message["ask"]["more"] = True
        packed = _packed(message)
    return packed


def _shows_all(device: PushDevice) -> bool:
    """Whether its browser ends the subscription after messages that showed nothing."""
    host = urlsplit(device.endpoint).hostname or ""
    return host.endswith(".push.apple.com")


def closing(item_id: str, device: PushDevice) -> bytes:
    """Has the device take away the notification with that id, or on an iPhone, iPad or in
    Safari quietly put one in its place that says it is over."""
    title = _say(device, "answered") if _shows_all(device) else ""
    return _packed({"do": "close", "id": item_id, "title": title})


def trying(device: PushDevice) -> bytes:
    """A notification that only shows that they come."""
    title, body = _say(device, "testTitle"), _say(device, "testBody")
    about = {"id": TEST, "scope": "", "asks": "", "place": []}
    return _packed({"do": "show", "title": title, "body": body, **about})


def topic_of(item_id: str) -> str:
    """The same for all messages about one thing; tells the push service nothing of it."""
    return hashlib.sha256(item_id.encode()).hexdigest()[:32]


__all__ = [
    "MOST_WORDS",
    "WORDS",
    "closing",
    "opening",
    "place_of",
    "topic_of",
    "trying",
]
