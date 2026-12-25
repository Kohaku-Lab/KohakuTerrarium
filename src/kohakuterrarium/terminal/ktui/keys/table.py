"""Every key ktui knows: what it is written as, what it does, what it is bound to, and when the
key line shows it. The commands KohakuTUI gets, and with them the key line, are made of it
(``commands``), and so are the key help and the README's table.

A condition is over what ``KeyState.holds`` names and KohakuTUI's own ``dialog`` and
``fullscreen``.
"""

import re
from dataclasses import dataclass, field

from kohakutui import Command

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

# bound only while the palette is open: they would take these keys from the input box
PICKING = {
    "up": "pick_up",
    "down": "pick_down",
    "pageup": "pick_pageup",
    "pagedown": "pick_pagedown",
    "tab": "pick_tab",
    "enter": "pick_enter",
}
# also before an open dialog takes the key
ALWAYS = "dialog or not dialog"
# hints whose word depends on more than a condition (``_word``)
ANSWERS, ENTERS = "<answers>", "<enters>"


def _in_block(key: str) -> dict[str, str]:
    return {f"in_{kind}": keys[key] for kind, keys in BLOCK.items() if key in keys}


ENTER = {
    **_in_block("enter"),
    "picking and covered": "open",
    "picking": "run",
    "can_read": "read",
    "can_answer": "answer",
    "can_go_on": "continue",
    "can_menu": "actions",
    "can_enter": ENTERS,
    "on_graph": "open",
    "naming": "create",
    "completing": "fill in",
    "typing and editing": "send again from here",
    "typing and draft and works": "queue",
    "typing and draft": "send",
}
STEP_BACK = {
    "dialog": "close",
    "form": "cancel",
    "picking or completing": "close",
    "naming": "cancel",
    "inside": "leave",
    "opened": "back",
    "editing": "cancel the edit",
    "answering": "do not answer it",
    "draft": "clear",
}


@dataclass(frozen=True)
class Key:
    """One row of the table. ``binds`` are (chord, action) pairs ktui binds; without them the
    key is KohakuTUI's own, a control's or the shell's esc / ctrl+c. ``hint`` gives the key
    line's word for it by condition, the first that holds."""

    show: str
    does: str
    group: str
    binds: tuple[tuple[str, str], ...] = ()
    hint: dict[str, str] = field(default_factory=dict)
    # stays when the line has no room for every entry
    stays: bool = False
    # at the right end of the key line, where the way back keeps its place
    right: bool = False
    # bound only while this page has the keys
    page: str = ""
    # when else it is bound only at times
    when: str = ""
    # for something rare: at the end of its group in the list of keys
    rare: bool = False

    @property
    def bound(self) -> str:
        """The condition under which its chords are taken."""
        return self.when or (f"on_{self.page}" if self.page else ALWAYS)


# in the order the key line fills up: what fits is shown from the first on
KEYS = (
    Key(
        "alt+n",
        "when all creatures of the server do not answer: restart them",
        EVERYWHERE,
        (("alt+n", "restart_node"),),
        {"hangs": "restart the creatures", "stopped": "start again"},
        rare=True,
    ),
    Key(
        "alt+t",
        "while the service of a model does not answer: ask it now",
        EVERYWHERE,
        (("alt+t", "outage_now"),),
        {"outage": "try now"},
        rare=True,
    ),
    Key(
        "alt+x",
        "while the service of a model does not answer: stop trying",
        EVERYWHERE,
        (("alt+x", "outage_stop"),),
        {"outage": "stop trying"},
        rare=True,
    ),
    Key(
        "alt+m",
        "when a money limit ended the turn: go on with more",
        EVERYWHERE,
        (("alt+m", "allow_more"),),
        {"more": "go on with more"},
        rare=True,
    ),
    Key(
        "alt+g",
        "download what opens every kind of sound and video, where the creature runs",
        EVERYWHERE,
        (("alt+g", "get_converter"),),
        {"converter": "open sounds and videos"},
        rare=True,
    ),
    Key(
        "F2",
        "open what waits above the input",
        WAITING,
        (("f2", "answer"),),
        {"waits": ANSWERS},
    ),
    Key(
        "alt+j",
        "show the next one waiting",
        WAITING,
        (("alt+j", "next_approval"),),
        {"several_wait": "next one"},
    ),
    Key(
        "tab",
        "next area, control or field; from the input: into the newest block",
        EVERYWHERE,
        hint={
            "picking and not covered": "fill in",
            "inside": "next",
            "form and not picking": "next field",
        },
    ),
    Key(
        "s",
        "the creature sends to the channel, or no longer",
        GRAPH,
        (("s", "graph_send"),),
        {"can_send": "sends"},
        page="graph",
    ),
    Key(
        "l",
        "the creature listens to the channel, or no longer",
        GRAPH,
        (("l", "graph_listen"),),
        {"can_listen": "listens"},
        page="graph",
    ),
    Key(
        "m",
        "the creature's model",
        GRAPH,
        (("m", "graph_model"),),
        {"can_model": "model"},
        page="graph",
    ),
    Key(
        "t",
        "stop the creature, or start it again",
        GRAPH,
        (("t", "graph_switch"),),
        {"can_stop": "stop", "can_start": "start"},
        page="graph",
    ),
    Key(
        "x",
        "remove the creature or the channel whose name is selected",
        GRAPH,
        (("x", "graph_remove"),),
        {"can_remove": "remove"},
        page="graph",
    ),
    Key(
        "e",
        "change the channel, when a creature reads it, or how many it may spawn",
        GRAPH,
        (("e", "graph_change"),),
        {"can_edit": "edit", "can_limits": "limits"},
        page="graph",
    ),
    Key(
        "b",
        "whether the creature asks before it changes something",
        GRAPH,
        (("b", "graph_before"),),
        {"can_before": "before changes"},
        page="graph",
    ),
    Key(
        "a",
        "add a creature",
        GRAPH,
        (("a", "graph_add"),),
        {"can_add": "add creature"},
        page="graph",
    ),
    Key(
        "n",
        "a new channel",
        GRAPH,
        (("n", "graph_name"),),
        {"can_name": "new channel"},
        page="graph",
    ),
    Key(
        "u",
        "undo the last change to a channel or to who sends or listens",
        GRAPH,
        (("u", "graph_undo"),),
        {"can_undo": "undo"},
        page="graph",
    ),
    Key(
        "i",
        "connect Claude Code, Codex, agy …; who is here",
        GRAPH,
        (("i", "graph_invite"),),
        {"can_invite": "connect agent"},
        page="graph",
    ),
    Key(
        "p",
        "another picture for the creature",
        GRAPH,
        (("p", "graph_look"),),
        {"can_look": "picture"},
        page="graph",
    ),
    Key(
        "d",
        "let the creature become two, with the same past",
        GRAPH,
        (("d", "graph_two"),),
        {"can_two": "become two"},
        page="graph",
    ),
    Key(
        "g",
        "have the second one tell the first what it learned, and leave",
        GRAPH,
        (("g", "graph_back"),),
        {"can_back": "give back"},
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
        hint={
            **_in_block("↑↓"),
            "inside": "move",
            "picking or paging or completing": "pick",
        },
    ),
    Key(
        "←→",
        "logs, events, the system prompt, tool calls",
        DEBUG,
        (("left", "debug_left"), ("right", "debug_right"), ("tab", "debug_right")),
        {"can_view": "view"},
        page="debug",
    ),
    Key(
        "←→",
        "change a choice",
        EVERYWHERE,
        hint={**_in_block("←→"), "form or can_change": "change"},
    ),
    Key("enter", "send; while a turn runs: queue", WRITING, hint=ENTER, stays=True),
    Key(
        "s",
        "stop the call or the sub-agent",
        WORK,
        (("s", "work_stop"),),
        {"can_stop": "stop"},
        page="work",
    ),
    Key(
        "w",
        "stop what the call waits for",
        WORK,
        (("w", "work_stop_holder"),),
        {"can_stop_holder": "stop what it waits for"},
        page="work",
    ),
    Key(
        "b",
        "let the call run in the background",
        WORK,
        (("b", "work_background"),),
        {"can_background": "to background"},
        page="work",
    ),
    Key(
        "p",
        "pause or resume the drive",
        WORK,
        (("p", "work_pause"),),
        {"can_pause": "pause", "can_resume": "resume", "can_restart": "start again"},
        page="work",
    ),
    Key(
        "e",
        "edit the drive or the note",
        WORK,
        (("e", "work_edit"),),
        {"can_edit": "edit"},
        page="work",
    ),
    Key(
        "o",
        "open the creature's conversation",
        WORK,
        (("o", "work_chat"),),
        {"can_chat": "its chat"},
        page="work",
    ),
    Key(
        "n",
        "a new drive",
        WORK,
        (("n", "work_new_goal"),),
        {"can_new_goal": "new drive"},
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
        "the records of another creature, or of an agent that a plugin ran beside one",
        DEBUG,
        (("w", "debug_whose"),),
        {"can_whose": "whose"},
        page="debug",
    ),
    Key(
        "/",
        "find in what is listed",
        DEBUG,
        (("/", "debug_find"),),
        {"can_find": "find"},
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
        {"can_switch": "on / off"},
        page="settings",
    ),
    Key(
        "w",
        "another creature's settings",
        SETTINGS,
        (("w", "settings_whose"),),
        {"can_whose": "whose"},
        page="settings",
    ),
    Key(
        "/",
        "find a setting",
        SETTINGS,
        (("/", "settings_find"),),
        {"can_find": "find"},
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
        binds=(("ctrl+s", "send_queued"),),
        when="works and resting and queued",
        hint={"works and (drafting or resting and queued)": "send now"},
    ),
    Key(
        "shift+enter",
        "new line (alt+enter, or \\ then enter)",
        WRITING,
        hint={"drafting": "new line"},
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
        {"resting and chats": "switch chat"},
    ),
    Key(
        "ctrl+x",
        "cancel the last queued message; one that was not sent goes back into the input",
        WRITING,
        (("ctrl+x", "unqueue"),),
        {"typing and queued": "cancel the queued one"},
    ),
    Key("/", "commands (in an empty input)", WRITING, hint={"resting": "commands"}),
    Key(
        "@",
        "name a file (the creature is told where it is) or a creature",
        WRITING,
        hint={"resting": "files"},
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
        hint={"resting and active": "what is running"},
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
        {"resting and not fullscreen": "full screen"},
    ),
    Key("ctrl+o", "open every folded call", EVERYWHERE),
    Key(
        ESC_STEP,
        "one step back; it also clears the draft (↑ returns it)",
        EVERYWHERE,
        binds=(("esc", "escape"),),
        when="goes_back",
        hint=STEP_BACK,
        right=True,
        stays=True,
    ),
    Key(
        ESC_STOP,
        "stop what you see: the creature, the team of a channel, or your ! command that runs last",
        EVERYWHERE,
        hint={
            "typing and stops and not (opened or editing or answering or draft)": "stop"
        },
        right=True,
        stays=True,
    ),
    Key(
        "ctrl+k",
        "go to anything: a creature, channel, command, model, setting",
        EVERYWHERE,
        (("ctrl+k", "palette"),),
        {"resting or paging or inside": "go to…"},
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
        {"resting or paging or inside": "keys"},
        right=True,
    ),
    Key(
        "alt+1 … 5",
        "Chat, Graph, Work, Debug, Settings",
        FULL_SCREEN,
        tuple((f"alt+{n}", f"page_{n}") for n in range(1, 6)),
        {"paging": "pages"},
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
        hint={"can_scroll": "scroll"},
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


def _word(word: str, state: KeyState) -> str:
    match word:
        case "<enters>":
            return say(state.enters)
        case "<answers>" if state.elsewhere:
            n = state.elsewhere
            more = many(n, "{n} in another session", "{n} in other sessions")
            return f"{say('answer')} · {more}"
        case "<answers>":
            return say("answer")
    return say(word)


def commands(state: KeyState) -> list[Command]:
    """The table for KohakuTUI: one command for every action, and for every row with a hint one
    that only says its key (``said_<n>``)."""
    out = []
    for n, key in enumerate(KEYS):
        chords: dict[str, list[str]] = {}
        for chord, action in key.binds:
            chords.setdefault(action, []).append(chord)
        out += [Command(a, keys=keys, when=key.bound) for a, keys in chords.items()]
        if key.hint:
            words = {when: _word(word, state) for when, word in key.hint.items()}
            here = f"on_{key.page}" if key.page else ""
            out.append(Command(f"said_{n}", label=key.show, when=here, hint=words))
    out += [
        Command(action, keys=chord, when="choosing")
        for chord, action in PICKING.items()
    ]
    return out


def _said(test: str) -> tuple[str, ...]:
    return tuple(f"said_{n}" for n, key in enumerate(KEYS) if getattr(key, test))


# the entries of the key line at its right end, and those that go last
RIGHT, STAYS = _said("right"), _said("stays")


def _names() -> frozenset[str]:
    conditions = {"choosing", *(key.bound for key in KEYS)}
    conditions |= {when for key in KEYS for when in key.hint}
    words = set(re.findall(r"\w+", " ".join(conditions)))
    return frozenset(words - {"and", "or", "not", "dialog", "fullscreen"})


# all that conditions ask for, but what KohakuTUI knows itself
NAMES = _names()


def flags(state: KeyState) -> dict[str, bool]:
    """What is so, for KohakuTUI's ``App.flags``."""
    now = state.holds()
    return {name: name in now for name in NAMES}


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
