"""Services that refuse a sound or a video because the model takes none."""

import re
from collections.abc import Callable, Iterable
from typing import Any
from weakref import WeakMethod

from kohakuterrarium.llm.media.played import SOUND, VIDEO, kind_of, played_in

_WORDS = {
    SOUND: re.compile(r"audio|sound|listen"),
    VIDEO: re.compile(r"video"),
}
# Refusals of a content part that name neither.
_ANY_PART = re.compile(
    r"content\[\]\.type|content type|content part|modalit|multimodal"
)
_NOT_TAKEN = re.compile(
    r"not support|n't support|unsupported|not (?:enabled|available|allowed|accept)|"
    r"at most 0|only (?:supports?|accepts?)|supported values|no endpoints|unknown|"
    r"unrecognized|cannot (?:process|handle)|not a multimodal"
)
# What is wrong with one recording, which another one may do right.
_THIS_ONE = re.compile(
    r"corrupt|decod|format|codec|too (?:long|short|large|big|many)|duration|"
    r"exceed|empty|size|base64"
)

# What each kind of provider, address and model refused in this process.
Provider = tuple[str, str, str]
_refused: dict[Provider, frozenset[str]] = {}
_listeners: list[WeakMethod] = []


class RecordingRefused(Exception):
    """The request has to be made again without the ``kinds`` that the model refused.

    ``said`` is what the service told, ``count`` how many recordings that were.
    """

    def __init__(self, kinds: frozenset[str], count: int, said: str) -> None:
        super().__init__(said)
        self.kinds, self.count, self.said = kinds, count, said


def names_recording(said: str) -> bool:
    """Whether the words of a refusal are about a sound or a video."""
    return any(words.search(said.lower()) for words in _WORDS.values())


def refusal_of(
    said: str, messages: Iterable[dict[str, Any]]
) -> RecordingRefused | None:
    """What a refused request says about the kinds of recordings in it.

    None when it holds none that KT made, or when only one recording is at fault.
    """
    sent = [kind_of(part) for part in played_in(messages) if "meta" in part]
    words = said.lower()
    if not sent or not _NOT_TAKEN.search(words) or _THIS_ONE.search(words):
        return None
    kinds = {kind for kind in set(sent) if _WORDS[kind].search(words)}
    if not kinds and _ANY_PART.search(words):
        kinds = set(sent)
    if not kinds:
        return None
    return RecordingRefused(frozenset(kinds), sum(k in kinds for k in sent), said)


def remember_refused(provider: Provider, kinds: frozenset[str]) -> None:
    """Play ``provider`` no more recordings of these ``kinds`` in this process."""
    _refused[provider] = refused_by(provider) | kinds
    for listener in [reference() for reference in _listeners]:
        if listener is not None:
            listener(provider)


def when_refused(listener: Callable[[Provider], None]) -> None:
    """Call a bound method with each provider that refuses, as long as its object lives."""
    _listeners[:] = [one for one in _listeners if one() is not None]
    _listeners.append(WeakMethod(listener))


def refused_by(provider: Provider) -> frozenset[str]:
    """The kinds of recordings that ``provider`` refused in this process."""
    return _refused.get(provider, frozenset())


__all__ = [
    "RecordingRefused",
    "names_recording",
    "refusal_of",
    "refused_by",
    "remember_refused",
    "when_refused",
]
