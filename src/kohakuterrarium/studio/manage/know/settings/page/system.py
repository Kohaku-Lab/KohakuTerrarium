"""The account, connected machines, the software and its files."""

import platform
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium import __version__
from kohakuterrarium.launcher import settings as launcher
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.old_copies import find_old_copies
from kohakuterrarium.launcher.package_install import package_install
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.identity.downloads import load_downloads
from kohakuterrarium.studio.identity.llm.default import get_default
from kohakuterrarium.studio.lessons.kept import SEEN
from kohakuterrarium.studio.lessons.lessons import lessons
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.clock import minute
from kohakuterrarium.studio.manage.know.settings.entry import (
    ACCESS,
    NOTHING,
    NOT_KNOWN,
    Here,
    counted,
    setting,
)
from kohakuterrarium.studio.manage.know.settings.write import running, system
from kohakuterrarium.studio.manage.views import sessions
from kohakuterrarium.studio.persistence.files.leftovers import find_leftovers
from kohakuterrarium.studio.persistence.files.old import find_old_files
from kohakuterrarium.studio.persistence.recently_deleted.days import days_kept
from kohakuterrarium.studio.persistence.recently_deleted.putting import (
    deleted_in,
    row_of,
)
from kohakuterrarium.studio.persistence.store import disk_usage_of
from kohakuterrarium.studio.setup import approvals, readiness, state
from kohakuterrarium.utils import log_files
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.logging import log_dir
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile


def _account(here: Here) -> str:
    accounts = here.server.get("accounts")
    if accounts is None:
        return NOT_KNOWN
    if not accounts["on"]:
        return "accounts are off; whoever reaches this KT uses it"
    kind = "administrator" if here.runs_host else "user"
    return f"{accounts['name']}, {kind}"


def _people(here: Here) -> str:
    accounts = here.server.get("accounts")
    if accounts is None:
        return NOT_KNOWN
    if not accounts["on"]:
        return "accounts are off"
    return f"accounts are on; there are {accounts['count']}"


# Why the address for other machines is not open, by the reason of the switch.
_NOT_OPEN = {
    "port_in_use": "another program uses its port; the user chooses another under More",
    "port_refused": "the system does not give its port; the user chooses another "
    "under More",
    "address_not_here": "the address under More is not one of this computer now",
    "no_network": "this computer is in no network; it opens once there is one",
}


def _machines(here: Here) -> str:
    lab = here.server.get("machines")
    if lab is None:
        return NOT_KNOWN
    if not lab["takes"] and not lab["away"]:
        return "only this computer; others may not join"
    names = [row["name"] for row in lab["connected"]]
    away = f"; away: {counted(lab['away'])}" if lab["away"] else ""
    return f"this computer and {counted(names) or 'no other'}{away}"


def _joining(here: Here) -> str:
    switch = here.server.get("machines", {}).get("switch")
    if switch is None:
        return NOT_KNOWN
    if switch["state"] == "closed":
        return "off"
    if switch["state"] == "waiting":
        why = _NOT_OPEN.get(switch["reason"], switch["detail"] or switch["reason"])
        return f"on, but nobody can join now: {why}"
    given = ", set by --mode lab-host when it was started" if switch["given"] else ""
    return f"on, at {switch['address']}{given}"


def _joining_lines(here: Here) -> list[str]:
    switch = here.server.get("machines", {}).get("switch")
    if switch is None or switch["given"]:
        return []
    lines = [
        "The user turns it on and off with the switch on this page (control "
        "machine.switch). It holds at once and touches no session."
    ]
    if switch["creatures"]:
        lines.append(
            f"Creatures on other machines now: {switch['creatures']}. Once it is off, "
            "they go on there and are away here."
        )
    return lines


def _from_afar(here: Here) -> str:
    side = here.server.get("remote", {}).get("machines")
    if side is None:
        return NOT_KNOWN
    paired = f"; paired: {counted(side['names'])}" if side["names"] else ""
    if side["state"] == "closed":
        return f"closed{paired}"
    return f"{side['state']}, address {side['address'] or 'not there yet'}{paired}"


def _has_machines(here: Here) -> bool:
    lab = here.server.get("machines", {})
    side = here.server.get("remote", {}).get("machines") or {}
    return bool(lab.get("takes") or lab.get("away") or side.get("names"))


async def machines(here: Here) -> list[str]:
    """This computer and every other one, a line each."""
    lab = here.server.get("machines")
    if lab is None:
        return [f"This computer. Others: {NOT_KNOWN}."]
    lines = [f"This computer: KT {__version__}"]
    take = await link.machines(as_engine(here.service)) if lab["connected"] else []
    for row in lab["connected"]:
        private = "" if row["private"] else ", connection not encrypted"
        takes = (
            ", takes sessions of kt_start and of kt_change's action move"
            if row["name"] in take
            else ""
        )
        lines.append(f"{row['name']}: connected, KT {row['version']}{private}{takes}")
    lines += [f"{name}: away" for name in lab["away"]]
    if here.runs_host:
        lines.append(f"Let other machines join: {_joining(here)}.")
    lines.append(
        "Another machine may have an older or a newer KT than this one. Only its "
        "laboratory version counts, a number of its own: not higher than the one here."
    )
    return lines


def _version(here: Here) -> str:
    if package := package_install():
        by = package.called or "an external package manager"
        return f"{__version__}, installed by {by}"
    seen = launcher.load().runtime
    if not is_launcher_install():
        return f"{__version__}, installed as a Python package or from source"
    checked = f", looked for updates {seen.last_check_at}" if seen.last_check_at else ""
    return f"{__version__}{checked}"


def _updates(here: Here) -> str:
    if package := package_install():
        return f"not from the page; {package.who_updates()}"
    if not is_launcher_install():
        return "this installation is updated with pip or git, not from the page"
    chosen = launcher.load()
    feed = chosen.feed
    source = urlsplit(feed.url).hostname if feed.url else feed.kind
    pinned = f", stays on {chosen.pinned_version}" if chosen.pinned_version else ""
    return (
        f"at start: {chosen.update.mode}, channel {chosen.channel}, "
        f"from {source}{pinned}, older versions kept: {chosen.update.keep_versions}"
    )


def _downloads(here: Here) -> str:
    told = load_downloads()
    said = {
        "automatic": "official places first, faster mirrors when those fail or crawl",
        "official": "official places only",
        "china": "mirrors in mainland China first",
    }[told["kind"]]
    if told["now"]:
        found = ", ".join(f"{name} from {host}" for name, host in told["now"].items())
        said += f"; on this network now {found}"
    if told["from_environment"]:
        said += f"; KT_DOWNLOAD_SOURCES={told['from_environment']} stands above it"
    return said


def _logs(here: Here) -> str:
    days = log_files.load_settings().keep_days
    return f"deleted after {days} days" if days else "all are kept"


_ON_PHONE = (
    ". What creatures write on this phone is in Android's Files app: the menu at the top "
    "left, then KohakuTerrarium. Uninstalling the app deletes it, with sessions and settings"
)


def _folders(here: Here) -> str:
    sessions = " and ".join(map(str, here.reach.session_dirs))
    return (
        f"settings in {config_path()}, sessions in {sessions}, "
        f"log files in {log_dir()}" + (_ON_PHONE if is_mobile_profile() else "")
    )


def _space(here: Here) -> str:
    used = disk_usage_of(here.reach.session_dirs)
    return f"{used['total_bytes'] / 1e6:,.0f} MB in {used['count']} sessions"


def _recently_deleted(here: Here) -> str:
    days = days_kept()
    found = [one for folder in here.reach.session_dirs for one in deleted_in(folder)]
    size = sum(row_of(one, days)["bytes"] for one in found)
    kept = f"kept for {days} days" if days else "deleted sessions are gone at once"
    return f"{kept}; {len(found)} there now, {size / 1e6:,.0f} MB"


def _left_files(here: Here) -> str:
    left = find_leftovers(here.reach.session_dirs)
    files = sum(len(one.files) for one in left)
    said = f"{files} files of {len(left)} sessions" if left else "there are none"
    old = len(find_old_files(here.reach.session_dirs))
    if old:
        said += (
            f"; old files of {old} sessions that go on in a new one, "
            "which only KT 2.x needs, and KT to repair a damaged session"
        )
    if copies := len(find_old_copies()):
        said += f"; {copies} older releases or library folders KT can do without"
    return said


def _first_model(here: Here) -> str:
    seen = state.load()
    own = readiness.own_creature(seen)
    if own:
        return f"connected: {own}"
    model = readiness.usable_model()
    if model:
        return f"works, with {model}"
    return f"nothing answers yet (default model: {get_default() or 'none'})"


async def _asks(here: Here) -> str:
    said = "creatures do not ask"
    if approvals.asks():
        said = "creatures ask before they run a command or change something"
    waiting = [
        f"[{view.title}](/?open=session/{view.id}) for {question.tool}"
        for view in (await sessions(here.service) if here.service else ())
        for one in view.members
        for question in one.questions
        if question.is_approval
    ]
    return (
        f"{said}; now these wait for a yes: {', '.join(waiting)}" if waiting else said
    )


def _tutorial(here: Here) -> str:
    seen = state.load()
    done = counted(list(seen.lessons_done))
    return f"lessons done: {done or 'none'}"


def _lessons(here: Here) -> str:
    seen = [name for name in lessons() if SEEN + name in here.prefs]
    return f"seen: {counted(seen) or 'none'}"


def _files(here: Here) -> str:
    return f"in {config_path()}"


def _config_files(here: Here) -> list[str]:
    found = sorted(p for p in Path(config_path()).glob("*") if p.is_file())
    kinds = (".json", ".yaml", ".yml", ".toml")
    return [
        f"{p.name}, changed {minute(p.stat().st_mtime)}"
        for p in found
        if p.suffix in kinds
    ]


async def _findings(here: Here) -> list[dict[str, Any]]:
    service = here.service
    own = await service.node_call("audit.look", {}, node=service.node_id)
    return [*here.server.get("logins", ()), *own]


async def _audit(here: Here) -> str:
    found = await _findings(here)
    others = sum(one["level"] == "others" for one in found)
    return f"{len(found)} things are open, {others} of them to other people"


async def _audit_lines(here: Here) -> list[str]:
    return [f"{one['title']}: {one['meaning']}" for one in await _findings(here)]


ENTRIES = (
    setting(
        "account",
        "account",
        "Your account on this KT: password, logins.",
        _account,
        "authentication",
        host=False,
        words=("password", "log out"),
        by_user=ACCESS,
    ),
    setting(
        "account",
        "people",
        "Whether several people use this KT, each with an account and a login of their "
        "own; what an account may do is chosen when it is made.",
        _people,
        "authentication",
        words=(
            "accounts",
            "login",
            "several people",
            "family",
            "team",
            "administrator",
        ),
        matters_in=("use-from-outside",),
        by_user=ACCESS,
    ),
    setting(
        "providers",
        "usage",
        "What is left of a subscription: Codex, Grok, or a package that tells it.",
        lambda here: "kt_look at='usage' has it",
        "cost",
        host=False,
        words=("quota", "limit", "cost"),
        by_user=NOTHING,
    ),
    setting(
        "sites",
        "machines-ssh",
        "Servers that the user reaches with SSH and that become machines with one press: KT "
        "logs in with the user's own SSH, installs itself there and keeps the connection. "
        "`kt machine` in a terminal lists them.",
        lambda here: "`kt machine` tells",
        "laboratory",
        words=("ssh", "server", "vps", "cluster", "remote machine", "kt machine"),
        matters_in=("concepts/laboratory",),
        by_user=ACCESS,
    ),
    setting(
        "sites",
        "machines-join",
        "Whether other computers may join this KT, where they do, and the command for it.",
        _joining,
        "laboratory",
        more=_joining_lines,
        words=("second computer", "worker", "lab-host", "laboratory", "pairing token"),
        cards=("machines-add",),
        matters_in=("use-from-outside", "concepts/laboratory"),
        by_user=ACCESS,
    ),
    setting(
        "sites",
        "machines-afar",
        "The way in for computers of other networks over a tunnel, each paired with a code "
        "and a number and removed by itself. The page of KT cannot be reached there.",
        _from_afar,
        "laboratory",
        words=(
            "another network",
            "cloudflare",
            "ngrok",
            "pair a computer",
            "lost laptop",
        ),
        cards=("machines-pair",),
        matters_in=("use-from-outside",),
        by_user=ACCESS,
    ),
    setting(
        "sites",
        "machines-joined",
        "This computer as a machine of another KohakuTerrarium, whose creatures then run "
        "here: `kt join` in a terminal lists them.",
        lambda here: "`kt join` tells",
        "laboratory",
        words=("join another", "work for another KT", "kt join"),
        by_user=ACCESS,
    ),
    setting(
        "sites",
        "machines",
        "Other computers on which creatures of this KT run too: guide/laboratory.",
        _machines,
        "laboratory",
        more=machines,
        host=False,
        there=_has_machines,
        words=(
            "second machine",
            "second computer",
            "worker",
            "node",
            "cluster",
            "laboratory",
        ),
        matters_in=("use-from-outside", "concepts/laboratory"),
        by_user=ACCESS,
    ),
    setting(
        "software",
        "version",
        "The version of KT, updating it and going back. In the app of a phone also which "
        "programs came with it, and their licences.",
        _version,
        "app-update",
        host=False,
        words=("update", "rollback", "licence", "license"),
        cards=("app-programs",),
        by_user=NOTHING,
    ),
    setting(
        "software",
        "updates",
        "Whether KT looks for updates by itself, from which channel or mirror, and how many "
        "older versions stay to go back to.",
        _updates,
        "app-update",
        words=("automatic", "beta", "mirror"),
        cards=("update-source",),
        write=system.UPDATES,
    ),
    setting(
        "software",
        "downloads",
        "Where KT gets releases, packages, libraries and the browser from, for a network "
        "on which GitHub or PyPI does not answer or is slow. kt doctor measures them.",
        _downloads,
        "downloads",
        words=("mirror", "slow", "China", "GitHub", "PyPI", "proxy"),
        write=running.DOWNLOADS,
    ),
    setting(
        "software",
        "details",
        "What this installation is and runs on, its log to read, and both to send along "
        "with a report of a problem.",
        lambda here: f"Python {platform.python_version()} on {platform.platform()}",
        "settings",
        words=("diagnostics", "problem", "bug", "report"),
        by_user=NOTHING,
    ),
    setting(
        "storage",
        "logs",
        "After how many days KT deletes its log files. kt_look at='log' reads them.",
        _logs,
        "settings",
        words=("log", "disk"),
        write=running.LOGS,
    ),
    setting(
        "storage",
        "folders",
        "Where KT keeps its files.",
        _folders,
        "settings",
        words=("folder", "path", "where are my sessions", "phone", "uninstall"),
        by_user=NOTHING,
        cards=("phone-folders",),
    ),
    setting(
        "providers",
        "first-model",
        "What can be connected and is not yet: every way to a provider, the first and any further.",
        _first_model,
        "models-and-keys",
        words=("begin", "start", "first run"),
        cards=("add-provider",),
        matters_in=("getting-started",),
        by_user=ACCESS,
    ),
    setting(
        "runtime",
        "approvals",
        "Whether creatures ask before they run a command or change a file: one switch for "
        "every command and every file, in all sessions.",
        _asks,
        "asking-before-changes",
        more=running.go_on_without_asking,
        words=("ask", "approval", "permission", "allow", "permgate", "every change"),
        write=running.APPROVALS,
    ),
    setting(
        "setup",
        "learn",
        "The tutorial for somebody new to KT, five short lessons in a practice folder, and "
        "the demo that needs no key.",
        _tutorial,
        "settings",
        host=False,
        words=("lesson", "demo", "learn", "started", "beginner", "first"),
        by_user=NOTHING,
    ),
    setting(
        "setup",
        "lessons",
        "Short lessons on the pages themselves: Studio, the graph, channels, the canvas, "
        "the Library, other machines, use from outside, computer use. A frame shows "
        "where to press, and the user does the real thing. Each opens once by itself "
        "for somebody new; the light bulb of its page shows it again.",
        _lessons,
        "settings",
        host=False,
        words=("lesson", "learn", "light bulb", "beginner", "show me", "explain"),
        by_user="The user does a lesson in the page; kt_point(lesson=ID) begins one there, "
        "and kt_look(at='page') lists them.",
    ),
    setting(
        "storage",
        "disk-space",
        "What saved sessions take on the disk, and how much of it are old files, search "
        "indexes, pictures and videos.",
        _space,
        "sessions",
        words=("disk", "space", "size", "large", "full"),
        by_user=NOTHING,
        cards=("people-space",),
    ),
    setting(
        "storage",
        "recently-deleted",
        "For how many days a deleted session can be brought back from History, and a "
        "creature, team or part deleted in Studio from Studio's first page, how much room "
        "the deleted ones take, and a button to empty them. With 0 days they are gone at "
        "once.",
        _recently_deleted,
        "sessions",
        host=False,
        words=("undo", "restore", "trash", "deleted", "undelete", "bring back", "days"),
        by_user="The user brings one back in History (kt_point(history.deleted)) or under "
        "Recently deleted on Studio's first page, and sets the days or empties them there.",
    ),
    setting(
        "storage",
        "left-files",
        "Files that stayed on the computer KT runs on when their session was deleted, "
        "old files of upgraded sessions, copies of Git projects that buds work in, and older "
        "releases of KT, some of them kept to go back to after an update.",
        _left_files,
        "sessions",
        host=False,
        words=("disk", "space", "delete", "pictures", "videos", "clean"),
        by_user="The user deletes them there; they cannot be brought back.",
    ),
    setting(
        "storage",
        "config-files",
        "The settings files themselves, to edit them as text.",
        _files,
        "settings",
        more=_config_files,
        words=("yaml", "json"),
        by_user=ACCESS,
    ),
    setting(
        "audit",
        "audit",
        "Everything that is open here, with a button to close each.",
        _audit,
        "settings",
        more=_audit_lines,
        words=("security", "safe"),
        by_user=ACCESS,
    ),
)

__all__ = ["ENTRIES", "machines"]
