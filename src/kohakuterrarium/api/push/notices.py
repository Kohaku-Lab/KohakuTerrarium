"""What a device is sent: a notification in its language, or that one is over.

The page gives the words when it switches a device on, with ``{target}``, ``{summary}``,
``{tool}`` and ``{name}`` in them. Pure functions.
"""

import hashlib
import json
import re
from urllib.parse import urlsplit

from kohakuterrarium.api.push.devices import PushDevice
from kohakuterrarium.api.push.items import (
    CRASHED,
    CUT_OFF,
    GEMS,
    GIVEN,
    NOW,
    TOLD,
    WAITS,
    Item,
)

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
    "testTitle",
    "testBody",
)
MOST_WORDS = 300
# The most of a question or an answer that goes out.
SUMMARY = 240
_NAME = 80
_SIDE = 40
TEST = "test"


def _short(text: str, most: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= most else text[: most - 1].rstrip() + "…"


# What marks a text in Markdown: headings, quotes, lists, emphasis, code and links.
_LINE_MARKS = re.compile(r"^\s*(?:#{1,6}\s+|>\s?|[-*+]\s+|```.*$)", re.MULTILINE)
_LINKS = re.compile(r"!?\[([^\]]*)\]\([^)\s]*\)")
_MARKS = re.compile(r"\*\*|~~|`")


def plain(text: str) -> str:
    """``text`` without the marks of Markdown, which a notification does not draw."""
    return _MARKS.sub("", _LINKS.sub(r"\1", _LINE_MARKS.sub("", text)))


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
        text = _short(plain(item.text), SUMMARY) if preview else ""
        more = _say(device, "toldMore", n=str(item.more)) if item.more else ""
        first = text or _say(device, "toldBody", target=target)
        return target, "\n".join(part for part in (first, more) if part)
    if item.kind == GIVEN:
        name, copy = _short(item.who, _NAME), _short(item.session, _NAME)
        word = "givenPearl" if item.how == "pearl" else "givenSession"
        # A device of before has no words for it.
        return _say(device, word, name=name) or name, copy
    if item.how in (CUT_OFF, CRASHED):
        one, many = ("cutOffBody", "cutOffMany")
        if item.how == CRASHED:
            one, many = ("crashedBody", "crashedMany")
        word = many if item.more else one
        # A device of before has no words for it.
        text = _say(device, word, target=target, n=str(item.more + 1))
        text = text or _say(device, "waitingBody", target=target)
        return _say(device, "waitingTitle"), text
    if item.kind == WAITS:
        title, short, long = "waitingTitle", "waitingBody", "waitingBodySummary"
        said = _say(device, "allowTool", tool=item.tool) if item.tool else item.text
    elif item.how == "completed":
        title, short, long = "completedTitle", "completedBody", "completedBodySummary"
        said = plain(said)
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
    if asks:
        place = ["waiting", item.id, scope]
    elif item.place:
        place = list(item.place)
    elif item.scope.startswith(GEMS):
        place = ["gems", item.scope.removeprefix(GEMS)]
    else:
        place = ["history" if away else "session", scope]
    about = {"id": item.id, "scope": scope, "asks": asks, "place": place}
    return _packed({"do": "show", "title": title, "body": body, **about})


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


__all__ = ["MOST_WORDS", "WORDS", "closing", "opening", "topic_of", "trying"]
