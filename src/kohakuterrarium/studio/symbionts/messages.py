"""Entries of a timeline as the messages ``kt-link`` prints.

An address in ``from`` or ``to`` can be written to as it stands.
"""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.builtins.tools.ask.outside import CLOSES_WITH
from kohakuterrarium.modules.output.questions.model import (
    in_full,
    may_answer_hint,
    split_version_id,
)

USER = "user"
#: So much of what it did last is told.
LAST_LETTERS = 200
#: What it did or said itself.
OWN_KINDS = frozenset({"told", "did", "joined", "left", "question", "closed"})
_NEWS = {
    "ended": "has finished its turn",
    "failed": "has failed",
    "interrupted": "was interrupted by the user",
    "cut_off": "was at work when KT ended on its machine; a message has it go on",
}
_IN_ROOM = 'they see your answer when you send it: kt-link send "{place}" "text"'
_DEEDS = {
    "started": 'started with the title "{title}"',
    "continued": 'continued "{title}"',
    "allowed": "allowed {text}",
    "denied": "denied {text}",
    "noted": "{item} [{state}] {text}",
    "finished": "{item} [{state}] {text}",
    "set": "{setting}: {text}",
}
# What a deed without a session was done to.
_THINGS = {"set": "the settings", "point": "the page of the user"}


def is_own(entry: dict[str, Any]) -> bool:
    return entry["kind"] in OWN_KINDS


def as_message(entry: dict[str, Any], name: str) -> dict[str, Any]:
    """One entry for the Symbiont ``name``."""
    own = is_own(entry)
    sender, to, text = _words(entry, name)
    return {
        "id": str(entry["seq"]),
        "ts": entry["at"],
        "kind": entry["kind"],
        "channel": None,
        "from": sender,
        "to": to,
        "text": text,
        "reply_to": entry.get("reply_to"),
        "own": own,
    }


def last_deed(entries: Iterable[dict[str, Any]], name: str) -> dict[str, Any] | None:
    """What the Symbiont ``name`` did last of ``entries``, the newest first."""
    entry = next((one for one in entries if is_own(one)), None)
    if entry is None:
        return None
    said, what = as_message(entry, name), entry["kind"]
    text = said["text"]
    if what == "question":
        what, text = "asked", str(entry["spec"].get("title") or "")
    elif what == "told" or entry.get("do") == "wrote":
        what = "wrote"
    return {
        "at": entry["at"],
        "what": what,
        # A person knows a session by its title.
        "to": entry.get("title") or said["to"],
        "text": " ".join(text.split())[:LAST_LETTERS],
    }


def _words(entry: dict[str, Any], name: str) -> tuple[str, str, str]:
    kind, text = entry["kind"], entry.get("text") or ""
    match kind:
        case "user":
            if asked := entry.get("may_answer"):
                # A kept message may name the only one by itself.
                asked = asked if isinstance(asked, list) else [asked]
                text = f"{text}\n{may_answer_hint(asked, CLOSES_WITH)}"
            if seen := entry.get("looked_at"):
                text = f"{text}\n({seen})"
            return USER, name, text
        case "answered":
            return USER, name, text
        case "question":
            spec = entry["spec"]
            return (
                name,
                USER,
                f"asks {spec['question_id']}: {in_full(spec, every_call=True)}",
            )
        case "closed":
            asked, _number = split_version_id(entry["question"])
            said = f": {text}" if text else ""
            return name, USER, f"{asked} is {entry['reason']}{said}"
        case "told":
            return name, USER, text
        case "did":
            return name, _address(entry) or _thing(entry), _deed(entry)
        case "joined" | "left":
            return name, USER, kind
        case "asks":
            choices = " | ".join(entry.get("choices") or ())
            options = f" [{choices}]" if choices else ""
            asks = f"asks {entry['question']}"
            if entry.get("for_user"):
                asks = f"hands in {entry['question']} for the user to decide"
            return _address(entry), name, f"{asks}: {text}{options}"
        case "gone":
            ended = "ended with KT on its machine. A message resumes it there"
            return entry["session"], name, ended
        case "stopped":
            return entry["session"], name, "was stopped by the user"
        case "message" if entry.get("by_user"):
            return _address(entry), name, f"{text}\n({_IN_ROOM.format(**entry)})"
        case _ if kind in _NEWS:
            said = f": {text}" if text else ""
            return _address(entry), name, _NEWS[kind] + said
    return _address(entry), name, text


def _address(entry: dict[str, Any]) -> str:
    if entry.get("place"):
        return entry["place"]
    places = (entry.get("session"), entry.get("creature"))
    return "/".join(place for place in places if place)


def _thing(entry: dict[str, Any]) -> str:
    return _THINGS.get(entry["do"], "your list")


def _deed(entry: dict[str, Any]) -> str:
    blank = {"title": "", "text": "", "item": "", "state": ""}
    return _DEEDS.get(entry["do"], "{text}").format_map({**blank, **entry})


__all__ = ["USER", "as_message", "is_own", "last_deed"]
