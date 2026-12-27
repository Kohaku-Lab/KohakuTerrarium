"""The shapes in which other programs write MCP servers, read as entries of KT.

Claude, Cursor and Windsurf write ``{"mcpServers": {name: {...}}}``, VS Code
``{"servers": {...}}``, Zed ``context_servers``, Codex ``mcp_servers`` and opencode
``{"mcp": {...}}``. Their entries differ in the names of a few keys.
"""

import re
import shlex
from collections.abc import Iterable
from typing import Any

# The key under which a whole config holds its servers.
TABLES = ("mcpServers", "mcp_servers", "servers", "context_servers")

_URLS = ("serverUrl", "httpUrl", "uri", "endpoint")
_KINDS = {
    "local": "stdio",
    "http": "streamable_http",
    "remote": "streamable_http",
    "streamable-http": "streamable_http",
    "streamablehttp": "streamable_http",
}
_LINE = re.compile(r"[\w.-]+\s+\S")


def is_entry(value: Any) -> bool:
    """Whether ``value`` describes one server."""
    return isinstance(value, dict) and any(
        value.get(key) for key in ("command", "url", *_URLS)
    )


def server_entries(value: Any) -> list[Any] | None:
    """The entries of a list or of a mapping from names; None for anything else.

    A mapping may also be a whole config that holds them under one of :data:`TABLES`.
    """
    if isinstance(value, list):
        return [known_entry(one) if isinstance(one, dict) else one for one in value]
    if not isinstance(value, dict):
        return None
    for key in TABLES:
        if isinstance(value.get(key), (dict, list)):
            return server_entries(value[key])
    if not all(isinstance(one, dict) for one in value.values()):
        return None
    return [known_entry({**one, "name": name}) for name, one in value.items()]


def known_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """``entry`` with the keys of KT; what is written so already stays as it is."""
    found = dict(entry)
    _take_command(found)
    for key in _URLS:
        if (url := found.pop(key, None)) and not found.get("url"):
            found["url"] = url
    if "environment" in found:
        found.setdefault("env", found.pop("environment"))
    _take_headers(found)
    if "startup_timeout_sec" in found:
        found.setdefault("connect_timeout", found.pop("startup_timeout_sec"))
    if (off := found.pop("disabled", None)) is not None:
        found.setdefault("enabled", off is not True)
    kind = found.pop("type", None)
    if not found.get("transport"):
        if isinstance(kind, str) and kind:
            found["transport"] = _KINDS.get(kind.lower(), kind)
        elif found.get("url") and not found.get("command"):
            found["transport"] = "streamable_http"
    return found


def _take_command(found: dict[str, Any]) -> None:
    """Take apart a command that is a list, a mapping, or a whole line."""
    command = found.get("command")
    if isinstance(command, dict):
        found["command"] = command.get("path") or ""
        found.setdefault("args", command.get("args") or [])
        found.setdefault("env", command.get("env") or {})
    elif isinstance(command, list) and command:
        found["command"] = command[0]
        found["args"] = [*command[1:], *(found.get("args") or [])]
    elif isinstance(command, str) and not found.get("args") and _LINE.match(command):
        found["command"], *found["args"] = words_of(command)


def _take_headers(found: dict[str, Any]) -> None:
    if "http_headers" in found:
        found.setdefault("headers", found.pop("http_headers"))
    if variable := found.pop("bearer_token_env_var", None):
        bearer = {"Authorization": f"Bearer ${{{variable}}}"}
        found["headers"] = {**bearer, **(found.get("headers") or {})}


def words_of(line: str) -> list[str]:
    """The words of a command line; a backslash is an ordinary character."""
    lexer = shlex.shlex(line, posix=True, punctuation_chars=False)
    lexer.whitespace_split = True
    lexer.commenters = ""
    lexer.escape = ""
    try:
        return list(lexer)
    except ValueError:
        return line.split()


def line_of(words: Iterable[str]) -> str:
    """The command line that :func:`words_of` reads as ``words``."""
    return " ".join(_quoted(word) for word in words)


def _quoted(word: str) -> str:
    if word and not re.search(r"[\s\"']", word):
        return word
    if '"' not in word:
        return f'"{word}"'
    if "'" not in word:
        return f"'{word}'"
    return "'\"'".join(f'"{part}"' for part in word.split('"'))


__all__ = [
    "TABLES",
    "is_entry",
    "known_entry",
    "line_of",
    "server_entries",
    "words_of",
]
