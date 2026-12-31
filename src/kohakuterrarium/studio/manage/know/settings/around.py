"""What a person sets in other places than the settings page."""

from collections import Counter
from contextlib import suppress
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.packages.installed.newer import newer_packages
from kohakuterrarium.packages.marketplace.marketplace import list_sources
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.studio.chat.record import ChatRecord
from kohakuterrarium.studio.gems.record.folder import GemFolder
from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems
from kohakuterrarium.studio.manage.catalog import saved_sessions
from kohakuterrarium.studio.manage.know.settings.entry import (
    ACCESS,
    NOTHING,
    NOT_KNOWN,
    Entry,
    Here,
    counted,
    is_set,
)
from kohakuterrarium.studio.manage.know.settings.write import brought, creatures
from kohakuterrarium.studio.manage.know.usage import in_short
from kohakuterrarium.studio.symbionts.record import SymbiontFolder
from kohakuterrarium.studio.symbionts.saved import saved_symbionts, symbionts_folder

LINE = 200
SESSIONS = (
    f"{NOTHING} kt_change renames, stops, ends, archives (`hide`) or moves a session; deleting one, and "
    "bringing it back, is done on the page."
)
KINDS = {
    "creatures": "creatures",
    "terrariums": "teams",
    "tools": "tools",
    "plugins": "plugins",
    "skills": "skills",
    "llm_presets": "models",
    "llm_backends": "providers",
    "chat_apps": "chat apps",
    "voice_services": "services for speech",
}


def _packages(here: Here) -> str:
    return counted([row["name"] for row in list_packages()]) or "none"


def _what_packages_bring(here: Here) -> list[str]:
    lines, packages = [], list_packages()
    newer = newer_packages(packages)
    for row in packages:
        about = " ".join(str(row["description"] or "").split())[:LINE]
        ahead = newer.get(row["name"])
        out = f" ({ahead.version or 'a newer state'} is out)" if ahead else ""
        lines.append(f"{row['name']} {row['version']}{out}: {about}")
        for kind, word in KINDS.items():
            names = [_name(one) for one in row.get(kind) or ()]
            if names:
                lines.append(f"  {word}: {counted(names, 20)}")
    return lines


def _name(one: Any) -> str:
    return str(one.get("name") if isinstance(one, dict) else one)


def _sources(here: Here) -> str:
    hosts = [f"{one.alias} ({urlsplit(one.url).hostname})" for one in list_sources()]
    return counted(hosts)


def _gems_there(here: Here) -> list[tuple[str, Path]]:
    found = [
        (GemFolder(path).load(), path)
        for folder in here.reach.session_dirs
        for path in saved_gems(gems_folder(folder))
    ]
    return [(gem.name, path) for gem, path in found if gem is not None]


def _gems(here: Here) -> str:
    return counted([name for name, _ in _gems_there(here)]) or "none set up"


def _links(here: Here) -> list[str]:
    lines = []
    for name, path in _gems_there(here):
        try:
            record = ChatRecord.load(path / "chat" / "door.json")
        except OSError as exc:
            lines.append(f"of {name}: cannot be read now ({exc.strerror})")
            continue
        for link in record.links:
            places = [p.address for p in record.places if p.link == link.id]
            state = (
                f"; {'; '.join(p['text'] for p in link.problems)}"
                if link.problems
                else ""
            )
            bot = link.name or "a bot"
            lines.append(
                f"{link.app}: {bot} of {name}, {counted(places) or 'no place'}{state}"
            )
    return lines


def _chat_apps(here: Here) -> str:
    return counted(_links(here), 4) or "none connected"


def _outside_agents(here: Here) -> str:
    found = [
        SymbiontFolder(path).load()
        for folder in here.reach.session_dirs
        for path in saved_symbionts(symbionts_folder(folder))
    ]
    return counted([one.name for one in found if one is not None]) or "none"


def _sessions(here: Here) -> str:
    folders = " and ".join(map(str, here.reach.session_dirs))
    count = saved_sessions(here.reach).list(limit=1).total
    space = "kt_look at='settings/sessions' adds what they take on the disk"
    return f"{count} there, in {folders} ({space})"


def _space(here: Here) -> list[str]:
    """What the saved sessions take on this computer, and the largest of them."""
    taken: Counter[str] = Counter()
    copies = [folder / MIRROR_FOLDER for folder in here.reach.session_dirs]
    for folder in (*here.reach.session_dirs, *copies):
        for path in folder.glob("*.kohakutr*"):
            taken[normalize_session_stem(path)] += _size(path)
        for path in folder.glob("*.artifacts/**/*"):
            name = path.relative_to(folder).parts[0].removesuffix(".artifacts")
            taken[name] += _size(path)
    if not taken:
        return []
    largest = [f"{name} {_megabytes(size)}" for name, size in taken.most_common(5)]
    lines = [
        f"On the disk of this computer: {_megabytes(taken.total())}. "
        f"Largest: {', '.join(largest)}"
    ]
    if any(folder.is_dir() for folder in copies):
        lines.append(
            "Of sessions on other machines this counts the copies kept here, not the "
            "pictures and files they have there."
        )
    return lines


def _size(path: Path) -> int:
    """The bytes of a file; 0 for a folder and for a file that is just gone."""
    with suppress(OSError):
        return path.stat().st_size if path.is_file() else 0
    return 0


def _megabytes(size: int) -> str:
    return f"{size / 1e6:.1f} MB"


async def _spent(here: Here) -> str:
    return (
        f"{await in_short(here.reach)} (kt_look at='usage' has it by day, "
        "session, creature and model, and what is left of subscriptions)"
    )


def _logins(here: Here) -> str:
    accounts = here.server.get("accounts")
    if accounts is None:
        return NOT_KNOWN
    said = f"accounts {accounts['mode']}"
    if accounts["on"]:
        said += f" ({accounts['count']}; new ones: {accounts['registration']})"
    return (
        f"{said}, host token {is_set(accounts['host_token'])}, "
        f"admin token {is_set(accounts['admin_token'])}"
    )


def _server(here: Here) -> str:
    return here.server.get("address") or NOT_KNOWN


ENTRIES = (
    Entry(
        "packages",
        "library/installed",
        "Installed packages: creatures, tools, plugins and models of others.",
        _packages,
        "packages",
        more=_what_packages_bring,
        host=False,
        words=("install", "extension", "plugin", "marketplace"),
        write=brought.PACKAGES,
    ),
    Entry(
        "marketplaces",
        "library/browse",
        "Where the library finds packages to install.",
        _sources,
        "packages",
        host=False,
        words=("install", "library"),
        write=brought.MARKETPLACES,
    ),
    Entry(
        "gems",
        "gems",
        "The assistants of the user, which also look in by themselves.",
        _gems,
        "gems",
        host=False,
        write=creatures.GEMS,
        own=True,
        part=creatures.gem_lines,
    ),
    Entry(
        "chat-apps",
        "gems",
        "Talking to Gems from a chat app on a phone or computer.",
        _chat_apps,
        "gems",
        more=_links,
        host=False,
        words=("discord", "telegram", "qq", "bot"),
        by_user=ACCESS,
    ),
    Entry(
        "outside-agents",
        "symbionts",
        "Agents outside KT, such as Claude Code or Codex, that manage it.",
        _outside_agents,
        "symbionts",
        host=False,
        words=("claude code", "codex", "invite"),
        by_user=ACCESS,
    ),
    Entry(
        "sessions",
        "history",
        "Saved sessions: go on with one, search, delete.",
        _sessions,
        "sessions",
        more=_space,
        host=False,
        words=("history", "old", "resume", "export", "disk", "space"),
        by_user=SESSIONS,
    ),
    Entry(
        "pearls",
        "pearls",
        "What the creatures made: pages, documents, code and pictures, of every session.",
        lambda here: "all are listed there, newest first; one opens in its session",
        "canvas",
        host=False,
        words=("canvas", "made", "document", "picture", "file"),
        by_user=f"{NOTHING} The page also searches them and deletes one.",
    ),
    Entry(
        "waiting",
        "waiting",
        "All that waits for the user: work handed in for a yes, questions, approvals.",
        lambda here: "kt_look at='waiting' lists the same",
        "proposals",
        host=False,
        words=("proposal", "handed in", "question", "approve", "decide"),
        by_user=f"{NOTHING} The user answers there; what was handed in only the user decides.",
    ),
    Entry(
        "spent",
        "",
        "Tokens used and what they cost.",
        _spent,
        "cost",
        host=False,
        words=("price", "money", "usage", "spend", "bill", "dollar"),
        by_user=NOTHING,
    ),
    Entry(
        "creatures",
        "studio",
        "Making and changing creatures of your own.",
        lambda here: "kt_look at='catalog' lists all that can be started",
        "creatures",
        host=False,
        words=("prompt", "own creature", "new creature"),
        write=creatures.CREATURES,
        own=True,
        part=creatures.creature_lines,
    ),
    Entry(
        "logins",
        "admin",
        "Accounts, invitations and the tokens that protect this server.",
        _logins,
        "authentication",
        words=("password", "user", "multi-user", "token"),
        there=lambda here: here.server.get("accounts", {}).get("on", False),
        by_user=ACCESS,
    ),
    Entry(
        "server",
        "",
        "The address and port of this server; set when it is started.",
        _server,
        "serving",
        words=("port", "bind", "network"),
        by_user=NOTHING,
    ),
)

__all__ = ["ENTRIES"]
