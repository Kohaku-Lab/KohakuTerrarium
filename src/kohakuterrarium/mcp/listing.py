"""Bounded text, pagination, and keyword ranking helpers for MCP discovery."""

from dataclasses import dataclass
from typing import Any

DEFAULT_LIST_LIMIT = 10
MAX_LIST_LIMIT = 50
MAX_LINE_CHARS = 200
MAX_SERVER_NAME_CHARS = 80
MAX_SERVER_SUMMARY_CHARS = 120
MAX_SERVER_INSTRUCTIONS_CHARS = 4000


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
    """Return the first non-empty line of ``text``, flattened and capped."""
    if not text:
        return ""
    for line in str(text).splitlines():
        flat = " ".join(line.split())
        if flat:
            return clamp_line(flat, limit)
    return ""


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
    """Resolve ``offset`` (default 0) and ``limit`` (default 10, max 50)."""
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
    """Return connected-server tools matching every query word, ranked."""
    terms = [term.casefold() for term in query.split()]
    if not terms:
        return []
    query_cf = " ".join(terms)
    hits: list[MCPToolHit] = []
    order = 0
    for srv in servers:
        server_name = str(srv.get("name") or "")
        if server and server_name != server:
            continue
        if srv.get("status", "connected") != "connected":
            continue
        for tool in srv.get("tools") or []:
            current = order
            order += 1
            name = str(tool.get("name") or "")
            description = str(tool.get("description") or "")
            haystack = "\n".join((server_name, name, description)).casefold()
            if not all(term in haystack for term in terms):
                continue
            hits.append(
                MCPToolHit(
                    server=server_name,
                    tool=tool,
                    rank=_name_rank(name, query_cf, terms),
                    order=current,
                )
            )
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
