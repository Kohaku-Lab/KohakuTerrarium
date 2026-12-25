"""An MCP server as the fields of a form, a line of text each."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.config.mcp_shapes import known_entry, line_of, words_of
from kohakuterrarium.mcp.entry.pasted import Blank, read_pasted
from kohakuterrarium.mcp.transports import choice_for_transport
from kohakuterrarium.studio.identity.mcp.servers import (
    read_global_mcp_servers,
    save_servers,
)

PROGRAM_FIELDS = ("command", "args", "env", "cwd")
ADDRESS_FIELDS = ("url", "headers")
_SEPARATORS = {"env": "=", "headers": ":"}


def fields_of(server: dict[str, Any]) -> dict[str, str]:
    """What the fields show for ``server``; several values of one are quoted words."""
    shown = {key: str(server.get(key) or "") for key in ("name", "command", "url")}
    shown |= {key: str(server.get(key) or "") for key in ("cwd", "connect_timeout")}
    shown["transport"] = choice_for_transport(server.get("transport"))
    shown["args"] = line_of(map(str, server.get("args") or []))
    for key, separator in _SEPARATORS.items():
        between = separator if key == "env" else f"{separator} "
        pairs = (server.get(key) or {}).items()
        shown[key] = line_of(f"{name}{between}{value}" for name, value in pairs)
    return shown


def server_from(fields: dict[str, str]) -> dict[str, Any]:
    """The server that the fields describe; those of the other kind count as empty.

    A number of seconds that is none, and a variable or header without a value, raise
    ``ValueError``.
    """
    text = {key: str(value or "").strip() for key, value in fields.items()}
    is_program = text.get("transport", "stdio") == "stdio"
    for key in ADDRESS_FIELDS if is_program else PROGRAM_FIELDS:
        text[key] = ""
    args = words_of(text.get("args", ""))
    command = {"command": text.get("command", "")}
    if not args:
        # The whole line of a README may stand in the field of the program.
        command = known_entry(command)
    return {
        "name": text.get("name", ""),
        "transport": text.get("transport") or "stdio",
        "command": command["command"],
        "args": args or command.get("args") or [],
        "env": _pairs(text.get("env", ""), "env"),
        "url": text.get("url", ""),
        "headers": _pairs(text.get("headers", ""), "headers"),
        "cwd": text.get("cwd", ""),
        "connect_timeout": (
            float(text["connect_timeout"]) if text.get("connect_timeout") else None
        ),
    }


def _pairs(line: str, key: str) -> dict[str, str]:
    separator = _SEPARATORS[key]
    pairs = {}
    for word in words_of(line):
        name, found, value = word.partition(separator)
        if not found or not name.strip():
            raise ValueError(f"{word!r} is not NAME{separator}value")
        pairs[name.strip()] = value.strip() if key == "headers" else value
    return pairs


@dataclass(frozen=True)
class Offer:
    """The servers of a pasted text with the places that are still to be filled in."""

    servers: list[dict[str, Any]]
    blanks: list[Blank]

    def filled(self, values: Sequence[str]) -> list[dict[str, Any]]:
        """The servers with a value for each blank; an empty one leaves it as it is."""
        servers = {one["name"]: dict(one) for one in self.servers}
        for blank, value in zip(self.blanks, values, strict=True):
            if not value:
                continue
            server = servers[blank.server]
            match blank.field:
                case "args":
                    args = list(server["args"])
                    args[int(blank.key)] = value
                    server["args"] = args
                case "env" | "headers":
                    server[blank.field] = {**server[blank.field], blank.key: value}
                case _:
                    server[blank.field] = value
        return list(servers.values())


def offered(text: str) -> Offer:
    """Read a pasted text; ``MCPConfigError`` says what is wrong with it."""
    pasted = read_pasted(text)
    return Offer(pasted.servers, pasted.blanks)


def save_all(servers: list[dict[str, Any]], instead_of: str = "") -> None:
    """Save ``servers``; each takes the place of its name, and of ``instead_of``."""
    names = {instead_of, *(one["name"] for one in servers)}
    kept = [one for one in read_global_mcp_servers() if one.get("name") not in names]
    save_servers([*kept, *servers])


__all__ = [
    "ADDRESS_FIELDS",
    "PROGRAM_FIELDS",
    "Offer",
    "fields_of",
    "offered",
    "save_all",
    "server_from",
]
