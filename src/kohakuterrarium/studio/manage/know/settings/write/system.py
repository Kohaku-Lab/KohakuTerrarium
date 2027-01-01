"""How the software runs: its updates, the process of the creatures, drives, screens."""

import asyncio
from dataclasses import replace
from typing import Any

from kohakuterrarium.computer import settings as computer
from kohakuterrarium.computer.places.known import known_places
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.launcher import settings as launcher
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import package_install
from kohakuterrarium.launcher.urls import allowed_url
from kohakuterrarium.studio.catalog.drive_registrations import (
    list_drive_registrations,
)
from kohakuterrarium.studio.identity import node_settings as node
from kohakuterrarium.studio.identity.drive_settings import settings as drives
from kohakuterrarium.studio.manage.know.settings.write.kinds import (
    Changed,
    Value,
    Writer,
    carries_more,
    group,
    names_secret,
    one_of,
    only,
    said,
    switch,
)
from kohakuterrarium.studio.nodes import _LocalNodeDriveSettings

GITHUB = "github"


def _process(given: Any) -> str:
    chosen = one_of(*node.CHOICES)(given)
    if chosen == node.SEPARATE and not node.can_separate():
        raise ValueError(given)
    return chosen


def _process_from_environment() -> str:
    chosen = node.process_from_environment()
    if chosen is None:
        return ""
    return f"The environment says {node.VARIABLE}={chosen}, which overrides this."


NODE = group(
    [
        Value(
            "process",
            "separate: a process of their own, which a crash of a creature does not "
            "take the page with; same: inside the server",
            lambda here: node.load_settings().process,
            _process,
        )
    ],
    lambda here, new: node.save_settings(new),
    "It takes a restart of KT: tell the user that nothing changes before that.",
    _process_from_environment,
)


def _starts_at_login(here: Any) -> bool:
    server = here.reach.own_server()
    return server is not None and server.state()["on"]


def _start_at_login(here: Any, new: dict[str, Any]) -> None:
    server = here.reach.own_server()
    if server is None or not server.state()["supported"]:
        raise InvalidRequestError(
            "No server of this KT can start at login. The desktop app has "
            "start_at_login in the setting 'tray'."
        )
    server.switch(bool(new["start_at_login"]))


AT_LOGIN = group(
    [Value("start_at_login", "on or off", _starts_at_login, switch)],
    _start_at_login,
    "It holds from the next login on; KT itself runs on. settings/at-login of kt_look "
    "says what else it needs.",
)


def _source(given: Any) -> str:
    text = str(given).strip()
    if text.lower() == GITHUB:
        return GITHUB
    if not allowed_url(text):
        raise ValueError("an address")
    return text


def _source_now(here: Any) -> str:
    feed = launcher.load().feed
    return str(feed.url) if feed.kind == "custom" else GITHUB


def _save_updates(here: Any, new: dict[str, Any]) -> None:
    stored, default = launcher.load(), launcher.AppSettings()
    if "at_start" in new:
        stored.update.mode = new["at_start"] or default.update.mode
    if "channel" in new:
        stored.channel = new["channel"] or default.channel
    if "stay_on" in new:
        stored.pinned_version = new["stay_on"]
    if "source" in new:
        url = None if new["source"] in (None, GITHUB) else new["source"]
        kind = "custom" if url else "github_releases"
        stored.feed = replace(stored.feed, kind=kind, url=url)
    launcher.save(stored)


def _who_updates() -> str:
    if package := package_install():
        return (
            f"This KT was {package.who_updates()}. Of these settings only at_start holds "
            "for it: manual stops every look for what is newer, of KT and of packages."
        )
    if is_launcher_install():
        return ""
    return (
        "This KT was installed with pip or git, which also update it; these settings "
        "are for the desktop app and the one-line install. Only at_start holds here too: "
        "manual stops the daily look for newer packages."
    )


UPDATES = group(
    [
        Value(
            "at_start",
            "manual, notify-on-launch or auto-on-launch; manual also stops the daily look "
            "for newer packages",
            lambda here: launcher.load().update.mode,
            one_of(*launcher.UPDATE_MODES),
        ),
        Value(
            "channel",
            ", ".join(launcher.CHANNELS),
            lambda here: launcher.load().channel,
            one_of(*launcher.CHANNELS),
        ),
        Value(
            "stay_on",
            "a version to stay on, or default for the newest",
            lambda here: launcher.load().pinned_version,
            lambda given: str(given).strip() or None,
        ),
        Value(
            "source",
            "github, or the https address of a mirror",
            _source_now,
            _source,
            carries_more,
        ),
    ],
    _save_updates,
    "It holds from the next time KT looks for updates. It installs none by itself now.",
    _who_updates,
)


def _places(given: Any) -> list[str]:
    known = known_places()
    named = [given] if isinstance(given, str) else given
    if not isinstance(named, list) or any(name not in known for name in named):
        raise ValueError(given)
    return list(dict.fromkeys(named))


def _save_computer(here: Any, new: dict[str, Any]) -> None:
    default = computer.ComputerSettings()
    computer.save_settings(
        {name: getattr(default, name) if v is None else v for name, v in new.items()}
    )


COMPUTER = group(
    [
        Value(
            "browser",
            "on or off: every creature has the browser",
            lambda here: computer.load_settings().browser,
            switch,
        ),
        Value(
            "places",
            "the whole list of places that are on, the usual one first, of: "
            + ", ".join(known_places()),
            lambda here: list(computer.load_settings().places),
            _places,
        ),
        Value(
            "network",
            "on or off: a new desktop reaches the internet",
            lambda here: computer.load_settings().network,
            switch,
        ),
        Value(
            "project_folder",
            "on or off: the folder of the session is there on a new desktop",
            lambda here: computer.load_settings().project_folder,
            switch,
        ),
    ],
    _save_computer,
    "Running creatures follow at their next answer. A place that is not ready yet is set "
    "up by the user on the page, which may ask to accept a licence; "
    "settings/computer-places of kt_look says which are ready. Only the user downloads "
    "a browser or what opens sounds and videos, signs in to websites and forgets those logins, on the page.",
)

_DRIVE_TAKES = {
    "name": "the kind of drive; settings/drives of kt_look lists them",
    "on": "on or off, for that kind",
    "options": "an object of the options of that kind to change",
    "runtime": "an object of the limits for all drives to change",
}
_RESTART = "It takes a restart of KT: tell the user that nothing changes before that."


def drive_lines(here: Any) -> list[str]:
    """Every kind of drive with its options, and the limits for all; blocks."""
    stored = drives.settings_to_dict(drives.load_settings())
    lines = []
    for row in list_drive_registrations():
        own = stored["registrations"].get(row["name"], {})
        state = said(bool(own.get("enabled")))
        about = " ".join(str(row.get("description") or "").split())
        lines.append(f"{row['name']} ({state}): {about}")
        lines += [
            f"  {name}: {_told(name, value)}"
            for name, value in (own.get("options") or {}).items()
        ]
    lines.append("runtime:")
    return lines + [f"  {k}: {v}" for k, v in _flat(stored["runtime"]).items()]


def _told(name: str, value: Any) -> str:
    if names_secret(name):
        return "set" if value else "not set"
    return said(value)


def _flat(values: dict[str, Any], before: str = "") -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for name, value in values.items():
        if isinstance(value, dict):
            flat |= _flat(value, f"{before}{name}.")
        else:
            flat[before + name] = value
    return flat


def _set_runtime(runtime: dict[str, Any], given: dict[str, Any]) -> dict[str, Any]:
    """Put ``given`` (nested, or ``retry.jitter``) into ``runtime``; what was there."""
    known, before = _flat(runtime), {}
    for name, value in _flat(given).items():
        if name not in known:
            raise InvalidRequestError(
                f"There is no limit {name!r}; there are: {', '.join(known)}"
            )
        before[name] = known[name]
        *path, last = name.split(".")
        place = runtime
        for step in path:
            place = place[step]
        place[last] = value
    return before


async def _write_drives(here: Any, given: dict[str, Any]) -> list[Changed]:
    only(given, _DRIVE_TAKES)
    name = str(given.get("name") or "").strip()
    options, limits = given.get("options") or {}, given.get("runtime") or {}
    if not isinstance(options, dict) or not isinstance(limits, dict):
        raise InvalidRequestError("'options' and 'runtime' are objects")
    if not name and (options or given.get("on") is not None):
        raise InvalidRequestError("'name' says which kind of drive")
    if secret := [option for option in options if names_secret(option)]:
        raise InvalidRequestError(
            f"{', '.join(secret)} holds a secret; the user fills it in on the page"
        )
    rows = await asyncio.to_thread(list_drive_registrations)
    if name and name not in {row["name"] for row in rows}:
        raise NotFoundError(f"There is no kind of drive {name!r}")
    stored = await asyncio.to_thread(drives.load_settings)
    whole_file = drives.settings_to_dict(stored)
    changes = []
    if name:
        own = whole_file["registrations"].setdefault(
            name, {"enabled": False, "options": {}}
        )
        if given.get("on") is not None:
            was, own["enabled"] = bool(own["enabled"]), switch(given["on"])
            back = {"name": name, "on": was}
            changes.append((name, was, own["enabled"], back))
        for option, value in options.items():
            was = own["options"].get(option)
            own["options"] = {**own["options"], option: value}
            back = {"name": name, "options": {option: was}}
            changes.append((f"{name} {option}", was, value, back))
    for limit, was in _set_runtime(whole_file["runtime"], limits).items():
        now = _flat(whole_file["runtime"])[limit]
        changes.append((limit, was, now, {"runtime": {limit: was}}))
    changes = [change for change in changes if change[1] != change[2]]
    if not changes:
        return []
    surface = _LocalNodeDriveSettings(here.service)
    await surface.save(whole_file, expected_revision=stored.revision)
    applied = await surface.apply()
    note = {
        drives.APPLIED_LIVE: "It holds at once.",
        drives.RESTART_REQUIRED: _RESTART,
    }.get(applied["result"], "; ".join(applied.get("warnings") or ()))
    return [Changed(n, said(was), said(now), b, note) for n, was, now, b in changes]


DRIVES = Writer(
    lambda here: _DRIVE_TAKES, _write_drives, "The answer says from when it holds."
)

__all__ = ["AT_LOGIN", "COMPUTER", "DRIVES", "NODE", "UPDATES", "drive_lines"]
