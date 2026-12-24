"""MCP servers that Claude Code or Codex would start in a project, offered to KT.

Nothing found here is started or saved before somebody takes it over. The answer names
the variables and headers of a server and never holds their values. Reading is
synchronous; asynchronous callers use a worker thread.
"""

import hashlib
import json
import os
import re
import tomllib
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.core.mcp_registry import read_global_mcp_servers
from kohakuterrarium.studio.identity.mcp.servers import save_servers
from kohakuterrarium.utils.env_interp import unset_env_vars
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.neighbours import claude_home, codex_home

logger = get_logger(__name__)

_VARIABLE = re.compile(r"\$\{(\w+)(?::-([^}]*))?\}")
_PROJECT = "CLAUDE_PROJECT_DIR"
_TRANSPORTS = {
    "stdio": "stdio",
    "http": "streamable_http",
    "streamable-http": "streamable_http",
    "streamable_http": "streamable_http",
    "sse": "sse",
}
_LEFT_OUT = ("enabled_tools", "disabled_tools")
_TARGET = ("transport", "command", "args", "env", "url", "headers")
_PERSON = ""  # the folder of what holds in every project


@dataclass(frozen=True)
class FoundServer:
    """A server in a file of Claude Code or Codex, as KT would keep it.

    ``folder`` is the project it belongs to, empty for one of every project. ``why_not``
    names what KT cannot do with it, ``left_out`` the settings KT has nothing for.
    """

    name: str
    file: Path
    folder: str
    entry: dict[str, Any]
    off: bool = False
    why_not: str = ""
    left_out: tuple[str, ...] = field(default=())

    @property
    def id(self) -> str:
        """The same for one server of one file each time it is found."""
        spelled = "\0".join((str(self.file), self.folder, self.name))
        return hashlib.sha256(spelled.encode("utf-8", "surrogatepass")).hexdigest()[:16]

    def to_dict(self) -> dict[str, Any]:
        """What a person needs to decide, without the value of any key."""
        command = [self.entry.get("command", ""), *self.entry.get("args", [])]
        return {
            "id": self.id,
            "name": self.name,
            "file": str(self.file),
            "folder": self.folder,
            "transport": self.entry.get("transport", ""),
            "target": " ".join(filter(None, command)) or _address(self.entry),
            "missing": unset_env_vars([self.entry.get(key) for key in _TARGET[1:]]),
            "off": self.off,
            "why_not": self.why_not,
            "left_out": list(self.left_out),
        }


def find(folders: Iterable[str | Path]) -> dict[str, Any]:
    """``{"servers", "others"}`` in ``folders`` and in what holds for every project.

    A server that KT has already is not named. ``others`` are the agents, hooks and
    allowed commands of the same files, which only a person can carry over.
    """
    places = _places(folders)
    return {
        "servers": [one.to_dict() for one in _offered(places)],
        "others": [row for place in places if (row := _others(place))],
    }


def take_over(folders: Iterable[str | Path], ids: Iterable[str]) -> list[str]:
    """Save the found servers with these ids; the names they have in KT now."""
    wanted = set(ids)
    chosen = [
        one
        for one in _offered(_places(folders))
        if one.id in wanted and not one.why_not
    ]
    if not chosen:
        return []
    servers = read_global_mcp_servers()
    names = []
    for one in chosen:
        name = _free_name(one, {str(entry.get("name")) for entry in servers})
        servers.append({"name": name, **one.entry})
        names.append(name)
    save_servers(servers)
    return names


def _places(folders: Iterable[str | Path]) -> list[str]:
    real = (os.path.realpath(folder) for folder in folders)
    return [*dict.fromkeys(one for one in real if os.path.isdir(one)), _PERSON]


def _offered(places: list[str]) -> list[FoundServer]:
    """The servers of ``places`` that KT does not have, one for each name there."""
    known = read_global_mcp_servers()
    person = _json(_claude_json())
    found: dict[tuple[str, str], FoundServer] = {}
    for place in places:
        for one in _servers(place, person):
            found.setdefault((one.folder, one.name), one)
    return [one for one in found.values() if not any(_is_it(e, one) for e in known)]


def _is_it(entry: dict[str, Any], found: FoundServer) -> bool:
    """Whether an entry of KT is this server: taken over before, or the same for all."""
    name, folder = str(entry.get("name")), str(entry.get("folder") or "")
    if folder and found.folder:
        same_folder = os.path.realpath(folder) == found.folder
        return same_folder and name in (found.name, *_other_names(found))
    if folder:
        return False
    if not found.folder and name == found.name:
        return True
    return all((entry.get(k) or None) == (found.entry.get(k) or None) for k in _TARGET)


def _other_names(found: FoundServer) -> Iterator[str]:
    """The names it gets when another server has its own."""
    base = f"{found.name}-{Path(found.folder).name}" if found.folder else found.name
    if found.folder:
        yield base
    yield from (f"{base}-{number}" for number in range(2, 10))


def _free_name(found: FoundServer, taken: set[str]) -> str:
    names = (found.name, *_other_names(found))
    return next(
        (name for name in names if name not in taken), f"{names[-1]}-{found.id}"
    )


# -- the files ----------------------------------------------------------


def _servers(place: str, person: dict[str, Any]) -> Iterator[FoundServer]:
    if place == _PERSON:
        yield from _of_claude(_claude_json(), person, place)
        yield from _of_codex(codex_home() / "config.toml", place)
        return
    own = _of_project(person, place)
    refused = own.get("disabledMcpjsonServers") or ()
    shared = Path(place, ".mcp.json")
    yield from _of_claude(_claude_json(), own, place)
    yield from _of_claude(shared, _json(shared), place, off=refused)
    yield from _of_codex(Path(place, ".codex", "config.toml"), place)


def _of_project(person: dict[str, Any], folder: str) -> dict[str, Any]:
    """What Claude Code keeps for one project beside the settings for all."""
    for path, own in _mapping(person.get("projects")).items():
        if os.path.normcase(os.path.realpath(path)) == os.path.normcase(folder):
            return _mapping(own)
    return {}


def _of_claude(
    file: Path, data: dict[str, Any], folder: str, off: Iterable[str] = ()
) -> Iterator[FoundServer]:
    for name, raw in _mapping(data.get("mcpServers")).items():
        raw = _mapping(raw)
        kind = str(raw.get("type") or ("http" if raw.get("url") else "stdio"))
        why_not = "" if kind in _TRANSPORTS else f"transport {kind}"
        if raw.get("headersHelper"):
            why_not = "headersHelper"
        entry = {
            "transport": _TRANSPORTS.get(kind, kind),
            "command": raw.get("command") or "",
            "args": raw.get("args") or [],
            "env": raw.get("env") or {},
            "url": raw.get("url") or "",
            "headers": raw.get("headers") or {},
        }
        entry = _each_text(entry, lambda text: _variables(text, folder))
        yield FoundServer(
            str(name), file, folder, _whole(entry, folder), name in off, why_not
        )


def _of_codex(file: Path, folder: str) -> Iterator[FoundServer]:
    for name, raw in _mapping(_toml(file).get("mcp_servers")).items():
        raw = _mapping(raw)
        env = {**_mapping(raw.get("env"))}
        for variable in raw.get("env_vars") or ():
            named = variable.get("name") if isinstance(variable, dict) else variable
            env.setdefault(str(named), f"${{{named}}}")
        headers = {**_mapping(raw.get("http_headers"))}
        for header, variable in _mapping(raw.get("env_http_headers")).items():
            headers[header] = f"${{{variable}}}"
        if token := raw.get("bearer_token_env_var"):
            headers["Authorization"] = f"Bearer ${{{token}}}"
        entry = {
            "transport": "streamable_http" if raw.get("url") else "stdio",
            "command": raw.get("command") or "",
            "args": raw.get("args") or [],
            "env": env,
            "url": raw.get("url") or "",
            "headers": headers,
        }
        if raw.get("startup_timeout_sec"):
            entry["connect_timeout"] = raw["startup_timeout_sec"]
        if raw.get("cwd"):
            entry["cwd"] = os.path.join(folder, os.path.expanduser(str(raw["cwd"])))
        yield FoundServer(
            str(name),
            file,
            folder,
            _whole(entry, folder),
            off=raw.get("enabled") is False,
            left_out=tuple(key for key in _LEFT_OUT if raw.get(key)),
        )


def _whole(entry: dict[str, Any], folder: str) -> dict[str, Any]:
    """An entry of the registry: its texts as texts, and its folder if it has one."""
    entry = {
        **entry,
        "args": [str(one) for one in entry["args"]],
        "env": {str(k): str(v) for k, v in entry["env"].items()},
        "headers": {str(k): str(v) for k, v in entry["headers"].items()},
    }
    return {**entry, "folder": folder} if folder else entry


def _each_text(value: Any, change: Callable[[str], str]) -> Any:
    if isinstance(value, str):
        return change(value)
    if isinstance(value, dict):
        return {key: _each_text(one, change) for key, one in value.items()}
    if isinstance(value, list):
        return [_each_text(one, change) for one in value]
    return value


def _variables(text: str, folder: str) -> str:
    """The ``${VAR:-default}`` of Claude Code as KT writes it, the project filled in."""

    def spelled(found: re.Match[str]) -> str:
        name, default = found.groups()
        if name == _PROJECT and folder:
            return Path(folder).as_posix()
        return f"${{{name}}}" if default is None else f"${{{name}:{default}}}"

    return _VARIABLE.sub(spelled, text)


# -- what only a person can carry over ----------------------------------


def _others(place: str) -> dict[str, Any] | None:
    """The agents, hooks and rules about commands of one place, if it has any."""
    claude = claude_home() if place == _PERSON else Path(place, ".claude")
    codex = codex_home() if place == _PERSON else Path(place, ".codex")
    agents = [file.stem for file in _files(claude / "agents", "**/*.md")]
    agents += [file.stem for file in _files(codex / "agents", "*.toml")]
    hooks = _hooks(_json(codex / "hooks.json")) + _hooks(_toml(codex / "config.toml"))
    rules = 0
    for name in ("settings.json", "settings.local.json"):
        settings = _json(claude / name)
        hooks += _hooks(settings)
        allowed = _mapping(settings.get("permissions"))
        rules += sum(len(allowed.get(key) or ()) for key in ("allow", "ask", "deny"))
    if not (agents or hooks or rules):
        return None
    return {"folder": place, "agents": agents, "hooks": hooks, "rules": rules}


def _hooks(settings: dict[str, Any]) -> int:
    """How many commands the hooks of a settings file run."""
    groups = [
        group
        for listed in _mapping(settings.get("hooks")).values()
        if isinstance(listed, list)
        for group in listed
    ]
    return sum(len(_mapping(group).get("hooks") or ()) for group in groups)


# -- reading ------------------------------------------------------------


def _claude_json() -> Path:
    """The file with the servers a user gave Claude Code themself."""
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        return claude_home() / ".claude.json"
    return Path.home() / ".claude.json"


def _json(file: Path) -> dict[str, Any]:
    return _read(file, json.loads)


def _toml(file: Path) -> dict[str, Any]:
    return _read(file, tomllib.loads)


def _read(file: Path, parse: Callable[[str], Any]) -> dict[str, Any]:
    """The mapping in ``file``; empty without one and for a file that has a mistake."""
    try:
        return _mapping(parse(file.read_text(encoding="utf-8-sig")))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError) as exc:
        # The reason may quote the file, which can hold keys.
        logger.info("Not read", path=str(file), error=type(exc).__name__)
        return {}


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _files(folder: Path, pattern: str) -> list[Path]:
    try:
        return sorted(folder.glob(pattern))
    except OSError:
        return []


def _address(entry: dict[str, Any]) -> str:
    """The address of a server without what may sign in to it."""
    try:
        parts = urlsplit(str(entry.get("url") or ""))
    except ValueError:
        return ""
    host = parts.netloc.rpartition("@")[2]
    return f"{parts.scheme}://{host}{parts.path}" if host else ""


__all__ = ["FoundServer", "find", "take_over"]
