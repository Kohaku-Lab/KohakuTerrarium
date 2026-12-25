"""What others made: packages and MCP servers."""

import os
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError

from kohakuterrarium.core.config.mcp_shapes import known_entry
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.packages.installed.report import Report
from kohakuterrarium.packages.locations import installed_name
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.studio.catalog.packages.packages import (
    SKIPPED,
    install_and_tell,
    installs_again,
    list_installed_packages,
    normalize_package_name,
    uninstall_package_op,
    update_package_op,
)
from kohakuterrarium.studio.identity.mcp.record import MCPServerRequest
from kohakuterrarium.studio.identity.mcp.servers import (
    delete_server,
    find_server,
    upsert_server,
)
from kohakuterrarium.studio.manage.know.settings.write.kinds import (
    Changed,
    Writer,
    address_of,
    carries_more,
    only,
)
from kohakuterrarium.utils.secrets import hide_logins

ABSENT = "not there"
# What an MCP server is asked with may hold a key, so it is never told.
_TOLD = ("transport", "command", "connect_timeout")

Actions = dict[str, tuple[str, Callable[[Any], Changed | None]]]


def _actions(actions: Actions, holds: str) -> Writer:
    def write(here: Any, given: dict[str, Any]) -> list[Changed]:
        only(given, actions)
        if len(given) != 1:
            raise InvalidRequestError(f"Give one of: {', '.join(actions)}")
        ((name, value),) = given.items()
        change = actions[name][1](value)
        return [] if change is None else [change]

    return Writer(
        lambda here: {name: takes for name, (takes, _) in actions.items()}, write, holds
    )


def _installed(name: str) -> dict[str, Any] | None:
    return next((p for p in list_installed_packages() if p["name"] == name), None)


def _version(name: str) -> str:
    package = _installed(name)
    return ABSENT if package is None else str(package["version"])


def _install(source: Any) -> Changed:
    source = str(source or "").strip()
    if not source:
        raise InvalidRequestError("'install' names the package or its address")
    known = {p["name"]: p["version"] for p in list_installed_packages()}
    before = {name: installs_again(name) for name in known}
    done = install_and_tell(source)
    name = done.name
    back = {"install": before[name]} if before.get(name) else None
    if name not in known:
        back = {"remove": name}
    was, note = str(known.get(name, ABSENT)), "\n".join(done.notes)
    return Changed(name, was, _version(name), back, note)


def _update(target: Any) -> Changed | None:
    name = _name_of(target)
    was, before = _version(name), installs_again(name)
    code, message = update_package_op(name)
    first, _, note = message.partition("\n")
    if first.startswith(SKIPPED) or (code and not first.startswith("Updated")):
        raise InvalidRequestError(message)
    back = {"install": before} if before else None
    now = _version(name)
    if was == now and not note:
        return None
    return Changed(name, was, now, back, note)


def _name_of(target: Any) -> str:
    """The name under which the package that ``target`` means is installed."""
    name = normalize_package_name(str(target or ""))
    return installed_name(name) or name


def _remove(target: Any) -> Changed:
    name = _name_of(target)
    package = _installed(name)
    if package is None:
        raise NotFoundError(f"No package {name!r} is installed")
    before = installs_again(name)
    note = ""
    if not before:
        kept = package["editable"]
        note = (
            f"It was linked from {package['path']}; `kt install -e` with this folder "
            "links it again."
            if kept
            else "It was copied from a folder, and that folder installs it again."
        )
    report = Report()
    uninstall_package_op(name, report=report)
    note = "\n".join([*([note] if note else []), *report.notes])
    back = {"install": before} if before else None
    return Changed(name, str(package["version"]), ABSENT, back, note)


PACKAGES = _actions(
    {
        "install": (
            "@NAME from the library, @NAME@VERSION, a git address, or a zip file",
            _install,
        ),
        "update": ("the name of an installed package", _update),
        "remove": ("the name of an installed package", _remove),
    },
    "New sessions can use what is there now.",
)


def _source(name: str) -> Any:
    wanted = name.strip()
    return next(
        (s for s in marketplace.list_sources() if wanted in (s.alias, s.url)), None
    )


def _from_environment() -> str:
    if not os.environ.get("KT_MARKETPLACE_SOURCES", "").strip():
        return ""
    return (
        "The environment of this KT (KT_MARKETPLACE_SOURCES) names the libraries, and "
        "goes before the ones chosen here."
    )


def _add_source(given: Any) -> Changed | None:
    given = {"url": given} if isinstance(given, str) else given
    if not isinstance(given, dict) or not given.get("url"):
        raise InvalidRequestError("'add' is an address, or an object with url and name")
    url, name = str(given["url"]).strip(), str(given.get("name") or "").strip()
    known = _source(url)
    if known is not None and name in ("", known.alias):
        return None
    name = name or address_of(url)
    marketplace.add_source(url, alias=name)
    note = _from_environment()
    return Changed(name, ABSENT, address_of(url), {"remove": name}, note)


def _remove_source(given: Any) -> Changed:
    source = _source(str(given or ""))
    if source is None:
        raise NotFoundError(f"No library is called {hide_logins(str(given))!r}")
    marketplace.remove_source(source.url)
    if _source(source.url) is not None:
        raise InvalidRequestError(
            _from_environment() or f"{source.alias} is the one KT uses without another"
        )
    back, note = {"add": {"url": source.url, "name": source.alias}}, ""
    if carries_more(source.url):
        back, note = None, "Its address had more in it than is told here."
    return Changed(source.alias, address_of(source.url), ABSENT, back, note)


MARKETPLACES = _actions(
    {
        "add": (
            "the https address of a library of packages, or an object: url, name",
            _add_source,
        ),
        "remove": ("the name or the address of a library", _remove_source),
    },
    "The next search finds packages there.",
)


def _add_server(given: Any) -> Changed | None:
    if not isinstance(given, dict) or not given.get("name"):
        raise InvalidRequestError("'add' is an object with the 'name' of the server")
    known = find_server(str(given["name"]))
    if known is None:
        given = known_entry(given)
    try:
        server = MCPServerRequest(**{**(known or {}), **given}).model_dump()
    except ValidationError as exc:
        # The message of pydantic would repeat what was given, a key with it.
        wrong = "; ".join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
        )
        raise InvalidRequestError(wrong) from None
    if not server["command" if server["transport"] == "stdio" else "url"]:
        raise InvalidRequestError("It needs a 'command', or a 'transport' and a 'url'")
    if server == known:
        return None
    upsert_server(server)
    name = server["name"]
    if known is None:
        return Changed(name, ABSENT, _about(server), {"remove": name})
    told = {key: known.get(key) for key in given if key in _TOLD}
    back = {"add": {"name": name, **told}} if {*given} <= {"name", *_TOLD} else None
    note = "" if back else "Its earlier address, arguments or variables are not kept."
    was, now = _about(known), _about(server)
    return Changed(name, was, now if now != was else f"{now}, changed", back, note)


def _about(server: dict[str, Any]) -> str:
    parts = [str(server.get("transport") or "stdio")]
    if server.get("command"):
        # Arguments may hold a key.
        parts.append(str(server["command"]).split(" -")[0])
    more = len(server.get("env") or {}) + len(server.get("headers") or {})
    if more:
        parts.append(f"{more} variables or headers set")
    return ", ".join(parts)


def _remove_server(given: Any) -> Changed:
    name = str(given or "").strip()
    known = find_server(name)
    if known is None or not delete_server(name):
        raise NotFoundError(f"No MCP server is called {name!r}")
    return Changed(
        name,
        _about(known),
        ABSENT,
        note="To have it again it has to be added with its address or command and its "
        "variables.",
    )


MCP = _actions(
    {
        "add": (
            "an object: name; command and args, or transport (streamable_http, sse) "
            "and url; env, headers, cwd, connect_timeout. For a server that is there it changes these",
            _add_server,
        ),
        "remove": ("the name of a server", _remove_server),
    },
    "Running creatures follow with their next message.",
)

__all__ = ["MARKETPLACES", "MCP", "PACKAGES"]
