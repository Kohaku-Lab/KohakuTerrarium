"""Search session history tool: find earlier events and read around them.

Model work stays outside the live store's serialized database executor.
"""

import asyncio
import re
from typing import Any

from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.session.search.async_search import (
    LiveHistoryIndex,
    live_history_for_store,
)
from kohakuterrarium.session.search.brief import excerpt, one_line
from kohakuterrarium.session.search.embedding import create_embedder
from kohakuterrarium.session.search.navigation import (
    MAX_WINDOW_SIDE,
    ContextEvent,
    ContextWindow,
    NavigationError,
)
from kohakuterrarium.session.search.query import match_position
from kohakuterrarium.session.search.results import HistoryFilter, SearchResult

# Shown of one hit: a message or a full tool output, and the part of a tool
# output around the match.
RESULT_CHARS = 2000
EXCERPT_CHARS = 300
MAX_RESULTS = 50
_ROUNDS = re.compile(r"\s*(\d+)?\s*(-)?\s*(\d+)?\s*\Z")
_BRIEF_TYPES = ("tool_call", "tool_result", "subagent")


def _record_name(context: ToolContext) -> str:
    """The name the calling creature's events are kept under."""
    config = getattr(context.agent, "config", None)
    return getattr(config, "name", "") or context.agent_name or "agent"


def _round_range(value: Any) -> tuple[int | None, int | None]:
    """First and last round of ``"7"``, ``"5-9"``, ``"5-"`` or ``"-9"``."""
    if value in (None, ""):
        return None, None
    found = _ROUNDS.match(str(value))
    if found is None or not (found[1] or found[3]):
        raise ValueError('rounds must look like "7", "5-9", "5-" or "-9"')
    first, last = (int(part) if part else None for part in (found[1], found[3]))
    return (first, last) if found[2] else (first, first)


def _window_side(args: dict[str, Any], name: str, default: int) -> int:
    side = args.get(name, default)
    if type(side) is not int or not 0 <= side <= MAX_WINDOW_SIDE:
        raise NavigationError(
            "INVALID_WINDOW", f"before/after must be 0..{MAX_WINDOW_SIDE}"
        )
    return side


@register_builtin("search_history")
class SearchHistoryTool(BaseTool):
    """Search recorded session events by keyword or semantic similarity."""

    needs_context = True

    @property
    def tool_name(self) -> str:
        return "search_history"

    @property
    def description(self) -> str:
        return (
            "Search what this session said and did before, with the events around "
            "each hit. Use it when an earlier detail left your context. "
            "Not for files - use grep."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(self, args: dict[str, Any], **kwargs: Any) -> ToolResult:
        query = args.get("query", "")
        anchor = args.get("anchor", "")
        if bool(query) == bool(anchor):
            return ToolResult(
                error="Provide exactly one of query or anchor in search_history."
            )

        scope = args.get("scope", "selected")
        if scope not in ("selected", "raw"):
            return ToolResult(error="INVALID_SCOPE: scope must be selected or raw")
        if query and scope == "raw":
            return ToolResult(error="INVALID_SCOPE: raw scope requires an anchor")

        context: ToolContext | None = kwargs.get("context")
        if not context:
            return ToolResult(error="No context available (session not attached)")
        history = await self._get_history(context)
        if history is None:
            return ToolResult(
                error="Session history not available: no session store attached."
            )
        try:
            if anchor:
                return await self._read(history, anchor, scope, args)
            return await self._search(history, query, args, context)
        except NavigationError as exc:
            return ToolResult(error=f"{exc.code}: {exc}")
        except Exception as e:
            return ToolResult(error=f"Search failed: {str(e) or type(e).__name__}")

    async def _read(
        self, history: Any, anchor: str, scope: str, args: dict[str, Any]
    ) -> ToolResult:
        """Show the events around an anchor."""
        if not isinstance(history, LiveHistoryIndex):
            return ToolResult(error="Anchors require an attached live session.")
        window = await history.read_context(
            anchor,
            before=_window_side(args, "before", 3),
            after=_window_side(args, "after", 3),
            offset=args.get("offset"),
            scope=scope,
        )
        output = self._format_window(window, full=bool(args.get("full")))
        return ToolResult(output=output, exit_code=0)

    async def _search(
        self, history: Any, query: str, args: dict[str, Any], context: ToolContext
    ) -> ToolResult:
        """Show the best hits for a query, each with its neighbours."""
        mode = args.get("mode", "auto")
        k = min(max(int(args.get("k", 5)), 1), MAX_RESULTS)
        before = _window_side(args, "before", 1)
        after = _window_side(args, "after", 1)
        first_round, last_round = _round_range(args.get("rounds"))
        wanted = HistoryFilter.of(
            agent=args.get("agent"),
            types=args.get("types"),
            tool=args.get("tool"),
            first_round=first_round,
            last_round=last_round,
        )
        windows: list[ContextWindow | None] = []
        if isinstance(history, LiveHistoryIndex):
            store = context.agent.session_store
            config = (
                await store.run(self._load_embed_config, store, context.agent)
                if mode != "fts"
                else None
            )
            hits, warning = await history.search(
                query,
                names=list(dict.fromkeys(filter(None, self._names(context, wanted)))),
                config=config,
                create_embedder=create_embedder,
                mode=mode,
                k=k,
                wanted=wanted,
            )
            try:
                await history.attach_anchors(hits, query)
            except NavigationError as exc:
                notice = f"Some hits have no anchor ({exc.code}): {exc}"
                warning = f"{warning}\n{notice}" if warning else notice
            windows = await history.surroundings(hits, before, after)
        else:
            hits = await asyncio.to_thread(
                history.search, query, mode=mode, k=k, wanted=wanted
            )
            warning = getattr(hits, "warning", None)
            windows = [None] * len(hits)

        lines = [warning, ""] if warning and hits else [warning] if warning else []
        if not hits:
            return ToolResult(
                output="\n".join([*lines, "No results found."]), exit_code=0
            )
        lines += [f"Found {len(hits)} result(s) for: {query}", ""]
        for number, (hit, window) in enumerate(zip(hits, windows), 1):
            lines += self._format_hit(
                number, hit, window, query, bool(args.get("full"))
            )
        if any(hit.anchor for hit in hits):
            lines.append(
                f'Read on around a hit: search_history(anchor="<anchor>", '
                "before=3, after=3); full=true shows tool output."
            )
        return ToolResult(output="\n".join(lines), exit_code=0)

    @staticmethod
    def _names(context: ToolContext, wanted: HistoryFilter) -> list[str]:
        """The agents whose newest events a search brings into the index."""
        return [_record_name(context), wanted.agent]

    @staticmethod
    def _format_hit(
        number: int,
        hit: SearchResult,
        window: ContextWindow | None,
        query: str,
        full: bool,
    ) -> list[str]:
        """One hit between a line for each neighbouring event."""
        header = f"#{number} [round {hit.round_num}] {hit.block_type}"
        if hit.tool_name:
            header += f":{hit.tool_name}"
        if hit.agent:
            header += f" ({hit.agent})"
        lines = [f"{header} {hit.age_str}".rstrip()]
        if hit.anchor:
            lines.append(f"anchor: {hit.anchor}")
        events = window.events if window is not None else []
        match = next((event for event in events if event.role == "match"), None)
        lines += [_neighbour(event) for event in events if event.role == "before"]
        content = hit.content
        if hit.block_type in _BRIEF_TYPES and not full:
            if match is not None and match.summary:
                lines.append(match.summary)
            position = max(0, match_position(content, query))
            if match is None or hit.block_type != "tool_call":
                lines.append(excerpt(content, position, EXCERPT_CHARS))
        elif len(content) > RESULT_CHARS:
            start = match_position(content, query)
            start = start - 120 if start >= RESULT_CHARS else 0
            shown = content[start : start + RESULT_CHARS]
            lines.append(
                f"{'...' if start else ''}{shown}... ({len(content)} chars total)"
            )
        else:
            lines.append(content)
        lines += [_neighbour(event) for event in events if event.role == "after"]
        return [*lines, ""]

    @staticmethod
    def _format_window(window: ContextWindow, *, full: bool = False) -> str:
        lines = [
            f"History ({len(window.events)} events, chronological, "
            f"scope={window.scope}):"
        ]
        if window.notice:
            lines.append(window.notice)
        if window.scope == "raw":
            lines.append("Physical history; events are not filtered by branch.")
        for event in window.events:
            header = f"[{event.role}] {event.kind}"
            if window.scope == "raw":
                turn = event.turn if type(event.turn) is int else "?"
                branch = event.branch if type(event.branch) is int else "?"
                header += f" turn={turn} branch={branch}"
            lines += [header, f"anchor: {event.anchor}"]
            if event.summary and event.role != "match" and not full:
                lines += [event.summary, ""]
                continue
            if event.summary:
                lines.append(event.summary)
            lines.append(event.content)
            if event.truncated:
                lines.append(
                    f"content_slice={event.start}:{event.end}/{event.total}"
                    f" next_offset={event.end if event.end < event.total else 'none'}"
                )
                if event.end < event.total:
                    scope_arg = ', scope="raw"' if window.scope == "raw" else ""
                    lines.append(
                        "Continue: "
                        f'search_history(anchor="{event.anchor}", '
                        f"before=0, after=0, offset={event.end}{scope_arg})"
                    )
            lines.append("")
        before = (
            "unknown" if window.has_before is None else str(window.has_before).lower()
        )
        after = "unknown" if window.has_after is None else str(window.has_after).lower()
        lines.append(f"has_before={before} has_after={after}")
        if (
            window.scope == "selected"
            and not window.notice
            and (window.has_before is None or window.has_after is None)
        ):
            lines.append(
                "Selected context is limited by the scan budget or unknown lineage; "
                'use scope="raw" to inspect physical history.'
            )
        return "\n".join(lines)

    async def _get_history(self, context: ToolContext) -> Any:
        """Return the store-owned index without initializing an embedding model."""
        session = context.session
        agent = context.agent
        if not agent or not hasattr(agent, "session_store") or not agent.session_store:
            return getattr(session, "_history_index", None)
        store = agent.session_store
        history = await store.run(live_history_for_store, store)
        if session:
            session._history_index = history
        return history

    def _load_embed_config(self, store: Any, agent: Any) -> dict[str, Any] | None:
        """Resolve embedding configuration by persistence precedence."""
        # Persisted state preserves the embedding model used by an existing index.
        try:
            saved = store.state.get("embedding_config")
            if isinstance(saved, dict):
                return saved
        except (KeyError, Exception):
            pass

        if agent and hasattr(agent, "config"):
            memory_cfg = getattr(agent.config, "memory", None)
            if isinstance(memory_cfg, dict) and "embedding" in memory_cfg:
                return memory_cfg["embedding"]

        return {"provider": "auto"}


def _neighbour(event: ContextEvent) -> str:
    """One line for an event next to a hit."""
    return f"  [{event.role}] {event.kind}: {event.summary or one_line(event.content)}"
