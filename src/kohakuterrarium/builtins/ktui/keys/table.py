"""Every key ktui knows: what it is written as, what it does, what it is bound to, and when the
key line shows it. Binding, the key line, the key help and the README's table all read this.
"""

from collections.abc import Callable
from dataclasses import dataclass

from kohakuterrarium.builtins.ktui.keys.state import KeyState

EVERYWHERE = "Everywhere"
WRITING = "Writing"
WAITING = "Approvals and questions"
FULL_SCREEN = "Full screen"
GROUPS = (EVERYWHERE, WRITING, WAITING, FULL_SCREEN)

# pages whose first control is a choice
CHOICES = ("debug", "settings")

ESC_STEP = "esc"
ESC_STOP = "esc esc"

Hint = Callable[[KeyState], str]


@dataclass(frozen=True)
class Key:
    """One row of the table. ``binds`` are (chord, action) pairs ktui binds; without them the
    key is KohakuTUI's own or the shell's esc / ctrl+c. ``hint`` gives the key line's word for
    it, empty while the key does nothing."""

    show: str
    does: str
    group: str
    binds: tuple[tuple[str, str], ...] = ()
    hint: Hint | None = None
    # at the right end of the key line, where the way back keeps its place
    right: bool = False


def _when(word: str, test: Callable[[KeyState], bool]) -> Hint:
    return lambda s: word if test(s) else ""


def _empty(s: KeyState) -> bool:
    return s.typing and not s.draft


def _enter(s: KeyState) -> str:
    if s.paging:
        return "" if s.page == "debug" else "open"
    if not s.typing:
        return ""
    if s.editing:
        return "send again from here"
    return ("queue" if s.working else "send") if s.draft else ""


def _tab(s: KeyState) -> str:
    if s.form:
        return "next field"
    return "next" if s.paging else ""


def _step_back(s: KeyState) -> str:
    if s.dialog:
        return "close"
    if s.form:
        return "cancel"
    if s.opened:
        return "back"
    if s.editing:
        return "cancel the edit"
    return "clear" if s.draft else ""


def _stop(s: KeyState) -> str:
    base = s.typing and not (s.opened or s.editing or s.draft)
    return "stop" if base and s.working else ""


# in the order the key line fills up: what fits is shown from the first on
KEYS = (
    Key(
        "F2",
        "open what waits above the input",
        WAITING,
        (("f2", "answer"),),
        _when("answer", lambda s: s.waiting > 0 and (s.typing or s.paging)),
    ),
    Key(
        "alt+j",
        "show the next one waiting",
        WAITING,
        (("alt+j", "next_approval"),),
        _when("next one", lambda s: s.waiting > 1 and (s.typing or s.paging)),
    ),
    Key("tab", "next area, control or field", EVERYWHERE, hint=_tab),
    Key(
        "↑↓",
        "pick; in the input: what was sent before",
        EVERYWHERE,
        hint=_when("pick", lambda s: s.paging and s.page != "debug"),
    ),
    Key(
        "←→",
        "change a choice",
        EVERYWHERE,
        hint=_when("change", lambda s: s.form or (s.paging and s.page in CHOICES)),
    ),
    Key("enter", "send; while a turn runs: queue", WRITING, hint=_enter),
    Key(
        "ctrl+s",
        "send now, ahead of the running turn (ctrl+enter)",
        WRITING,
        hint=_when("send now", lambda s: s.typing and s.draft and bool(s.working)),
    ),
    Key(
        "shift+enter",
        "new line (alt+enter, or \\ then enter)",
        WRITING,
        hint=_when("new line", lambda s: s.typing and s.draft),
    ),
    Key(
        "alt+↑↓",
        "the chat above, the chat below (ctrl+pgup, ctrl+pgdn)",
        EVERYWHERE,
        (
            ("alt+up", "prev_chat"),
            ("alt+down", "next_chat"),
            ("ctrl+pageup", "prev_chat"),
            ("ctrl+pagedown", "next_chat"),
        ),
        _when("switch chat", lambda s: _empty(s) and s.chats > 1),
    ),
    Key(
        "ctrl+x",
        "cancel the last queued message",
        WRITING,
        (("ctrl+x", "unqueue"),),
        _when("cancel the queued one", lambda s: s.typing and s.queued > 0),
    ),
    Key("/", "commands", WRITING, hint=_when("commands", _empty)),
    Key(
        "@",
        "name a file (it is attached) or a creature",
        WRITING,
        hint=_when("files", _empty),
    ),
    Key("!", "run a shell command in the creature's folder", WRITING),
    Key("ctrl+r", "search what was sent before", WRITING),
    Key("ctrl+g", "write the message in $EDITOR", WRITING),
    Key(
        "alt+v",
        "attach the picture on the clipboard (a file: /attach)",
        WRITING,
        (("alt+v", "paste_image"),),
    ),
    Key(
        "↓",
        "from the input: sub-agents, jobs, approvals",
        EVERYWHERE,
        hint=_when("what is running", lambda s: _empty(s) and s.active > 0),
    ),
    Key("ctrl+b", "jobs", EVERYWHERE, (("ctrl+b", "jobs"),)),
    Key(
        "ctrl+t",
        "full screen on, off",
        EVERYWHERE,
        (("ctrl+t", "toggle_mode"),),
        _when("full screen", lambda s: _empty(s) and not s.fullscreen),
    ),
    Key("ctrl+o", "open every folded call", EVERYWHERE),
    Key(
        ESC_STEP,
        "one step back; it also clears the draft (↑ returns it)",
        EVERYWHERE,
        hint=_step_back,
        right=True,
    ),
    Key(ESC_STOP, "stop the creature you see", EVERYWHERE, hint=_stop, right=True),
    Key(
        "ctrl+c",
        "clear the draft, else stop at once; twice when idle: leave",
        EVERYWHERE,
    ),
    Key(
        "F1",
        "these keys (? in an empty input, /keys)",
        EVERYWHERE,
        (("f1", "help"),),
        _when("keys", lambda s: s.paging or (s.typing and not s.draft)),
        right=True,
    ),
    Key(
        "alt+1 … 5",
        "Chat, Graph, Status, Debug, Settings",
        FULL_SCREEN,
        tuple((f"alt+{n}", f"page_{n}") for n in range(1, 6)),
        _when("pages", lambda s: s.paging),
    ),
    Key("ctrl+↑", "pick a message, then its keys are on the last row", FULL_SCREEN),
    Key("ctrl+f", "find in the conversation", FULL_SCREEN),
    Key("ctrl+home end", "top, bottom of the conversation", FULL_SCREEN),
    Key("alt+r", "the list of chats", FULL_SCREEN, (("alt+r", "toggle_rail"),)),
    Key("alt+s", "the activity panel", FULL_SCREEN, (("alt+s", "toggle_side"),)),
    Key("F6", "next area", FULL_SCREEN),
    Key("alt+←→", "width of the panel with the keys", FULL_SCREEN),
    Key(
        "drag",
        "select and copy text (shift+drag: the terminal's way)",
        FULL_SCREEN,
    ),
)


def bindings() -> dict[str, str]:
    """Chord → action, all that ktui binds."""
    return {chord: action for key in KEYS for chord, action in key.binds}


def grouped(fullscreen: bool = True) -> list[tuple[str, list[Key]]]:
    """The table by group; inline leaves the full-screen keys out."""
    groups = [g for g in GROUPS if fullscreen or g != FULL_SCREEN]
    return [(g, [k for k in KEYS if k.group == g]) for g in groups]


def markdown() -> str:
    """The table as documentation."""
    lines = ["| Key | Does |", "| --- | --- |"]
    for group, keys in grouped():
        lines.append(f"| **{group}** | |")
        lines += [f"| `{k.show}` | {k.does} |" for k in keys]
    return "\n".join(lines)
