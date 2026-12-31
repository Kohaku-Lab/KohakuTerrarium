"""How an approval or a question fits the terminal: what its notice says, and what its dialog.

In a short terminal the question stands once. In full screen the notice has rows of its own
beside the dialog, so the dialog has no title; inline both share their rows, so the dialog
stands alone. The hints stand beside the question, not below it, and sentences that would take
too many rows follow one another. What a dialog is about stands in the line around it in every
frame in which the notice does not show it: KohakuTUI draws a size before KT hears of it.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Node
from rich.cells import cell_len

from kohakuterrarium.terminal.ktui.asked.pending import JOINED, Pending, clip_rows
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.frame.areas import is_narrow
from kohakuterrarium.terminal.ktui.keys.stack import CHAT
from kohakuterrarium.terminal.ktui.view.calls.change import Line

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

NOTICE_ROWS = 5
# of a question its creature goes on without
GOES_ON_ROWS = 2
# as much of a command as goes to the line around its dialog, to be cut there
GIST_LIMIT = 1000
# what the line around a dialog takes beside its text
_EDGE = 6
# before what stands beside the question
_BESIDE = "  "


@dataclass(frozen=True)
class Told:
    """The lines of a notice, how many it leaves out, and whether that is all that is asked."""

    lines: list[Line]
    hidden: int
    is_whole: bool


class Fitting:
    """The room there is for what is asked, and how it is used."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    @property
    def is_short(self) -> bool:
        return self.shell.chrome.around.is_short

    @property
    def _is_full(self) -> bool:
        return self.shell.mode == "fullscreen"

    @property
    def alone(self) -> bool:
        """An open dialog has all the rows there are, without a notice above it."""
        return self.is_short and not self._is_full

    def told(self, pending: Pending, opened: bool) -> Told:
        """What the notice says under the question."""
        width, rows = self._room(pending, opened)
        listed = opened and self.is_short and not pending.explains_choices
        said = pending.lines(context=1 if opened else 0, listed=listed)
        text = "\n".join(line for line, _ in said)
        if self.is_short and pending.runs_on and clip_rows(text, width, rows)[1]:
            said = [(JOINED.join(line for line, _ in said), None)]
            text = said[0][0]
        body, hidden = clip_rows(text, width, rows)
        if hidden == 1 and not self.is_short:
            # the last line takes no more room than the note that it is missing
            whole, left = clip_rows(text, width, rows + 1)
            body, hidden = (body, hidden) if left else (whole, left)
        shown = body.split("\n") if body else []
        lines = [(line, tone) for line, (_, tone) in zip(shown, said)]
        whole = len(pending.lines(context=None, listed=listed))
        is_whole = not hidden and (len(said) >= whole or pending.runs_on)
        return Told(lines, hidden, is_whole)

    def beside(self, pending: Pending, notes: list[str], keys: str) -> list[str]:
        """The ``notes`` there is room for in the row of the question, and the ``keys`` that
        open it; without a line of keys on the screen these are told in any case."""
        room = self._width() - cell_len(pending.title) - len(_BESIDE)
        needed = not self.shell.chrome.around.key_line
        found: list[str] = []
        for note in filter(None, (*notes, keys)):
            own = cell_len(note) + (len(JOINED) if found else 0)
            if own <= room or (needed and note is keys):
                found.append(note)
                room -= own
        return found

    def says_all(self, pending: Pending) -> bool:
        """Whether a dialog that stands alone says all there is."""
        gist, is_whole = pending.gist
        return is_whole and self._in_edge(gist)

    def _in_edge(self, text: str) -> bool:
        """Whether the line around a dialog has room for all of ``text``."""
        return cell_len(text) <= self.shell.size[0] - _EDGE

    def form(
        self,
        pending: Pending,
        kind: str,
        head: str,
        plain: str | None,
        told: Node | None,
    ) -> dict[str, Any]:
        """The props of a dialog that follow the size of the terminal. ``head`` is its title
        and ``plain`` its placeholder where there is room; ``told`` shows what it is about.
        """
        title, about = head, one_line(pending.gist[0], GIST_LIMIT)
        reads = self.shell.chrome.reads(f"ask:{pending.id}")
        if self.is_short and not self.alone and not reads:
            title, both = "", JOINED.join(filter(None, (about, head)))
            about = both if self._in_edge(both) or not about else about
        form: dict[str, Any] = {
            pending.HEAD[kind]: title or None,
            "about": about or None,
            "about_node": told.id if told is not None else None,
        }
        if kind == "picker":
            # the row of a list's filter is there once something is typed
            form["placeholder"] = " " if self.is_short else plain
            form["compare"] = self.is_short or is_narrow(self.shell.size[0])
        return form

    def _room(self, pending: Pending, opened: bool) -> tuple[int, int]:
        """The cells and rows the notice's body may take: what the live region surely shows
        beside the side panels, the question and the hints."""
        lines = self.shell.size[1]
        rows = lines // 3 - 4 if self._is_full else lines // 2 - 4
        waits = pending.waits or opened
        if self.is_short:
            # a third of the rows, with the question in the first, and the row that says what
            # a creature does that goes on
            rows = max(1, lines // 3 - (1 if waits else 2))
        rows = max(1 if self.is_short else 2, rows)
        if not opened:
            rows = min(NOTICE_ROWS if waits else GOES_ON_ROWS, rows)
        return self._width(), rows

    def _width(self) -> int:
        """The cells of a row of the notice."""
        if self._is_full:
            return max(24, self.shell.chrome.columns(CHAT) - 4)
        return max(24, self.shell.size[0] - 6)


__all__ = ["Fitting", "Told"]
