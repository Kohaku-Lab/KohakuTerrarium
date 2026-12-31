"""What the palette lists, read from the shell: what waits for an answer, then creatures, what
runs, channels, commands, models, plugins, settings and pages."""

from typing import TYPE_CHECKING, Any

import kohakuterrarium.terminal.ktui.frame.data as data
from kohakuterrarium.builtins.module_words import ModuleWords, together
from kohakuterrarium.terminal.ktui.asks import BACK
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.guests import guest_of
from kohakuterrarium.terminal.ktui.models.items import model_id, model_items
from kohakuterrarium.terminal.ktui.models.offers import offer_items
from kohakuterrarium.terminal.ktui.models.pictures import draws_for
from kohakuterrarium.terminal.ktui.pages.graph.picture import at_work, resting
from kohakuterrarium.terminal.ktui.pages.settings.sections import (
    BEHAVIOUR,
    KT_ITSELF,
    LOOK,
    MODELS,
    SECTIONS,
    Section,
    look_key,
)
from kohakuterrarium.terminal.ktui.palette.also import PLACES
from kohakuterrarium.terminal.ktui.palette.also import SECTIONS as SECTION_WORDS
from kohakuterrarium.terminal.ktui.palette.elsewhere import elsewhere
from kohakuterrarium.terminal.ktui.palette.entry import COMMAND, Entry
from kohakuterrarium.terminal.ktui.settings.settings import SESSION_MODEL, shown_item
from kohakuterrarium.terminal.ktui.shell.commands import (
    command_list,
    opens_page,
    skill_list,
)
from kohakuterrarium.terminal.ktui.view.signs import ASKS
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.language import system_language

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

logger = get_logger(__name__)

PAGES = (
    ("Graph", "creatures and the channels between them", "graph"),
    ("Work", "what waits for you, runs, is planned or done", "work"),
    ("Debug", "logs, events, the system prompt", "debug"),
)


def entries(shell: "KtuiShell") -> list[Entry]:
    """Everything, in the order shown while no words are typed."""
    out: list[Entry] = []
    for source in (
        waiting,
        creatures,
        before,
        running,
        left,
        stopping,
        channels,
        adding,
        commands,
        asks,
        models,
        plugins,
        settings,
        draws,
        pages,
        on_the_page,
        offers,
    ):
        try:
            out += source(shell)
        except Exception as exc:
            logger.warning(
                "palette source failed", source=source.__name__, error=str(exc)
            )
    return out


def waiting(shell: "KtuiShell") -> list[Entry]:
    """Approvals and questions, the oldest first."""
    return [
        Entry(
            name=p.title,
            about=one_line(p.body, 120),
            kind=(
                say("needs you · {name}", name=p.view.name)
                if p.view.name
                else say("needs you")
            ),
            action=f"waiting:{p.id}",
            icon=ASKS,
            tone="attention",
        )
        for p in shell.interactions.items
    ]


def creatures(shell: "KtuiShell") -> list[Entry]:
    """The other conversations (the one on screen is where the user already is)."""
    out = []
    for cid, entry in data.creatures(shell):
        if cid == shell.focus_id and shell.chrome.channel is None:
            continue
        busy = shell.is_busy(entry)
        new = entry.view.unread
        unread = f" · {say('{n} new', n=new)}" if new else ""
        what = shell.models.called(entry.view.usage.model) or "?"
        if guest_of(entry.creature) is not None:
            busy, what = False, say("outside KT")
        icon, _, state = resting(entry)
        if busy:
            icon, state = at_work(entry, say("working"))
        out.append(
            Entry(
                name=entry.view.name,
                about=f"{state}{unread} · {what}",
                kind=say("creature"),
                action=f"creature:{cid}",
                icon=icon,
            )
        )
    return out


def left(shell: "KtuiShell") -> list[Entry]:
    """The conversations of the creatures that are not in the session any more."""
    return [
        Entry(
            name=name,
            about=say("read what it said"),
            kind=say("left"),
            action=f"left:{name}",
            icon="◯",
        )
        for name in shell.gone.names()
    ]


def before(shell: "KtuiShell") -> list[Entry]:
    """The session of the server that ktui showed before this one."""
    there = shell.came_from
    if there is None:
        return []
    return [
        Entry(
            name=say("Back to {name}", name=there.called),
            about=say("the session you came from"),
            kind=say("session"),
            action=f"session:{there.session_id}",
            icon="‹",
            words="back return previous other",
        )
    ]


def running(shell: "KtuiShell") -> list[Entry]:
    """Tool calls and sub-agents at work."""
    items = [*data.jobs(shell), *data.running_traces(shell)]
    return [
        Entry(
            name=str(item["label"]),
            about=str(item.get("detail") or ""),
            kind=say("running"),
            action=str(item["value"]),
            icon=str(item.get("icon") or "⚙"),
        )
        for item in items
    ]


def stopping(shell: "KtuiShell") -> list[Entry]:
    """Beside a channel: the turn of one creature that works."""
    if shell.chrome.channel is None:
        return []
    return [
        Entry(
            name=say("Stop {name}", name=entry.view.name),
            kind=say("working"),
            action=f"stop:{cid}",
            icon="■",
            words="stop",
        )
        for cid, entry in shell.entries.items()
        if guest_of(entry.creature) is None and shell.is_busy(entry)
    ]


def channels(shell: "KtuiShell") -> list[Entry]:
    shown = shell.chrome.channel
    graph = data.graph_of(shell)
    return [
        Entry(
            name=f"#{name}",
            about=one_line(graph.channels[name].description or "", 120),
            kind=say("channel"),
            action=f"channel:{name}",
        )
        for name in data.channels(shell)
        if shown is None or shown.name != name
    ]


def adding(shell: "KtuiShell") -> list[Entry]:
    """What the graph on screen can get; a channel is named on the Graph page."""
    offered = [("Add a creature", "creature")]
    if shell.mode == "fullscreen":
        offered.append(("Add a channel", "channel"))
    away = Entry(say("Remove a creature"), kind=say("creature"), action="remove:")
    gone = [away] if len(shell.entries) > 1 else []
    return [
        Entry(name=say(name), about="", kind=say(kind), action=f"add:{kind}", icon="+")
        for name, kind in offered
    ] + [
        Entry(
            name=say("Start a creature or a team"),
            kind=say("new session"),
            action="start:",
            icon="+",
        ),
        *gone,
    ]


def commands(shell: "KtuiShell") -> list[Entry]:
    remote = getattr(shell.engine, "keeps_running", False)
    return [
        Entry(
            name=f"/{c['name']}",
            about=f"{c['args']} · {c['desc']}" if c.get("args") else c["desc"],
            kind=COMMAND,
            action=f"{'fill' if c.get('args', '').startswith('<') else COMMAND}:{c['name']}",
            words=c["also"],
        )
        for c in command_list(
            shell.focused,
            remote,
            alone=not shell.multi,
            channel=shell.chrome.channel is not None,
        )
    ] + [
        Entry(
            name=f"/{c['name']}",
            about=c["desc"],
            kind=COMMAND,
            action=f"fill:{c['name']}",
        )
        for c in skill_list(shell.focused)
    ]


def typed_commands(shell: "KtuiShell") -> list[Entry]:
    """What a ``/`` in the input box finds: the commands, and the pages by their names."""
    return commands(shell) + [
        Entry(
            name=f"/{page}",
            about=say(about),
            kind=COMMAND,
            action=f"{COMMAND}:{page}",
            words=f"{name} {say(name)}",
        )
        for name, about, page in PAGES
        if opens_page(shell, page)
    ]


def asks(shell: "KtuiShell") -> list[Entry]:
    """Whether the creature on screen asks before it changes something."""
    entry = shell.focused
    now = shell.asks.words(entry)
    if not now:
        return []
    name = say("Before {name} changes something", name=entry.view.name)
    cid = entry.creature.creature_id
    back = [
        Entry(
            name=one["label"],
            about=one["detail"],
            kind=say("settings"),
            action=f"asks:{cid}/{BACK}",
            icon="?",
            words="ask as before again undo approve permission",
        )
        for one in shell.asks.choices(entry)
        if one["value"] == BACK
    ]
    return back + [
        Entry(
            name=name,
            about=now,
            kind=say("creature"),
            action=f"asks:{cid}",
            icon="?",
            words=f"{say('Ask me first')} {say('Go ahead')} ask approve allow permission",
        )
    ]


def draws(shell: "KtuiShell") -> list[Entry]:
    """Which model draws for the creature on screen."""
    entry = shell.focused
    now = shell.draws.words(entry)
    if not now:
        return []
    return [
        Entry(
            name=draws_for(entry.view.name),
            about=now,
            kind=say("creature"),
            action=f"draws:{entry.creature.creature_id}",
            words=f"{say('Model for pictures')} {say('Model for images')} pictures images draw image_gen model",
        )
    ]


def models(shell: "KtuiShell") -> list[Entry]:
    """Every model the creature on screen can use; the kind says whose model it changes."""
    entry = shell.focused
    presets = shell.models.listed(entry).presets
    return [
        _model(
            item,
            say("model for {name}", name=entry.view.name),
            f"model:{item['value']}",
        )
        for item in model_items(presets, model_id(entry.agent))
        if item["available"]
    ]


def offers(shell: "KtuiShell") -> list[Entry]:
    """What the providers list besides the models above: those without a preset, and those
    whose preset is behind the provider's facts."""
    entry = shell.focused
    now, kind = model_id(entry.agent), say("model for {name}", name=entry.view.name)
    out = []
    for got in shell.models.listed(entry).lists.values():
        new = [
            row
            for row in got.rows or []
            if row.get("latest_preset") or not row.get("has_preset")
        ]
        items = offer_items(got.name, new, now)
        out += [_model(item, kind, item["value"]) for item in items]
    return out


def _model(item: dict[str, Any], kind: str, action: str) -> Entry:
    about = " · ".join(p for p in (item["group"], item["detail"]) if p)
    if item["current"]:
        about = say("in use · {about}", about=about)
    return Entry(
        name=item["label"],
        about=about,
        kind=kind,
        action=action,
        icon="●" if item["current"] else "◯",
    )


def plugins(shell: "KtuiShell") -> list[Entry]:
    """The plugins of the creature on screen (none until they are read)."""
    modules = shell.chrome.pages.settings.modules
    out = []
    loaded = modules.loaded.get(shell.focused.creature.creature_id, [])
    for entry in together(m for m in loaded if m["type"] == "plugin"):
        module, words = entry[0], ModuleWords(entry[0], system_language())
        on = any(m.get("enabled") for m in entry)
        about = one_line(words.group_about if words.group else words.about, 120)
        action = f"plugin:{module['name']}"
        out.append(
            Entry(
                name=words.group or str(module["name"]),
                about=" · ".join(p for p in (say("on" if on else "off"), about) if p),
                kind=say("plugin"),
                action=f"plugins:{module['group']}" if words.group else action,
                icon="✓" if on else "◯",
            )
        )
    return out


def settings(shell: "KtuiShell") -> list[Entry]:
    """The sections of the Settings page and what they set; inline, those ``/config`` lists,
    where the model of the creature is one of the settings."""
    full, name = shell.mode == "fullscreen", shell.focused.view.name
    sections = [
        Entry(
            name=_named(s, name),
            about=say(s.about),
            kind=say("settings"),
            words=f"{s.title} {s.words} {SECTION_WORDS.get(s.id, '')}",
            action=f"settings:{s.id if full else s.listed}",
            icon="≡",
        )
        for s in SECTIONS
        if full or (s.listed and not s.whose)
    ]
    rows = []
    for s in SECTIONS:
        if s.id not in (MODELS, BEHAVIOUR, LOOK, KT_ITSELF):
            continue
        for item in shell.settings.items_of(s.listed):
            at = item["value"]
            if at.startswith("around:") or (full and at == SESSION_MODEL):
                # listed as a command, or as a section
                continue
            if full and s.id == LOOK:
                at = look_key(at.partition(":")[2])
            rows.append(
                Entry(
                    name=item["label"],
                    about=shown_item(item)["detail"] or "",
                    kind=say("settings"),
                    action=f"settings:{s.id if full else s.listed}/{at}",
                    icon="≡",
                    words=item.get("words", ""),
                )
            )
    return sections + rows


def _named(section: Section, creature: str) -> str:
    """What a section is called among everything else there is."""
    title = say(section.alone or section.title)
    if section.whose:
        return say("{setting} for {name}", setting=title, name=creature)
    return title


def pages(shell: "KtuiShell") -> list[Entry]:
    """The pages, for terminals that keep alt+number (they are full screen only)."""
    if shell.mode != "fullscreen":
        return []
    return [
        Entry(
            name=say(name),
            about=say(about),
            kind=say("page"),
            action=f"page:{page}",
            icon="▤",
            words=f"{name} {PLACES['waiting'] if page == 'work' else ''}",
        )
        for name, about, page in PAGES
        if page != shell.chrome.page
    ]


def on_the_page(shell: "KtuiShell") -> list[Entry]:
    """What a terminal does not have."""
    return elsewhere()
