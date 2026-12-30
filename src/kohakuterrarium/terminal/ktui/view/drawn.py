"""What a creature's transcript shows, set against its recorded history: after a lost
connection or a change of members only what is new is drawn.

What was said (by the user, by others, by the creature) is compared in its order; tool
calls are known by their id, notices by their text and how often it came.
"""

from collections import Counter
from dataclasses import dataclass, field
from os.path import commonprefix
from typing import Any

from kohakuterrarium.skills.user_slash import typed_line
from kohakuterrarium.terminal.ktui.history.spent import Usage
from kohakuterrarium.terminal.ktui.view.state import AtLimit

Call = tuple[str, tuple]

# replies that begin and end alike are one: a part may be missing where a connection was lost
ENDS = 24
STARTS = {
    "tool_start": "tool",
    "subagent_start": "subagent",
    "tool_runs": "tool",
    "subagent_runs": "subagent",
}
JOB_ENDS = {"tool_end": "tool", "subagent_end": "subagent"}
NOTICES = {
    "notice",
    "error",
    "image",
    "given",
    "media",
    "compact_end",
    "line",
    "open_question",
}
# what a command answered; the history titles it a little differently
ANSWER = "markdown_notice"
# drawn as it happens and from the history with times that differ a little
TIMED = {"turn_took"}


@dataclass
class Said:
    kind: str
    parts: list[str]
    # the calls that drew it, by their place in the list
    calls: list[int] = field(default_factory=list)
    # the blanks at the end of a reply, which ``parts`` do not have
    blanks: str = ""

    @property
    def text(self) -> str:
        if len(self.parts) > 1:
            self.parts = ["".join(self.parts)]
        return self.parts[0]


class Recorded(AtLimit):
    """Takes the place of a view in a replay: keeps what would be drawn."""

    def __init__(self, usage: Usage) -> None:
        self.usage = usage
        self.versions: dict[int, tuple[int, int]] = {}
        self.unread = 0
        self.calls: list[Call] = []

    def render(self, method: str, *args: Any) -> None:
        if method != "older":
            self.calls.append((method, args))

    aside = render


class Drawn:
    def __init__(self) -> None:
        self.said: list[Said] = []
        # turns of the history that are not shown above it
        self.older = 0
        self._others: Counter[tuple] = Counter()

    def note(self, method: str, args: tuple, place: int = 0) -> None:
        """A view draws ``method(*args)``."""
        if method == "older":
            self.older = args[0]
        elif (one := _said(method, args)) is not None:
            kind, text = one
            blanks = args[0][len(args[0].rstrip()) :] if kind == "text" else ""
            if not text:
                if blanks and self.said and self.said[-1].kind == "text":
                    self.said[-1].blanks += blanks
                return
            if kind == "text" and self.said and self.said[-1].kind == "text":
                self.said[-1].parts.append(text)
            else:
                self.said.append(Said(kind, [text]))
            self.said[-1].calls.append(place)
            self.said[-1].blanks = blanks
        elif (other := _other(method, args)) is not None:
            self._others[other] += 1

    def precede(self, other: "Drawn", older: int) -> None:
        """``other`` was drawn above it, with ``older`` turns not shown before that."""
        self.said = other.said + self.said
        self._others += other._others
        self.older = older

    def missing(self, calls: list[Call], running: bool = False) -> list[Call] | None:
        """What of a whole recorded history is not drawn yet; None when the transcript
        shows something else than that history. ``running``: a turn is not all recorded.
        """
        calls = calls[self._first(calls) :]
        history = Drawn()
        for place, (method, args) in enumerate(calls):
            history.note(method, args, place)

        at, matched, rest = 0, 0, calls
        for said in history.said:
            last = said is history.said[-1]
            for here in range(at, len(self.said)):
                mine = self.said[here]
                if _alike(mine, said, here == len(self.said) - 1, last):
                    break
            else:
                break
            at, matched = here + 1, matched + 1
            rest = _after(calls, said, mine)
        behind = running and matched == len(history.said)
        if at < len(self.said) and not behind:
            return None
        earlier = calls[: len(calls) - len(rest)]
        return self._not_drawn(rest, Counter(_other(*call) for call in earlier))

    def _not_drawn(self, calls: list[Call], came: Counter) -> list[Call]:
        """Those of ``calls`` that are not shown; ``came`` counts what stands before them."""
        left = []
        for call in calls:
            other = _other(*call)
            came[other] += 1
            counted = call[0] in NOTICES | TIMED | {ANSWER}
            again = counted and came[other] > self._others[other]
            if again or other not in self._others:
                left.append(call)
        return left

    def beyond(self, restated: str) -> str:
        """What of the reply being written, sent again from its beginning, is not drawn."""
        mine = self.said[-1] if self.said else None
        if mine is None or mine.kind != "text":
            return restated
        plain = _plain(restated)
        for count in range(min(len(plain), len(mine.text)), 0, -1):
            if mine.text.endswith(plain[:count]):
                return _beyond(restated, count, mine.blanks)
        return restated

    def _first(self, calls: list[Call]) -> int:
        """Where the part that is shown begins."""
        if not self.older:
            return 0
        users = [i for i, (method, _) in enumerate(calls) if method == "user_message"]
        return users[self.older] if self.older < len(users) else 0


def _said(method: str, args: tuple) -> tuple[str, str] | None:
    if method == "user_message":
        # commands are shown, and no history has them; of a skill it has the instructions
        own = typed_line(args[0]).startswith(("/", "!"))
        return None if own else ("user", _plain(args[0]))
    if method == "text":
        return "text", _plain(args[0])
    if method == "inbound":
        return "inbound", _plain(f"{args[0].source}:{args[0].text}")
    return None


def _other(method: str, args: tuple) -> tuple | None:
    if method in STARTS:
        return STARTS[method], "start", args[0]
    if method in JOB_ENDS:
        return JOB_ENDS[method], "end", args[0]
    if method in TIMED:
        return (method,)
    if method == ANSWER:
        return method, _plain(args[1])
    return (method, str(args[0])) if method in NOTICES else None


def _plain(text: str) -> str:
    return "".join(text.split())


def _alike(mine: Said, theirs: Said, my_last: bool, their_last: bool) -> bool:
    a, b = mine.text, theirs.text
    if mine.kind != theirs.kind:
        return False
    if a == b or mine.kind != "text":
        return a == b
    if min(len(a), len(b)) > ENDS and a[:ENDS] == b[:ENDS] and a[-ENDS:] == b[-ENDS:]:
        return True
    return (my_last and b.startswith(a)) or (their_last and a.startswith(b))


def _after(calls: list[Call], theirs: Said, mine: Said) -> list[Call]:
    """The calls after one that is drawn; of a reply that is drawn in part also its rest,
    with what stands between its texts."""
    if theirs.kind == "text" and theirs.text.startswith(mine.text):
        left = len(mine.text)
        for place in theirs.calls:
            text = calls[place][1][0]
            size = len(_plain(text))
            if size > left:
                rest = _beyond(text, left, mine.blanks)
                return [("text", (rest,)), *calls[place + 1 :]]
            left -= size
            if not left:
                return calls[place + 1 :]
    return calls[theirs.calls[-1] + 1 :]


def _beyond(text: str, count: int, blanks: str) -> str:
    """``text`` after its first ``count`` characters that are not blank, and after those of
    the ``blanks`` that follow them."""
    for at, char in enumerate(text):
        if not count:
            return text[at + len(commonprefix([text[at:], blanks])) :]
        count -= not char.isspace()
    return ""


__all__ = ["Drawn", "Recorded"]
