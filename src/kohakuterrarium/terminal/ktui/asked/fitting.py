"""How an approval or a question fits the terminal: what its notice says, and what its dialog.

In a short terminal the question stands once. In full screen the notice has rows of its own
beside the dialog, so the dialog has no title; inline both share their rows, so the title of
the dialog says what the notice would. The hints stand beside the question, not below it, and
sentences that would take too many rows follow one another.
"""

from dataclasses import dataclass, fields
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Picker
from rich.cells import cell_len

from kohakuterrarium.terminal.ktui.asked.pending import Pending, clip_rows
from kohakuterrarium.terminal.ktui.frame.areas import is_narrow
from kohakuterrarium.terminal.ktui.keys.stack import CHAT
from kohakuterrarium.terminal.ktui.view.calls.change import Line

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

# a list that keeps as many of its entries in sight as it can, with a KohakuTUI that has it
COMPARES = "compare" in {f.name for f in fields(Picker)}
NOTICE_ROWS = 5
# of a question its creature goes on without
GOES_ON_ROWS = 2
# the frame of a dialog
_FRAME = 4
# between sentences in one row, and before what stands beside the question
_JOINED, _BESIDE = " · ", "  "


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
    def in_title(self) -> bool:
        """The title of an open dialog says what its notice would."""
        return self.is_short and not self._is_full

    def told(self, pending: Pending, opened: bool) -> Told:
        """What the notice says under the question."""
        width, rows = self._room(pending, opened)
        listed = opened and self.is_short and not pending.explains_choices
        said = pending.lines(context=1 if opened else 0, listed=listed)
        text = "\n".join(line for line, _ in said)
        if self.is_short and pending.runs_on and clip_rows(text, width, rows)[1]:
            said = [(_JOINED.join(line for line, _ in said), None)]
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
            own = cell_len(note) + (len(_JOINED) if found else 0)
            if own <= room or (needed and note is keys):
                found.append(note)
                room -= own
        return found

    def title(self, pending: Pending, head: str) -> tuple[str, bool]:
        """``head`` and what it is about in the one row of a title, and whether that is all."""
        said = [line.strip() for line, _ in pending.lines(listed=True) if line.strip()]
        shown = said if pending.runs_on else said[:1]
        about = _JOINED.join(shown)
        width = max(1, self.shell.size[0] - _FRAME)
        title, hidden = clip_rows(f"{head}  {about}".rstrip(), width, 1)
        return title, not hidden and len(shown) == len(said)

    def form(
        self, pending: Pending, kind: str, head: str, plain: str | None
    ) -> dict[str, Any]:
        """The props of a dialog that follow the size of the terminal. ``head`` is its title
        and ``plain`` its placeholder where there is room."""
        title = head
        if self.in_title:
            title, _ = self.title(pending, head)
        elif self.is_short and not self.shell.chrome.reads(f"ask:{pending.id}"):
            title = ""
        form: dict[str, Any] = {pending.HEAD[kind]: title or None}
        if kind == "picker":
            # the row of a list's filter is there once something is typed
            form["placeholder"] = " " if self.is_short else plain
            if COMPARES:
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
