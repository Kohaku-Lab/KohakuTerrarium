"""How creatures run, what they start with, and where they work at a screen."""

from kohakuterrarium.computer import settings as computer
from kohakuterrarium.core.config.attention import EVERYONE, NAMED
from kohakuterrarium.llm.codex.image.budget import global_image_count
from kohakuterrarium.studio.identity import node_settings as node
from kohakuterrarium.studio.identity import session_summary
from kohakuterrarium.studio.identity.drive_settings.settings import settings_status
from kohakuterrarium.studio.identity.module_defaults import (
    list_defaults,
    load_defaults,
)
from kohakuterrarium.studio.manage.know.settings.entry import (
    Here,
    counted,
    on_off,
    setting,
)
from kohakuterrarium.studio.manage.know.settings.write import modules, running, system
from kohakuterrarium.terrarium.attention import settings as attention
from kohakuterrarium.terrarium.spawn import settings as spawn

LINE = 160


def _summaries(here: Here) -> str:
    chosen = session_summary.load_settings()
    model = f", model {chosen.model}" if chosen.model else ""
    return f"written by {chosen.source}, every {chosen.every_n_turns} turns{model}"


def _images(here: Here) -> str:
    return f"{global_image_count()} pictures"


def _spawn(here: Here) -> str:
    chosen = spawn.load_settings()
    if isinstance(chosen.first, str):
        return chosen.in_words
    return f"{chosen.in_words} (the last number holds for each further generation)"


def _attention(here: Here) -> str:
    rule = attention.load_settings()
    if rule.mode == EVERYONE:
        return "everybody reads a message at once"
    if rule.mode == NAMED:
        return "only who is named reads a message at once, the others with another turn"
    return (
        "those a message is for read it at once, the others after "
        f"{rule.quiet_seconds:g} quiet seconds or {rule.messages} messages"
    )


def _process(here: Here) -> str:
    where = "a process of their own" if node.runs_separate() else "the server's process"
    by = " (chosen by the environment)" if node.process_from_environment() else ""
    return f"creatures run in {where}{by}"


def _drives(here: Here) -> str:
    status = settings_status()
    if status["parse_error"]:
        return f"the settings file cannot be read: {status['parse_error']}"
    rows = status["registrations"]
    enabled = [row["name"] for row in rows if row.get("enabled")]
    return f"on: {counted(enabled) or 'none'}; {len(rows)} there"


def _modules(here: Here) -> str:
    plugins = [m["name"] for m in list_defaults() if m.get("enabled")]
    changed = [
        name
        for kind, entries in load_defaults(watched=True).items()
        if isinstance(entries, dict)
        for name, entry in entries.items()
        if kind != "plugin" and entry.get("options")
    ]
    return f"plugins on: {counted(plugins, 30) or 'none'}" + (
        f"; tools with options of their own: {counted(changed)}" if changed else ""
    )


def _all_modules(here: Here) -> list[str]:
    lines = []
    for module in list_defaults():
        about = " ".join(str(module.get("description") or "").split())
        is_plugin = module["type"] == "plugin"
        state = f" ({on_off(module['enabled'])})" if is_plugin else ""
        lines.append(f"{module['type']} {module['name']}{state}: {about[:LINE]}")
    return lines


def _computer(here: Here) -> str:
    chosen = computer.load_settings()
    browser = f"browser {on_off(chosen.browser)}"
    if not chosen.places:
        return f"{browser}; no place chosen, so no creature has a screen"
    return (
        f"{browser}; {', '.join(chosen.places)}; new desktops: network {on_off(chosen.network)}, "
        f"folder of the project {on_off(chosen.project_folder)}"
    )


async def _places(here: Here) -> list[str]:
    service = here.service
    found = await service.node_call("computer.settings", {}, node=service.node_id)
    browser = await service.node_call("browser.settings", {}, node=service.node_id)
    program = browser["program"]
    lines = [
        f"browser: {on_off(browser['open'])}, {program['status']}, "
        f"uses {program['uses'] or 'none'}, "
        f"logins to websites: {'kept' if browser['logins']['used'] else 'none'}"
    ]
    media = await service.node_call("media.settings", {}, node=service.node_id)
    lines.append(
        f"opens sounds and videos: {media['status']}, uses {media['uses'] or 'none'}"
    )
    for place in found["known"]:
        chosen = "chosen" if place["chosen"] else "not chosen"
        detail = f" ({place['detail']})" if place["detail"] else ""
        lines.append(f"{place['id']}: {chosen}, {place['status']}{detail}")
    return lines


ENTRIES = (
    setting(
        "runtime",
        "session-summary",
        "Who writes the one-line summaries of sessions, and how often.",
        _summaries,
        "sessions",
        words=("cost", "title"),
        matters_in=("cost",),
        write=running.SUMMARIES,
    ),
    setting(
        "runtime",
        "image-context",
        "How many pictures of a conversation a Codex model gets again.",
        _images,
        "settings",
        write=running.IMAGES,
    ),
    setting(
        "runtime",
        "spawn",
        "How many living creatures may be below one that a creature started. One the user "
        "adds has no limit.",
        _spawn,
        "terrariums",
        words=("team", "limit"),
        write=running.SPAWN,
    ),
    setting(
        "runtime",
        "attention",
        "Which creatures read a channel message at once, and when the others do.",
        _attention,
        "terrariums",
        words=("channel", "team", "turns", "cost"),
        matters_in=("cost",),
        write=running.ATTENTION,
    ),
    setting(
        "runtime",
        "node",
        "Whether creatures run in a process of their own.",
        _process,
        "serving",
        words=("crash", "restart", "process", "stuck"),
        cards=("restart-creatures",),
        write=system.NODE,
    ),
    setting(
        "runtime",
        "drives",
        "What keeps a creature at a task over many turns, until its goal is reached.",
        _drives,
        "goal",
        more=system.drive_lines,
        words=("goal", "drive"),
        write=system.DRIVES,
    ),
    setting(
        "modules",
        "modules",
        "Tools and plugins, and their options, for every new session.",
        _modules,
        "plugins",
        more=_all_modules,
        words=("tool off", "plugin", "budget", "search"),
        write=modules.MODULES,
        part=modules.options_of,
    ),
    setting(
        "computer",
        "computer-places",
        "Whether creatures have a browser, where they work with mouse and keyboard at a "
        "screen of their own, what a new desktop reaches, and what opens the sounds and "
        "videos they are given.",
        _computer,
        "computer-use",
        more=_places,
        words=(
            "browser",
            "chromium",
            "website",
            "desktop",
            "mouse",
            "docker",
            "wsl",
            "second seat",
            "mac programs",
            "accessibility",
            "screen recording",
            "computer use",
            "sound",
            "audio",
            "video",
            "ffmpeg",
            "converter",
        ),
        cards=(
            "computer-browser",
            "computer-new",
            "computer-desks",
            "computer-media",
        ),
        write=system.COMPUTER,
    ),
)

__all__ = ["ENTRIES"]
