"""Bounded text, pagination, and keyword ranking helpers for MCP discovery."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

DEFAULT_LIST_LIMIT = 50
MAX_LIST_LIMIT = 200
MAX_LINE_CHARS = 200
MAX_SERVER_NAME_CHARS = 80
MAX_SERVER_SUMMARY_CHARS = 120
MAX_SERVER_INSTRUCTIONS_CHARS = 4000
# Room for the tool names of one server in the prompt.
MAX_TOOL_NAMES_CHARS = 400

# Words of a question that say nothing about a tool.
_FILLING = frozenset(
    "a an the of on in at to for from by with and or is it this that my some any into "
    "all do how use using please can you want need get me".split()
)


@dataclass(frozen=True)
class MCPToolHit:
    """One matching MCP tool with its server and ranking position."""

    server: str
    tool: dict[str, Any]
    rank: int
    order: int


def clamp_line(line: str, limit: int = MAX_LINE_CHARS) -> str:
    """Cap one output line to ``limit`` characters."""
    if len(line) <= limit:
        return line
    if limit <= 3:
        return line[:limit]
    return line[: limit - 3].rstrip() + "..."


def one_line(text: Any, limit: int = MAX_LINE_CHARS) -> str:
    """Collapse whitespace in ``text`` to one bounded line."""
    if text is None:
        return ""
    return clamp_line(" ".join(str(text).split()), limit)


def first_nonempty_line(text: Any, limit: int = MAX_LINE_CHARS) -> str:
    """The first line of ``text`` that says something, flattened and capped.

    A heading is only taken when nothing else is there.
    """
    lines = [" ".join(line.split()) for line in str(text or "").splitlines()]
    lines = [line for line in lines if line.strip("#-=*_ ")]
    said = next((line for line in lines if not line.startswith("#")), None)
    if said is None:
        said = lines[0].lstrip("# ") if lines else ""
    return clamp_line(said, limit)


def tool_names(tools: list[dict[str, Any]], limit: int = MAX_TOOL_NAMES_CHARS) -> str:
    """How many tools a server has and as many of their names as fit."""
    names = [one_line(tool.get("name")) for tool in tools]
    shown: list[str] = []
    room = limit
    for name in names:
        room -= len(name) + 2
        if room < 0:
            break
        shown.append(name)
    hidden = len(names) - len(shown)
    count = f"{len(names)} tool{'' if len(names) == 1 else 's'}"
    if not shown:
        return count
    return f"{count}: {', '.join(shown)}" + (f", ... {hidden} more" if hidden else "")


def server_instructions(text: Any, limit: int = MAX_SERVER_INSTRUCTIONS_CHARS) -> str:
    """Return server instructions capped at ``limit`` with a truncation marker."""
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    hidden = len(text) - limit
    return (
        f"{text[:limit]}\n"
        f"[... {hidden} more characters of server instructions truncated]"
    )


def parse_page(args: dict[str, Any]) -> tuple[int, int]:
    """Resolve ``offset`` (default 0) and ``limit`` (default 50, max 200)."""
    offset = _int_arg(args.get("offset"), 0)
    limit = _int_arg(args.get("limit"), DEFAULT_LIST_LIMIT)
    return max(0, offset), min(MAX_LIST_LIMIT, max(1, limit))


def _int_arg(value: Any, default: int) -> int:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def search_tools(
    servers: list[dict[str, Any]],
    query: str,
    *,
    server: str | None = None,
) -> list[MCPToolHit]:
    """Return connected-server tools matching every query word, ranked.

    When no tool has all of them, those that match some words, the most words first.
    """
    terms = [term.casefold() for term in query.split()]
    if not terms:
        return []
    hits = _with_every_word(servers, terms, server)
    return hits or _with_some_words(servers, terms, server)


def _tools_in(
    servers: list[dict[str, Any]], server: str | None
) -> Iterator[tuple[str, dict[str, Any], str, str]]:
    """Each tool of the connected servers with its server, name and description."""
    for srv in servers:
        server_name = str(srv.get("name") or "")
        if server and server_name != server:
            continue
        if srv.get("status", "connected") != "connected":
            continue
        for tool in srv.get("tools") or []:
            name = str(tool.get("name") or "")
            yield server_name, tool, name, str(tool.get("description") or "")


def _with_some_words(
    servers: list[dict[str, Any]], terms: list[str], server: str | None
) -> list[MCPToolHit]:
    words = {re.sub(r"\W+", "", term) for term in terms}
    words = {_stem(word) for word in words if len(word) > 1} - _FILLING - {""}
    hits = []
    for order, (server_name, tool, name, about) in enumerate(
        _tools_in(servers, server)
    ):
        in_name = {word for word in words if word in name.casefold()}
        about = f"{server_name}\n{about}".casefold()
        found = in_name | {word for word in words if word in about}
        if found:
            rank = -(2 * len(found) + len(in_name))
            hits.append(MCPToolHit(server_name, tool, rank, order))
    hits.sort(key=lambda hit: (hit.rank, hit.order))
    return hits


def _stem(word: str) -> str:
    """``word`` without an English ending, so that it is found in its other forms."""
    for ending in ("ing", "es", "ed", "s"):
        if word.isascii() and word.endswith(ending) and len(word) - len(ending) >= 4:
            return word[: -len(ending)]
    return word


def _with_every_word(
    servers: list[dict[str, Any]], terms: list[str], server: str | None
) -> list[MCPToolHit]:
    query_cf = " ".join(terms)
    hits: list[MCPToolHit] = []
    for order, (server_name, tool, name, about) in enumerate(
        _tools_in(servers, server)
    ):
        haystack = "\n".join((server_name, name, about)).casefold()
        if all(term in haystack for term in terms):
            rank = _name_rank(name, query_cf, terms)
            hits.append(MCPToolHit(server_name, tool, rank, order))
    hits.sort(key=lambda hit: (hit.rank, hit.order))
    return hits


def _name_rank(name: str, query_cf: str, terms: list[str]) -> int:
    name_cf = name.casefold()
    if not name_cf:
        return 5
    if name_cf == query_cf:
        return 0
    if name_cf in terms:
        return 1
    if name_cf.startswith(query_cf):
        return 2
    if any(name_cf.startswith(term) for term in terms):
        return 3
    if any(term in name_cf for term in terms):
        return 4
    return 5
