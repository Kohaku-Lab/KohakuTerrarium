"""CLI history commands — terminal formatters around the history search.

The actual indexing logic lives in
:mod:`kohakuterrarium.studio.sessions.search.build` (write path) and
:mod:`kohakuterrarium.studio.sessions.search.search` (read path); this
module is strictly the rich-CLI presentation layer.
"""

import argparse
import sys
from typing import Any

from kohakuterrarium.cli.run import _resolve_session
from kohakuterrarium.session.search.blocks import BLOCK_TYPES
from kohakuterrarium.session.search.embedding import BaseEmbedder, create_embedder
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.rebuild import (
    inspect_index,
    rebuild_history_index,
)
from kohakuterrarium.session.search.results import HistoryFilter
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.search.build import build_index
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def embedding_cli(
    session_query: str,
    provider: str = "model2vec",
    model: str | None = None,
    dimensions: int | None = None,
) -> int:
    """Build embeddings for a session (offline)."""
    path = _resolve_session(session_query)
    if path is None:
        print(f"Session not found: {session_query}")
        return 1

    try:
        result = build_index(
            path,
            provider=provider,
            model=model,
            dimensions=dimensions,
        )
    except Exception as e:
        print(f"Error: {e}")
        return 1

    print(f"Session: {path.name}")
    print(f"Agents: {', '.join(result['agents'])}")
    # Report the resolved provider because automatic selection may change it.
    print(
        f"Embedding: {result.get('provider', provider)}"
        + (f" ({model})" if model else "")
    )
    print()

    for agent_name, info in result["indexed_per_agent"].items():
        if info["events"] == 0:
            print(f"  {agent_name}: no events")
        else:
            print(
                f"  {agent_name}: {info['blocks']} blocks indexed ({info['events']} events)"
            )

    stats = result["stats"] or {}
    print(
        f"\nDone. FTS: {stats.get('fts_blocks', 0)} blocks, "
        f"Vector: {stats.get('vec_blocks', 0)} blocks "
        f"({stats.get('dimensions', 0)}d)"
    )
    return 0


def rebuild_index_cli(
    session_query: str,
    *,
    vectors: str = "auto",
    provider: str | None = None,
    model: str | None = None,
    dimensions: int | None = None,
    dry_run: bool = False,
) -> int:
    """Restore the Session's derived Search index without altering event history.

    Interactive users can choose how to treat existing vectors; automation
    must provide an explicit choice when semantic rows are present.
    """
    path = _resolve_session(session_query)
    if path is None:
        print(f"Session not found: {session_query}")
        return 1
    try:
        current = inspect_index(path)
        print(f"Session: {path.name}")
        print(f"Existing FTS: {current.fts_rows} indexed blocks")
        if current.vector_rows:
            print(
                "Existing vectors: "
                + ", ".join(
                    f"{count} blocks ({dims}d)" for dims, count in current.vector_rows
                )
            )
        else:
            print("Existing vectors: none")
        print("Plan: build the Search index of all agents again and compact the file.")
        print("Source history will remain unchanged; original database is backed up.")
        if dry_run:
            if current.vectors_present and vectors == "auto":
                print("Action required: choose --vectors rebuild or --vectors drop.")
            return 0

        if vectors == "auto" and current.vectors_present:
            if not sys.stdin.isatty():
                print(
                    "Existing semantic index requires a choice: "
                    "--vectors rebuild (may incur model/API cost), or "
                    "--vectors drop (disables old semantic index)."
                )
                return 1
            print(
                "Existing vectors need re-embedding for the current index "
                "format; old vectors will not be reused without proof."
            )
            choice = input("Rebuild vectors [r], drop old vectors [d], abort [Enter]? ")
            if choice.strip().lower() in ("r", "rebuild"):
                vectors = "rebuild"
            elif choice.strip().lower() in ("d", "drop"):
                vectors = "drop"
            else:
                print("Cancelled without modifying the Session.")
                return 1

        result = rebuild_history_index(
            path,
            vectors=vectors,
            provider=provider,
            model=model,
            dimensions=dimensions,
        )
        print(
            f"Rebuilt {result.fts_rows} FTS and {result.vector_rows} vector blocks "
            f"from {result.events} events across {len(result.agents)} agents."
        )
        if result.vector_policy == "drop":
            print("Old vector index explicitly disabled; re-embed later to restore it.")
        print(f"Original database backup: {result.backup}")
        print("Done. Search and Anchor metadata now use the current index format.")
        return 0
    except Exception as exc:
        # Report provider and index maintenance failures with retry guidance.
        print(f"Rebuild refused or incomplete: {exc}")
        print(
            "Check that the Session is closed and the embedding provider is "
            "available, then retry. Any existing backup is left intact."
        )
        return 1


def _search_embedder(store: SessionStore) -> BaseEmbedder | None:
    """The model a session's vectors were made with, or None when unavailable."""
    config = store.state.get("embedding_config")
    try:
        return create_embedder(
            config if isinstance(config, dict) else {"provider": "auto"}
        )
    except Exception as e:
        logger.warning(
            "Failed to create embedder for search", error=str(e), exc_info=True
        )
        return None


def search_cli(
    session_query: str,
    query: str,
    mode: str = "auto",
    agent: str | None = None,
    k: int = 10,
    types: list[str] | None = None,
    tool: str | None = None,
) -> int:
    """Search a session's history."""
    path = _resolve_session(session_query)
    if path is None:
        print(f"Session not found: {session_query}")
        return 1

    # Read-only: searching does not change when the session was last active.
    store = SessionStore.open_readonly(path)
    history = None
    try:
        wanted = HistoryFilter.of(agent=agent, types=types, tool=tool)
        history = HistoryIndex(str(path), store=store)
        if mode != "fts" and not history.has_vectors:
            if mode != "auto":
                print(
                    "No vector index found. Run 'kt embedding' first, "
                    "or use --mode fts"
                )
            if mode == "semantic":
                return 1
            mode = "fts"
        if mode != "fts" and (embedder := _search_embedder(store)) is not None:
            history.attach_embedder(embedder)
        for name in store.load_meta().get("agents", []):
            history.update(name)

        results = history.search(query, mode=mode, k=k, wanted=wanted)
        if results.warning:
            print(f"Warning: {results.warning}")

        if not results:
            print("No results found.")
            return 0

        print(f"Found {len(results)} result(s) for: {query}")
        print(f"Mode: {mode}")
        print()

        for i, r in enumerate(results, 1):
            age = r.age_str
            header = f"#{i}  [round {r.round_num}]  {r.block_type}"
            if r.tool_name:
                header += f":{r.tool_name}"
            if r.agent:
                header += f"  ({r.agent})"
            if age:
                header += f"  {age}"
            print(header)
            content = r.content
            if len(content) > 200:
                content = content[:200] + "..."
            for line in content.split("\n"):
                print(f"  {line}")
            print()

        return 0
    except Exception as e:
        print(f"Error: {e}")
        return 1
    finally:
        if history is not None:
            history.close()
        store.close()


_PROVIDERS = ("auto", "model2vec", "sentence-transformer", "api")


def _search_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("session", help="Session name/prefix or path")
    parser.add_argument("query", help="Search query")
    parser.add_argument(
        "--mode",
        choices=["fts", "semantic", "hybrid", "auto"],
        default="auto",
        help="Search mode (default: auto)",
    )
    parser.add_argument("--agent", default=None, help="Filter by agent name")
    parser.add_argument(
        "--type",
        action="append",
        choices=BLOCK_TYPES,
        default=None,
        help="Only events of this type (repeatable)",
    )
    parser.add_argument("--tool", default=None, help="Only events of this tool")
    parser.add_argument("-k", type=int, default=10, help="Max results (default: 10)")
    parser.set_defaults(
        history_action=lambda args: search_cli(
            args.session,
            args.query,
            args.mode,
            args.agent,
            args.k,
            args.type,
            args.tool,
        )
    )


def _index_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("session", help="Session name/prefix or path")
    parser.add_argument(
        "--provider",
        choices=_PROVIDERS,
        default="auto",
        help="Embedding provider (default: auto, prefers jina v5 nano)",
    )
    parser.add_argument(
        "--model", default=None, help="Model name (default: provider-dependent)"
    )
    parser.add_argument(
        "--dimensions", type=int, default=None, help="Embedding dimensions (Matryoshka)"
    )
    parser.set_defaults(
        history_action=lambda args: embedding_cli(
            args.session, args.provider, args.model, args.dimensions
        )
    )


def _rebuild_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("session", help="Session path or name/prefix")
    parser.add_argument(
        "--vectors",
        choices=["auto", "drop", "rebuild"],
        default="auto",
        help="Vector treatment: prompt when needed, drop old vectors, or re-embed",
    )
    parser.add_argument(
        "--provider",
        choices=_PROVIDERS,
        default=None,
        help="Vector rebuild provider (default: saved provider)",
    )
    parser.add_argument("--model", default=None)
    parser.add_argument("--dimensions", type=int, default=None)
    parser.add_argument(
        "--dry-run", action="store_true", help="Inspect the plan without changes"
    )
    parser.set_defaults(
        history_action=lambda args: rebuild_index_cli(
            args.session,
            vectors=args.vectors,
            provider=args.provider,
            model=args.model,
            dimensions=args.dimensions,
            dry_run=args.dry_run,
        )
    )


def add_history_subparsers(subparsers: Any) -> None:
    """Add ``kt history``, its short forms and its former name."""
    history = subparsers.add_parser(
        "history", help="Search a session's history and maintain its index"
    )
    actions = history.add_subparsers(dest="history_command", required=True)
    search_help = "Search a session's history"
    index_help = "Index a session with embeddings (offline)"
    _search_arguments(actions.add_parser("search", help=search_help))
    _index_arguments(actions.add_parser("index", help=index_help))
    rebuild = actions.add_parser(
        "rebuild", help="Build a session's search index again and compact the file"
    )
    _rebuild_arguments(rebuild)

    _search_arguments(subparsers.add_parser("search", help=search_help))
    _index_arguments(subparsers.add_parser("embedding", help=index_help))
    # Without a help text the former name is accepted but not listed.
    former = subparsers.add_parser("memory").add_subparsers(
        dest="history_command", required=True
    )
    _rebuild_arguments(former.add_parser("rebuild"))


def dispatch_history(args: argparse.Namespace) -> int:
    """Run the history action the arguments chose."""
    return args.history_action(args)
