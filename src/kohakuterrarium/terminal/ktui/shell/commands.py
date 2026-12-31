"""Slash commands in ktui: the shell's own (``LOCAL_COMMANDS``; ``args``: what follows its
name, ``<needed>`` or ``[optional]``) and the focused creature's registry, listed in the palette
and run for the focused creature."""

import asyncio
from typing import Any

from kohakutui.ui import Confirm, Picker

from kohakuterrarium.builtins.command_words.turn_error import said_reason
from kohakuterrarium.modules.user_command.base import parse_slash_command
from kohakuterrarium.modules.user_command.offered import offered_to
from kohakuterrarium.session.command_answers import keep_answer, told_by_events
from kohakuterrarium.terminal.ktui.around.at import choose_place
from kohakuterrarium.terminal.ktui.around.looks import change_look
from kohakuterrarium.terminal.ktui.around.machines import show_machines
from kohakuterrarium.terminal.ktui.around.space import show_space
from kohakuterrarium.terminal.ktui.around.usage import show_usage
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.given import give
from kohakuterrarium.terminal.ktui.keys.stack import DETAIL, MAIN, Place
from kohakuterrarium.terminal.ktui.models.items import model_id
from kohakuterrarium.terminal.ktui.pages.settings.sections import (
    LOOK,
    MODEL,
    PLUGINS,
)
from kohakuterrarium.terminal.ktui.palette.also import COMMANDS as ALSO
from kohakuterrarium.terminal.ktui.remote.servers import (
    forget,
    someone_works,
    stop_session,
)
from kohakuterrarium.terminal.ktui.room.finding import find_in_channel
from kohakuterrarium.terminal.ktui.standing import has_left_out
from kohakuterrarium.terminal.ktui.stickers import send_sticker
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.terminal.launch.commands import _engine_command_context
from kohakuterrarium.utils.deferred import deferred

become_two = deferred("kohakuterrarium.terminal.ktui.pages.graph.budding:become_two")
manage_sessions = deferred("kohakuterrarium.terminal.ktui.around.saved:manage_sessions")
manage_deleted = deferred("kohakuterrarium.terminal.ktui.around.saved:manage_deleted")

# the ones most used, which a bare ``/`` lists first
FIRST = (
    "new", "resume", "model", "attach", "config", "copy", "compact", "rename", "export",
    "help", "keys", "exit",
)  # fmt: skip
LOCAL_COMMANDS = [
    {
        "name": "agents",
        "desc": "creatures, sub-agents, jobs and approvals (↓ from the input)",
    },
    {"name": "focus", "args": "<name>", "desc": "show another creature"},
    {
        "name": "config",
        "desc": "settings: display, models, creatures, providers, MCP, KT itself",
    },
    {"name": "theme", "desc": "colour theme (remembered)"},
    {"name": "renderer", "desc": "inline · hybrid · fullscreen (remembered)"},
    {"name": "logs", "desc": "the newest log lines, warnings and stray output"},
    {
        "name": "attach",
        "args": "<path>",
        "desc": "attach a file to the next message",
    },
    {"name": "sticker", "args": "[words]", "desc": "send a sticker"},
    {"name": "copy", "desc": "copy the last reply to the clipboard"},
    {"name": "keys", "desc": "every key (also ? or F1)"},
    {
        "name": "new",
        "desc": "start another creature or a team in a session of its own (this one is saved)",
    },
    {"name": "resume", "desc": "continue another saved session (this one is saved)"},
    {
        "name": "sessions",
        "desc": "the saved sessions: rename, pin, archive or delete one",
    },
    {"name": "deleted", "desc": "the sessions deleted lately: bring one back"},
    {"name": "older", "args": "[all]", "desc": "load the older turns not shown"},
    {"name": "find", "desc": "a message of this channel, or what was decided in it"},
    {"name": "now", "desc": "have those read this channel now who would later"},
    {
        "name": "lesson",
        "args": "[work|graph|palette]",
        "desc": "how the Work page, the Graph page or ctrl+k works, by doing it",
    },
    {"name": "setup", "desc": "add a provider: what was found, and every other way"},
    {"name": "login", "desc": "sign in to a provider: /login <provider>"},
    {
        "name": "invite",
        "desc": "connect Claude Code, Codex, agy …: in this team, in this session, or managing KT; who is here",
    },
    {
        "name": "gems",
        "desc": "your assistants, which also look in by themselves: talk, diary, chat apps",
    },
    {
        "name": "pearls",
        "desc": "pages, documents, code and pictures your creatures made",
    },
    {
        "name": "studio",
        "desc": "your own creatures: start one, change one by talking, raise a new one",
    },
    {
        "name": "usage",
        "desc": "what all sessions used and cost, and what is left of subscriptions",
    },
    {
        "name": "space",
        "desc": "what saved sessions take on the disk, and which files may go",
    },
    {
        "name": "machines",
        "desc": "other computers whose creatures work with those here; add one",
    },
    {
        "name": "at",
        "args": "[place]",
        "desc": "where its tools work: this computer, a server or a container",
    },
    {"name": "look", "desc": "another picture for this creature"},
    {
        "name": "parts",
        "desc": "what was left out of this session from elsewhere, and use it",
    },
    {"name": "rename", "args": "<title>", "desc": "title this session"},
    {
        "name": "export",
        "desc": "write the conversation to a file · [md|html|jsonl] [path]",
    },
    {
        "name": "give",
        "args": "[name]",
        "desc": "attached to a server: give another account a copy of this session",
    },
    {
        "name": "logout",
        "desc": "attached to a server: forget the sign-in to it kept on this computer",
    },
    {"name": "exit", "desc": "leave (attached to a server: the session keeps running)"},
    {
        "name": "stop",
        "desc": "attached to a server: stop the session there, then leave",
    },
]

# commands that, without an argument, open the Settings page in full screen, and where
SECTION_OF = {
    "config": "",
    "settings": "",
    "model": MODEL,
    "llm": MODEL,
    "plugin": PLUGINS,
    "plugins": PLUGINS,
    "theme": LOOK,
    "renderer": LOOK,
    "mode": LOOK,
}

# in full screen the name of a page opens it, unless the creature has such a command
PAGES = frozenset({"graph", "work", "debug"})


def registry_of(entry: Any) -> dict:
    """The creature's user commands (name → command)."""
    lister = getattr(entry.agent, "list_user_commands", None)
    registry = lister() if callable(lister) else None
    return dict(registry or getattr(entry.agent.input, "_user_commands", {}) or {})


def command_list(
    entry: Any, remote: bool = False, alone: bool = False, channel: bool = False
) -> list[dict[str, str]]:
    """The most used commands, then the rest of ktui's, then the creature's; ``also`` has the
    other names of each. ``/stop``, ``/give`` and ``/logout`` are ktui's only for a session in a server
    (``remote``), one of the creature's that is also called like one of ktui's is not listed
    again, ``/focus`` is for more than one creature (not ``alone``), ``/find`` and
    ``/now`` for a ``channel`` on screen, and ``/parts`` for a session that something was left out of.
    """
    left_out = {"focus"} if alone else set()
    if not channel:
        left_out |= {"find", "now"}
    if not has_left_out(entry.agent):
        left_out.add("parts")
    if not remote:
        left_out |= {"stop", "give", "logout"}
    listed = [
        {key: text if key == "name" else say(text) for key, text in c.items()}
        for c in LOCAL_COMMANDS
        if c["name"] not in left_out
    ]
    known = {c["name"] for c in listed}
    registry = offered_to(entry.agent, registry_of(entry))
    for name, cmd in sorted(registry.items()):
        if known.isdisjoint((name, *(getattr(cmd, "aliases", None) or ()))):
            listed.append(
                {
                    "name": name,
                    "desc": one_line(say(getattr(cmd, "description", "")), 60),
                }
            )
    for command in listed:
        name = command["name"]
        aliases = getattr(registry.get(name), "aliases", None) or ()
        command["also"] = " ".join((ALSO.get(name, ""), *aliases)).strip()
    place = {name: at for at, name in enumerate(FIRST)}
    return sorted(listed, key=lambda c: place.get(c["name"], len(place)))


def skill_list(entry: Any) -> list[dict[str, str]]:
    """The skills and commands of the creature that a user calls with ``/name``."""
    registry = getattr(entry.agent, "skills", None)
    if registry is None:
        return []
    taken = {c["name"].lower() for c in command_list(entry)}
    return [
        {"name": skill.name, "desc": one_line(skill.description, 60)}
        for skill in registry.list_enabled()
        if skill.user_invocable and skill.name.lower() not in taken
    ]


def help_text(entry: Any, remote: bool = False) -> str:
    """``/help``: every command, and where the keys are listed."""
    lines = [
        f"- `/{c['name']}{' ' + c['args'] if c.get('args') else ''}` {c['desc']}"
        for c in command_list(entry, remote)
    ]
    return "\n".join([*lines, "", say("F1 lists every key.")])


def opens_page(shell: Any, name: str) -> bool:
    if name not in PAGES or shell.mode != "fullscreen":
        return False
    entry = shell.focused
    return name not in registry_of(entry) and all(
        s["name"].lower() != name for s in skill_list(entry)
    )


async def stop_remote(shell: Any) -> None:
    """``/stop`` attached to a server: the session stops there (it stays saved), then ktui
    leaves; ``/exit`` would leave it running."""
    session = shell.engine.session
    if await someone_works(session.base_url, session.session_id):
        sure = await shell.dialog(
            Confirm(
                question=say(
                    "A creature is still working. Stop {session_id} in the server, then leave?",
                    session_id=session.session_id,
                )
            )
        )
        if not sure:
            return
    error, later = await stop_session(session.base_url, session.session_id)
    if error:
        shell.app.notify(say("not stopped: {why}", why=error), "error")
        return
    shell.stopped = later or say(
        "{session_id} is stopped; it stays saved.", session_id=session.session_id
    )
    shell.exit()


async def forget_server(shell: Any) -> None:
    """``/logout`` attached to a server: this computer asks for the sign-in the next time."""
    url = shell.engine.session.base_url
    known = await asyncio.to_thread(forget, url)
    said = (
        say("the sign-in to {url} is forgotten here", url=url)
        if known
        else say("no sign-in to {url} is kept here", url=url)
    )
    shell.app.notify(said, "success" if known else "info")


async def run_command(shell: Any, text: str, echo: bool = True) -> None:
    """Runs a slash command for ``shell``'s focused creature and shows its result
    (``echo``: the command is shown as typed; a follow-up from a picker is not)."""
    entry = shell.focused
    view = entry.view
    name, args = parse_slash_command(text)
    if name == "older" and shell.chrome.channel is not None:
        await shell.chrome.channel.load_older()
        return
    if name == "find" and shell.chrome.channel is not None:
        await find_in_channel(shell)
        return
    if name == "now" and shell.chrome.channel is not None:
        await shell.chrome.rooms.read_now(shell.chrome.channel.name)
        return
    section = SECTION_OF.get(name)
    if section is not None and not args.strip() and shell.mode == "fullscreen":
        area = DETAIL if section else MAIN
        shell.chrome.go(Place(page="settings", area=area, item=section))
        return
    if opens_page(shell, name):
        shell.chrome.go(Place(page=name))
        return
    # A skill comes back as a message of its own, which shows the line.
    if echo and name.lower() not in {s["name"].lower() for s in skill_list(entry)}:
        view.aside("user_message", text, None)
    remote = getattr(shell.engine, "keeps_running", False)
    match name:
        case "exit" | "quit" | "q":
            shell.exit()
            return
        case "stop" if remote:
            await stop_remote(shell)
            return
        case "give" if remote:
            await give(shell, args.strip())
            return
        case "logout" if remote:
            await forget_server(shell)
            return
        case "theme":
            await shell.settings.choose_theme(args.strip())
            return
        case "model" if not args.strip():
            await shell.settings.pick_model(entry)
            return
        case "renderer" | "mode":
            shell.settings.set_renderer(args.strip())
            return
        case "agents":
            await shell.board.open()
            return
        case "logs":
            await shell.chrome.show_logs()
            return
        case "attach":
            shell.composing.attach(args)
            return
        case "sticker":
            await send_sticker(shell, args.strip())
            return
        case "help" | "h" | "?":
            shown = help_text(entry, remote)
            view.aside("markdown_notice", "/help", shown, False)
            return
        case "keys":
            shell.spawn(shell.show_help())
            return
        case "new":
            await shell.starting.choose()
            return
        case "resume" if not args.strip():
            await shell.sessions.resume()
            return
        case "setup":
            await shell.setup.open()
            return
        case "lesson":
            await shell.teaching.open(args.strip())
            return
        case "login":
            provider = args.strip()
            if provider:
                await shell.sign_in.provider(provider)
            else:
                await shell.sign_in.choose()
            return
        case "invite":
            await shell.guests.open()
            return
        case "gems" | "gem":
            await shell.gems.open(args.strip())
            return
        case "pearls":
            await shell.pearls.open(args.strip())
            return
        case "studio":
            await shell.made.open()
            return
        case "usage":
            await show_usage(shell, args.strip())
            return
        case "look":
            await change_look(shell)
            return
        case "bud" if not args.strip():
            await become_two(shell, entry.creature.creature_id)
            return
        case "space":
            await show_space(shell)
            return
        case "sessions":
            await manage_sessions(shell)
            return
        case "deleted":
            await manage_deleted(shell)
            return
        case "at":
            await choose_place(shell, args.strip())
            return
        case "machines":
            await show_machines(shell)
            return
        case "older":
            await shell.messages.load_older(entry, everything=args.strip() == "all")
            return
        case "parts":
            await shell.standing.open()
            return
        case "rename":
            await shell.sessions.rename(args)
            return
        case "export":
            await shell.sessions.export(args.strip())
            return
        case "copy":
            replies = [m for m in view.messages.values() if m.kind == "assistant"]
            if replies:
                shell.app.copy(replies[-1].text)
            else:
                shell.app.notify(say("no reply to copy yet"), "info")
            return
        case "config" | "settings":
            await shell.settings.open()
            return
        case "focus":
            match = shell._by_name(args.strip())
            if match is None:
                shell.app.notify(
                    say("no creature named {name}", name=args.strip()), "error"
                )
            else:
                shell.focus(match.creature.creature_id)
            return

    registry = registry_of(entry)
    aliases = {
        a: n for n, c in registry.items() for a in getattr(c, "aliases", None) or []
    }
    cmd = registry.get(aliases.get(name, name))
    if cmd is not None and getattr(cmd, "needs_engine", False):
        ctx = _engine_command_context(
            entry.agent, shell.engine, entry.creature.creature_id, registry
        )
        result = await cmd.execute(args or "", ctx)
    elif remote and echo:
        result = await entry.agent.type_command(text)
    else:
        result = await entry.agent._try_slash_command_text(text)
    if result is not None and echo and not remote:
        keep_answer(entry.agent, text, result)

    data = getattr(result, "data", None) if result is not None else None
    if isinstance(data, dict) and await _command_data(shell, data):
        pass
    elif result is None:
        view.aside("error", say("unknown command: /{name}", name=name))
    elif getattr(result, "error", None):
        if view.takes_answer(getattr(result, "answer_id", "")):
            view.aside("error", said_reason(str(result.error)))
    elif told_by_events(result):
        pass
    elif result.output and result.consumed:
        if name == "more":
            view.more = False
        if name in ("branch", "br") and args.strip():
            shell.messages.branch_selected(entry)
        if view.takes_answer(getattr(result, "answer_id", "")):
            view.aside("markdown_notice", f"/{name}", str(result.output), False)
    elif result.output:
        shell.send(entry, str(result.output), typed=text)
    view.usage.model = model_id(entry.agent) or view.usage.model
    shell.refresh()


async def _command_data(shell: Any, data: dict) -> bool:
    """A command's structured result drawn natively, as kt-tui does: ``select`` as a picker
    and ``confirm`` as a question, the choice running the command's follow-up action;
    ``notify`` as a notice. False for kinds shown as the command's text."""
    action = str(data.get("action", "") or "")
    match data.get("type"):
        case "select" if data.get("options"):
            current = str(data.get("current", "") or "")
            items = [
                {
                    "label": str(o.get("label", o.get("value", ""))),
                    "value": str(o.get("value", "")),
                    "detail": " · ".join(
                        str(p) for p in (o.get("status"), o.get("description")) if p
                    )
                    or None,
                    "current": bool(current) and str(o.get("value", "")) == current,
                }
                for o in data["options"]
            ]
            spec = Picker(
                items=items,
                title=str(data.get("title", "Select")),
                placeholder=say("type to filter"),
                max_visible=10,
            )
            picked = await shell.panel(spec)
            value = picked.get("value") if isinstance(picked, dict) else picked
            if value and action:
                await run_command(shell, f"/{action} {value}", echo=False)
            return True
        case "confirm":
            message = str(data.get("message", "Confirm?"))
            if await shell.panel(Confirm(question=message)) and action:
                args = str(data.get("action_args", "") or "")
                await run_command(shell, f"/{action} {args}".rstrip(), echo=False)
            return True
        case "notify":
            level = str(data.get("level", "info"))
            shell.app.notify(one_line(str(data.get("message", "")), 120), level)
            return True
    return False


__all__ = ["LOCAL_COMMANDS", "command_list", "registry_of", "run_command"]
