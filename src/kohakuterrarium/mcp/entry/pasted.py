"""Reads what the README of an MCP server tells people to paste somewhere else.

That is the JSON for Claude, Cursor or VS Code, the TOML of Codex, a command such as
``npx -y @playwright/mcp`` or ``claude mcp add ...``, or only an address.
"""

import json
import os
import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlsplit

import yaml

from kohakuterrarium.core.config.mcp_shapes import (
    TABLES,
    is_entry,
    known_entry,
    server_entries,
    words_of,
)
from kohakuterrarium.core.config.secrets.fields import names_secret
from kohakuterrarium.errors import MCPConfigError

try:
    import tomllib
except ImportError:  # Python 3.10
    tomllib = None

_FIELDS = "name transport command args env url headers cwd connect_timeout".split()
_FENCE = re.compile(r"```[\w-]*\n(.*?)```", re.DOTALL)
_COMMENT = re.compile(r'("(?:[^"\\]|\\.)*")|//[^\n]*|/\*.*?\*/', re.DOTALL)
_LAST_COMMA = re.compile(r'("(?:[^"\\]|\\.)*")|,(?=\s*[}\]])')
_CURLY = str.maketrans({"\u201c": '"', "\u201d": '"', "\u00a0": " "})
_TOML = re.compile(r"^\s*\[[\w.\"'@/-]+\]\s*$", re.MULTILINE)
_ADDRESS = re.compile(r"https?://\S+", re.IGNORECASE)
_SET = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_PROMPT = re.compile(r"^(?:\$|>|PS [^>]*>)\s+")
_NEXT_LINE = re.compile(r"\s*(?:\\|\^|`)\r?\n\s*")

# What stands where the user has to write something of their own.
_BLANK = re.compile(
    r"<[^<>\n]+>|\$\{input:[^}]*\}|\byour?[-_ ]\w+|\bpath/to\b|/Users/(?:username|you)\b"
    r"|[\\/]username\b|^\s*(?:x{3,}|\.{3}|\*{3,}|replace[-_]?me|change[-_]?me|todo)\s*$",
    re.IGNORECASE,
)
_SAID_ELSEWHERE = (
    (re.compile(r"\$\{env:(\w+)\}"), r"${\1}"),
    (re.compile(r"\$\{(\w+):-([^}]*)\}"), r"${\1:\2}"),
    (re.compile(r"\$\{(?:workspaceFolder|workspaceRoot)(?::[^}]*)?\}"), "."),
)

_ADDS = {"claude", "codex", "gemini", "qwen", "kt"}
_ADD_WITH_VALUE = {
    **dict.fromkeys(("-t", "--transport", "--type"), "transport"),
    **dict.fromkeys(("-e", "--env"), "env"),
    **dict.fromkeys(("-H", "--header"), "headers"),
    "--url": "url",
    "--bearer-token-env-var": "bearer_token_env_var",
    **dict.fromkeys(("-s", "--scope", "--timeout", "--description"), ""),
}

# What the first arguments of a program that fetches another one may take a value for.
_RUN_WITH_VALUE = {
    *("-p", "--package", "--from", "--with", "--python", "--directory", "--project"),
    *("-e", "--env", "-v", "--volume", "--mount", "--name", "--network", "--env-file"),
}
_RUNNERS = {"npx", "bunx", "uvx", "uv", "docker", "podman", "pipx", "node", "deno"}
_RUNNERS |= {"python", "python3", "py", "pnpm", "yarn", "bun", "cmd", "npm"}
_RUN_WORDS = {"run", "exec", "dlx", "tool", "/c"}
_AROUND_NAME = re.compile(
    r"^(?:mcp[-_]server[-_]|server[-_]|mcp[-_])|(?:[-_]mcp[-_]server|[-_]mcp|[-_]server)$"
)

# The first word of a line that starts or adds a server.
PROGRAMS = frozenset({*_RUNNERS, *_ADDS, "code", "cursor"})

NOTHING_READ = (
    "No MCP server is described here. Paste the JSON that the server's README gives for "
    "Claude, Cursor or VS Code, its command (npx -y some-server), or its address."
)


# ``ODD_KEY`` or ``<your key>``: what is left to fill in there is a key.
_A_KEY = re.compile(r"(?<![a-z])keys?[^a-z]*$", re.IGNORECASE)


@dataclass(frozen=True)
class Blank:
    """A place where the README leaves something to fill in."""

    server: str
    field: str  # "args", "env", "headers", "url" or "command"
    key: str  # the name of the variable or header, or the number of the argument
    value: str

    @property
    def secret(self) -> bool:
        """Whether a key or a login belongs there: by its name, or by what stands there."""
        said = (self.key, self.value)
        return any(names_secret(one) or _A_KEY.search(one) for one in said)


@dataclass(frozen=True)
class Pasted:
    """The servers found in a text, and what is still to be filled in."""

    servers: list[dict[str, Any]] = field(default_factory=list)
    blanks: list[Blank] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        blanks = [{**asdict(one), "secret": one.secret} for one in self.blanks]
        return {"servers": self.servers, "blanks": blanks}


def read_pasted(text: str) -> Pasted:
    """The servers that ``text`` describes, as entries of the registry.

    Raises :class:`MCPConfigError` when there is none, or for JSON with a mistake.
    """
    text = _FENCE.sub(r"\1", str(text or "").translate(_CURLY)).strip()
    if not text:
        raise MCPConfigError(NOTHING_READ)
    found = [_entry_of_kt(one) for one in _found_in(text)]
    if not found:
        raise MCPConfigError(NOTHING_READ)
    return Pasted(found, [blank for one in found for blank in _blanks(one)])


def _found_in(text: str) -> list[dict[str, Any]]:
    line = _PROMPT.sub("", _NEXT_LINE.sub(" ", text))
    words = [] if "\n" in line else words_of(line)
    if len(words) > 1 and words[0] in {*_ADDS, "code", "cursor"}:
        return _added(words)
    if _ADDRESS.fullmatch(line):
        return [{"url": line}]
    if "{" in text or text.startswith('"'):
        return _in_yaml(text) or _in_data(_json(text))
    if _TOML.search(text):
        return _in_data(_toml(text))
    if words:
        return [_of_command(words)]
    return _in_yaml(text)


def _in_yaml(text: str) -> list[dict[str, Any]]:
    try:
        return _in_data(yaml.safe_load(text))
    except yaml.YAMLError:
        return []


def _json(text: str) -> Any:
    """The JSON in ``text``, which may have comments, last commas or no outer braces."""
    begin, end = text.find("{"), text.rfind("}") + 1 or len(text)
    head = text[: max(begin, 0)].rstrip()
    inner = head.endswith(":") and head.count('"') >= 2
    text = f"{{{text[text.find(chr(34)) :]}}}" if inner else text[begin:end]
    if inner and text.count("{") < text.count("}"):
        text = text[: text.rfind("}")]
    text = _COMMENT.sub(lambda match: match.group(1) or "", text)
    text = _LAST_COMMA.sub(lambda match: match.group(1) or "", text)
    try:
        return json.loads(text, strict=False)
    except json.JSONDecodeError as e:
        raise MCPConfigError(
            f"This JSON has a mistake in line {e.lineno}, column {e.colno}: {e.msg}"
        ) from e


def _toml(text: str) -> Any:
    if tomllib is None:
        raise MCPConfigError("TOML can only be read with Python 3.11 or newer")
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise MCPConfigError(f"This TOML has a mistake: {e}") from e


def _in_data(data: Any) -> list[dict[str, Any]]:
    """The entries somewhere in parsed settings."""
    if is_entry(data):
        return [data]
    if isinstance(data, list):
        return [one for one in data if is_entry(one)]
    if not isinstance(data, dict):
        return []
    for key in ("mcp", *TABLES):
        if isinstance(data.get(key), (dict, list)):
            return _in_data(data[key])
    named = {name: one for name, one in data.items() if is_entry(one)}
    if named:
        return server_entries(named) or []
    return [entry for one in data.values() for entry in _in_data(one)]


def _added(words: list[str]) -> list[dict[str, Any]]:
    """The server of ``claude mcp add ...`` and its like, or of ``code --add-mcp``."""
    data = next((word for word in words if word.startswith("{")), None)
    if data is not None:
        name = words[words.index(data) - 1]
        entries = _in_data(_json(data))
        named = {} if name.startswith("-") else {"name": name}
        return [{**named, **one} for one in entries]
    if "add" not in words:
        return []
    rest = words[words.index("add") + 1 :]
    entry: dict[str, Any] = {"env": {}, "headers": {}}
    plain: list[str] = []
    while rest and len(plain) < 2:
        word = rest.pop(0)
        option, _, value = word.partition("=")
        if word == "--":
            break
        if option in _ADD_WITH_VALUE:
            values = [value] if value else [rest.pop(0)] if rest else []
            _take_option(entry, _ADD_WITH_VALUE[option], values, rest)
        elif not word.startswith("-"):
            plain.append(word)
    line = [*plain[1:], *rest]
    if line and line[0] == "--":
        line = line[1:]
    if not plain or not (line or entry.get("url")):
        return []
    entry["name"] = plain[0]
    if line and _ADDRESS.fullmatch(line[0]):
        entry["url"] = line[0]
        _take_trailing(entry, line[1:])
    elif line:
        entry["command"], entry["args"] = line[0], line[1:]
        if entry.get("transport") != "stdio":
            entry.pop("transport", None)
    return [entry]


def _take_trailing(entry: dict[str, Any], rest: list[str]) -> None:
    """Take the options that stand behind an address."""
    while rest:
        option, _, value = rest.pop(0).partition("=")
        if option in _ADD_WITH_VALUE:
            values = [value] if value else [rest.pop(0)] if rest else []
            _take_option(entry, _ADD_WITH_VALUE[option], values, rest)


def _take_option(
    entry: dict[str, Any], key: str, values: list[str], rest: list[str]
) -> None:
    if key == "env":
        while rest and _SET.match(rest[0]):
            values.append(rest.pop(0))
        entry["env"].update(one.split("=", 1) for one in values if "=" in one)
    elif key == "headers":
        pairs = (one.split(":", 1) for one in values if ":" in one)
        entry["headers"].update((name.strip(), said.strip()) for name, said in pairs)
    elif key == "transport" and values:
        entry["type"] = values[0]
    elif key and values:
        entry[key] = values[0]


def _of_command(words: list[str]) -> dict[str, Any]:
    env = {}
    while words and _SET.match(words[0]):
        name, value = words.pop(0).split("=", 1)
        env[name] = value
    if not words:
        return {}
    return {"command": words[0], "args": words[1:], "env": env}


def _entry_of_kt(found: dict[str, Any]) -> dict[str, Any]:
    if not is_entry(found):
        raise MCPConfigError(NOTHING_READ)
    entry = {key: _in_words_of_kt(value) for key, value in known_entry(found).items()}
    entry.setdefault("transport", "stdio")
    entry["name"] = str(entry.get("name") or _name_of(entry))
    entry["args"] = [str(one) for one in entry.get("args") or []]
    for key in ("env", "headers"):
        given = entry.get(key)
        given = given if isinstance(given, dict) else {}
        entry[key] = {str(name): _as_text(value) for name, value in given.items()}
    return {key: entry[key] for key in _FIELDS if entry.get(key) not in (None, "")}


def _as_text(value: Any) -> str:
    if isinstance(value, bool):
        return str(value).lower()
    return "" if value is None else str(value)


def _in_words_of_kt(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _in_words_of_kt(one) for key, one in value.items()}
    if isinstance(value, list):
        return [_in_words_of_kt(one) for one in value]
    if isinstance(value, str):
        for pattern, ours in _SAID_ELSEWHERE:
            value = pattern.sub(ours, value)
        return value.replace("${userHome}", os.path.expanduser("~"))
    return value


def _blanks(entry: dict[str, Any]) -> Iterator[Blank]:
    name = entry["name"]
    for key in ("command", "url"):
        if _BLANK.search(value := str(entry.get(key) or "")):
            yield Blank(name, key, "", value)
    for at, value in enumerate(entry["args"]):
        if _BLANK.search(value):
            yield Blank(name, "args", str(at), value)
    for key in ("env", "headers"):
        for variable, value in entry[key].items():
            if not value.strip() or _BLANK.search(value):
                yield Blank(name, key, variable, value)


def _name_of(entry: dict[str, Any]) -> str:
    """A short name for a server that the text does not name."""
    if url := entry.get("url"):
        host = (urlsplit(str(url)).hostname or "").split(".")
        host = [part for part in host if part not in ("mcp", "api", "www")]
        return (
            host[-2] if len(host) > 1 and not host[-1].isdigit() else ""
        ) or "server"
    words = [str(entry["command"]), *map(str, entry.get("args") or [])]
    package = words[0] if _program(words[0]) not in _RUNNERS else ""
    rest = words[2:] if words[:2] == ["bun", "x"] else words[1:]
    while rest and not package:
        word = rest.pop(0)
        if word == "-m" and rest:
            package = rest.pop(0)
        elif word in _RUN_WITH_VALUE and rest:
            rest.pop(0)
        elif not (
            word.startswith("-") or word in _RUN_WORDS or _program(word) in _RUNNERS
        ):
            package = word
    return _short(package) or "server"


def _program(word: str) -> str:
    name = PurePosixPath(word.replace("\\", "/")).name.lower()
    return re.sub(r"\.(?:exe|cmd|bat)$", "", name)


def _short(package: str) -> str:
    """``filesystem`` for ``@modelcontextprotocol/server-filesystem@latest``."""
    *before, last = package.replace("\\", "/").rstrip("/").split("/")
    last = re.sub(r"(?<=.)(?:@|==|:|\[).*$", "", last)
    last = re.sub(r"\.(?:py|js|mjs|cjs|ts|exe|cmd|bat|sh)$", "", last)
    short = _AROUND_NAME.sub("", _AROUND_NAME.sub("", last))
    if short in ("", "mcp", "server", "index", "main", "dist", "build"):
        outer = [one for one in before if one not in ("dist", "build", "src", ".", "")]
        short = _AROUND_NAME.sub("", outer[-1].lstrip("@")) if outer else short
    return short


__all__ = ["NOTHING_READ", "Blank", "Pasted", "read_pasted"]
