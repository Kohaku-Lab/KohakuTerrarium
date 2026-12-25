"""Every key ktui knows: what it is written as, what it does, what it is bound to, and when the
key line shows it. Binding, the key line, the key help and the README's table all read this.
"""

from collections.abc import Callable
from dataclasses import dataclass

from kohakuterrarium.terminal.ktui.keys.state import KeyState
from kohakuterrarium.terminal.ktui.words import many, say

EVERYWHERE = "Everywhere"
WRITING = "Writing"
WAITING = "Approvals and questions"
FULL_SCREEN = "Full screen"
GRAPH = "On the Graph page"
WORK = "On the Work page"
DEBUG = "On the Debug page"
SETTINGS = "On the Settings page"
GROUPS = (EVERYWHERE, WRITING, WAITING, FULL_SCREEN, GRAPH, WORK, DEBUG, SETTINGS)

ESC_STEP = "esc"
ESC_STOP = "esc esc"

# what enter does on the Work page's list
WORK_ENTER = (
    ("read", "read"),
    ("answer", "answer"),
    ("go_on", "continue"),
    ("menu", "actions"),
)

# groups of what works in full screen only
ON_PAGES = (FULL_SCREEN, GRAPH, WORK, DEBUG, SETTINGS)

# what ↑↓, ←→ and enter do on each kind of control of an inline block; elsewhere ↑↓ move on
BLOCK = {
    "slider": {"←→": "change"},
    "number": {"←→": "change"},
    "rating": {"←→": "change"},
    "select": {"←→": "choose"},
    "radio": {"←→": "choose"},
    "toggle": {"enter": "on / off"},
    "checkbox": {"enter": "on / off"},
    "text": {"enter": "next"},
    "button": {"enter": "press"},
    "buttons": {"←→": "choose", "enter": "press"},
    "quiz": {"←→": "choose", "enter": "answer"},
    "quiz_row": {"↑↓": "choose", "enter": "answer"},
    "tabs": {"←→": "switch"},
    "table": {"←→": "column", "enter": "sort"},
    "tree": {"↑↓": "pick", "←→": "open, close"},
}

Hint = Callable[[KeyState], str]

# bound only while the palette is open: they would take these keys from the input box
PICKING = {
    "up": "pick_up",
    "down": "pick_down",
    "pageup": "pick_pageup",
    "pagedown": "pick_pagedown",
    "tab": "pick_tab",
    "enter": "pick_enter",
}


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
    # stays when the line has no room for every entry
    stays: bool = False
    # at the right end of the key line, where the way back keeps its place
    right: bool = False
    # bound only while this page has the keys
    page: str = ""
    # for something rare: at the end of its group in the list of keys
    rare: bool = False


def _when(word: str, test: Callable[[KeyState], bool]) -> Hint:
    return lambda s: word if test(s) else ""


def _empty(s: KeyState) -> bool:
    return s.empty


def _drafting(s: KeyState) -> bool:
    return s.typing and s.draft and not (s.picking or s.completing)


def _free(s: KeyState) -> bool:
    """Nothing is open that names its own keys."""
    return s.typing or s.paging or s.inside


def _answer(s: KeyState) -> str:
    if not s.elsewhere:
        return "answer" if (s.waiting or s.stopped) and _free(s) else ""
    more = many(s.elsewhere, "{n} in another session", "{n} in other sessions")
    return f"{say('answer')} · {more}" if _free(s) else ""


def _in_block(key: str, s: KeyState, word: str = "") -> str:
    return BLOCK[s.block].get(key, word) if s.inside else ""


def _pick(s: KeyState) -> str:
    lists = s.picking or s.paging or (s.completing and s.typing)
    return _in_block("↑↓", s, "move") or ("pick" if lists else "")


def _change(s: KeyState) -> str:
    changes = s.form or (s.paging and "change" in s.can)
    return _in_block("←→", s) or ("change" if changes else "")


def _enter(s: KeyState) -> str:
    if s.inside:
        return _in_block("enter", s)
    if s.picking:
        return "open" if s.covered else "run"
    if s.paging and s.page == "work":
        return next((word for what, word in WORK_ENTER if what in s.can), "")
    if s.paging and s.page in ("debug", "settings"):
        words = (c.partition(":")[2] for c in s.can if c.startswith("enter:"))
        return next(words, "")
    if s.paging:
        return "open"
    if s.writing:
        return "create"
    if not s.typing:
        return ""
    if s.completing:
        return "fill in"
    if s.editing:
        return "send again from here"
    return ("queue" if s.working else "send") if s.draft else ""


def _tab(s: KeyState) -> str:
    if s.picking:
        return "" if s.covered else "fill in"
    if s.inside:
        return "next"
    return "next field" if s.form else ""


def _can(what: str, word: str) -> Hint:
    return _when(word, lambda s: s.paging and what in s.can)


def _pause(s: KeyState) -> str:
    words = {"pause": "pause", "resume": "resume", "restart": "start again"}
    return next((words[w] for w in words if s.paging and w in s.can), "")


def _step_back(s: KeyState) -> str:
    if s.dialog:
        return "close"
    if s.form:
        return "cancel"
    if s.picking or (s.completing and s.typing):
        return "close"
    if s.writing:
        return "cancel"
    if s.inside:
        return "leave"
    if s.opened:
        return "back"
    if s.editing:
        return "cancel the edit"
    if s.answering:
        return "do not answer it"
    return "clear" if s.draft else ""


def _node(s: KeyState) -> str:
    words = {"hangs": "restart the creatures", "stopped": "start again"}
    return words.get(s.node, "") if _free(s) else ""


def _stop(s: KeyState) -> str:
    base = s.typing and not (s.opened or s.editing or s.answering or s.draft)
    return "stop" if base and s.stops else ""


# in the order the key line fills up: what fits is shown from the first on
KEYS = (
    Key(
        "alt+n",
        "when all creatures of the server do not answer: restart them",
        EVERYWHERE,
        (("alt+n", "restart_node"),),
        _node,
        rare=True,
    ),
    Key(
        "alt+t",
        "while the service of a model does not answer: ask it now",
        EVERYWHERE,
        (("alt+t", "outage_now"),),
        _when("try now", lambda s: s.outage and s.typing),
        rare=True,
    ),
    Key(
        "alt+x",
        "while the service of a model does not answer: stop trying",
        EVERYWHERE,
        (("alt+x", "outage_stop"),),
        _when("stop trying", lambda s: s.outage and s.typing),
        rare=True,
    ),
    Key(
        "alt+m",
        "when a money limit ended the turn: go on with more",
        EVERYWHERE,
        (("alt+m", "allow_more"),),
        _when("go on with more", lambda s: s.more and s.typing),
        rare=True,
    ),
    Key(
        "alt+g",
        "download what opens every kind of sound and video, where the creature runs",
        EVERYWHERE,
        (("alt+g", "get_converter"),),
        _when("open sounds and videos", lambda s: s.converter and s.typing),
        rare=True,
    ),
    Key(
        "F2",
        "open what waits above the input",
        WAITING,
        (("f2", "answer"),),
        _answer,
    ),
    Key(
        "alt+j",
        "show the next one waiting",
        WAITING,
        (("alt+j", "next_approval"),),
        _when("next one", lambda s: s.waiting > 1 and _free(s)),
    ),
    Key(
        "tab",
        "next area, control or field; from the input: into the newest block",
        EVERYWHERE,
        hint=_tab,
    ),
    Key(
        "s",
        "the creature sends to the channel, or no longer",
        GRAPH,
        (("s", "graph_send"),),
        _can("send", "sends"),
        page="graph",
    ),
    Key(
        "l",
        "the creature listens to the channel, or no longer",
        GRAPH,
        (("l", "graph_listen"),),
        _can("listen", "listens"),
        page="graph",
    ),
    Key(
        "m",
        "the creature's model",
        GRAPH,
        (("m", "graph_model"),),
        _can("model", "model"),
        page="graph",
    ),
    Key(
        "t",
        "stop the creature, or start it again",
        GRAPH,
        (("t", "graph_switch"),),
        lambda s: _can("stop", "stop")(s) or _can("start", "start")(s),
        page="graph",
    ),
    Key(
        "x",
        "remove the creature or the channel whose name is selected",
        GRAPH,
        (("x", "graph_remove"),),
        _can("remove", "remove"),
        page="graph",
    ),
    Key(
        "e",
        "change the channel, when a creature reads it, or how many it may spawn",
        GRAPH,
        (("e", "graph_change"),),
        lambda s: _can("edit", "edit")(s) or _can("limits", "limits")(s),
        page="graph",
    ),
    Key(
        "b",
        "whether the creature asks before it changes something",
        GRAPH,
        (("b", "graph_before"),),
        _can("before", "before changes"),
        page="graph",
    ),
    Key(
        "a",
        "add a creature",
        GRAPH,
        (("a", "graph_add"),),
        _can("add", "add creature"),
        page="graph",
    ),
    Key(
        "n",
        "a new channel",
        GRAPH,
        (("n", "graph_name"),),
        _can("name", "new channel"),
        page="graph",
    ),
    Key(
        "u",
        "undo the last change to a channel or to who sends or listens",
        GRAPH,
        (("u", "graph_undo"),),
        _can("undo", "undo"),
        page="graph",
    ),
    Key(
        "i",
        "connect Claude Code, Codex, agy …; who is here",
        GRAPH,
        (("i", "graph_invite"),),
        _can("invite", "connect agent"),
        page="graph",
    ),
    Key(
        "p",
        "another picture for the creature",
        GRAPH,
        (("p", "graph_look"),),
        _can("look", "picture"),
        page="graph",
    ),
    Key(
        "d",
        "let the creature become two, with the same past",
        GRAPH,
        (("d", "graph_two"),),
        _can("two", "become two"),
        page="graph",
    ),
    Key(
        "g",
        "have the second one tell the first what it learned, and leave",
        GRAPH,
        (("g", "graph_back"),),
        _can("back", "give back"),
        page="graph",
    ),
    Key(
        "↑ ↓ ← →",
        "over the creatures, the channels and where they cross",
        GRAPH,
        (
            ("up", "graph_up"),
            ("down", "graph_down"),
            ("left", "graph_left"),
            ("right", "graph_right"),
        ),
        page="graph",
    ),
    Key(
        "↑↓",
        "pick; in the input: what was sent before",
        EVERYWHERE,
        hint=_pick,
    ),
    Key(
        "←→",
        "logs, events, the system prompt, tool calls",
        DEBUG,
        (("left", "debug_left"), ("right", "debug_right"), ("tab", "debug_right")),
        _can("view", "view"),
        page="debug",
    ),
    Key(
        "←→",
        "change a choice",
        EVERYWHERE,
        hint=_change,
    ),
    Key("enter", "send; while a turn runs: queue", WRITING, hint=_enter, stays=True),
    Key(
        "s",
        "stop the call or the sub-agent",
        WORK,
        (("s", "work_stop"),),
        _can("stop", "stop"),
        page="work",
    ),
    Key(
        "w",
        "stop what the call waits for",
        WORK,
        (("w", "work_stop_holder"),),
        _can("stop_holder", "stop what it waits for"),
        page="work",
    ),
    Key(
        "b",
        "let the call run in the background",
        WORK,
        (("b", "work_background"),),
        _can("background", "to background"),
        page="work",
    ),
    Key(
        "p",
        "pause or resume the drive",
        WORK,
        (("p", "work_pause"),),
        _pause,
        page="work",
    ),
    Key(
        "e",
        "edit the drive or the note",
        WORK,
        (("e", "work_edit"),),
        _can("edit", "edit"),
        page="work",
    ),
    Key(
        "o",
        "open the creature's conversation",
        WORK,
        (("o", "work_chat"),),
        _can("chat", "its chat"),
        page="work",
    ),
    Key(
        "n",
        "a new drive",
        WORK,
        (("n", "work_new_goal"),),
        _can("new_goal", "new drive"),
        page="work",
    ),
    Key(
        "↑ ↓",
        "the entry above, below; it is shown beside the list",
        WORK,
        (("up", "work_up"), ("down", "work_down")),
        page="work",
    ),
    Key(
        "w",
        "another creature's records",
        DEBUG,
        (("w", "debug_whose"),),
        _can("whose", "whose"),
        page="debug",
    ),
    Key(
        "/",
        "find in what is listed",
        DEBUG,
        (("/", "debug_find"),),
        _can("find", "find"),
        page="debug",
    ),
    Key(
        "↑ ↓",
        "the record above, below; on the newest one, new records are followed",
        DEBUG,
        (("up", "debug_up"), ("down", "debug_down")),
        page="debug",
    ),
    Key(
        "space",
        "switch on, off",
        SETTINGS,
        (("space", "settings_switch"),),
        _can("switch", "on / off"),
        page="settings",
    ),
    Key(
        "w",
        "another creature's settings",
        SETTINGS,
        (("w", "settings_whose"),),
        _can("whose", "whose"),
        page="settings",
    ),
    Key(
        "/",
        "find a setting",
        SETTINGS,
        (("/", "settings_find"),),
        _can("find", "find"),
        page="settings",
    ),
    Key(
        "tab",
        "between the list and the rows beside it",
        SETTINGS,
        (("tab", "settings_tab"),),
        page="settings",
    ),
    Key(
        "↑ ↓ ← →",
        "pick (pgup, pgdn: ten rows); change a choice at once",
        SETTINGS,
        (
            ("up", "settings_up"),
            ("down", "settings_down"),
            ("pageup", "settings_pageup"),
            ("pagedown", "settings_pagedown"),
            ("left", "settings_left"),
            ("right", "settings_right"),
        ),
        page="settings",
    ),
    Key(
        "ctrl+s",
        "send now, ahead of the running turn (ctrl+enter); in an empty input the last queued message",
        WRITING,
        hint=_when(
            "send now",
            lambda s: bool(s.working) and (_drafting(s) or (s.empty and s.queued > 0)),
        ),
    ),
    Key(
        "shift+enter",
        "new line (alt+enter, or \\ then enter)",
        WRITING,
        hint=_when("new line", _drafting),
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
        "cancel the last queued message; one that was not sent goes back into the input",
        WRITING,
        (("ctrl+x", "unqueue"),),
        _when("cancel the queued one", lambda s: s.typing and s.queued > 0),
    ),
    Key("/", "commands (in an empty input)", WRITING, hint=_when("commands", _empty)),
    Key(
        "@",
        "name a file (the creature is told where it is) or a creature",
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
        "from the input: sub-agents, jobs, approvals (inline)",
        EVERYWHERE,
        hint=_when("what is running", lambda s: _empty(s) and s.active > 0),
    ),
    Key(
        "ctrl+b",
        "creatures, sub-agents, jobs and approvals",
        EVERYWHERE,
        (("ctrl+b", "jobs"),),
    ),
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
        stays=True,
    ),
    Key(
        ESC_STOP,
        "stop what you see: the creature, the team of a channel, or your ! command that runs last",
        EVERYWHERE,
        hint=_stop,
        right=True,
        stays=True,
    ),
    Key(
        "ctrl+k",
        "go to anything: a creature, channel, command, model, setting",
        EVERYWHERE,
        (("ctrl+k", "palette"),),
        _when("go to…", lambda s: _empty(s) or s.paging or s.inside),
        right=True,
    ),
    Key(
        "ctrl+c",
        "clear the draft, else stop at once; twice when idle: leave",
        EVERYWHERE,
    ),
    Key(
        "alt+l",
        "end the short lesson above the input",
        EVERYWHERE,
        (("alt+l", "end_lesson"),),
        rare=True,
    ),
    Key("ctrl+d", "leave (in an empty input)", EVERYWHERE, (("ctrl+d", "leave"),)),
    Key(
        "F1",
        "these keys (? in an empty input, /keys)",
        EVERYWHERE,
        (("f1", "help"),),
        _when("keys", lambda s: s.paging or _empty(s) or s.inside),
        right=True,
    ),
    Key(
        "alt+1 … 5",
        "Chat, Graph, Work, Debug, Settings",
        FULL_SCREEN,
        tuple((f"alt+{n}", f"page_{n}") for n in range(1, 6)),
        _when("pages", lambda s: s.paging),
    ),
    Key(
        "ctrl+↑",
        "pick a message, then its keys are on the last row; enter uses its block",
        FULL_SCREEN,
    ),
    Key("ctrl+f", "find in the conversation", FULL_SCREEN),
    Key(
        "pgup pgdn",
        "scroll what is shown",
        FULL_SCREEN,
        hint=_can("scroll", "scroll"),
    ),
    Key("ctrl+home end", "top, bottom of the conversation", FULL_SCREEN),
    Key(
        "alt+r",
        "the list of chats, shown or not",
        FULL_SCREEN,
        (("alt+r", "toggle_rail"),),
    ),
    Key(
        "alt+s",
        "what runs: beside the chat from 160 columns, else Work",
        FULL_SCREEN,
        (("alt+s", "toggle_side"),),
    ),
    Key("F6", "next area", FULL_SCREEN),
    Key("alt+←→", "width of the panel with the keys", FULL_SCREEN),
    Key(
        "drag",
        "select and copy text (shift+drag: the terminal's way)",
        FULL_SCREEN,
    ),
)


def bindings() -> dict[str, str]:
    """Chord → action, bound everywhere."""
    return {c: action for key in KEYS if not key.page for c, action in key.binds}


def page_bindings(page: str) -> dict[str, str]:
    """Chord → action, bound while ``page`` has the keys."""
    return {c: action for key in KEYS if key.page == page for c, action in key.binds}


def grouped(fullscreen: bool = True) -> list[tuple[str, list[Key]]]:
    """The table by group; inline leaves the full-screen keys out."""
    groups = [g for g in GROUPS if fullscreen or g not in ON_PAGES]
    listed = sorted(KEYS, key=lambda k: k.rare)
    return [(g, [k for k in listed if k.group == g]) for g in groups]


def markdown() -> str:
    """The table as documentation."""
    lines = ["| Key | Does |", "| --- | --- |"]
    for group, keys in grouped():
        lines.append(f"| **{group}** | |")
        lines += [f"| `{k.show}` | {k.does} |" for k in keys]
    return "\n".join(lines)
