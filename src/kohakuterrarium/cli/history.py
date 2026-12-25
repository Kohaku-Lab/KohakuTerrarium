"""CLI history commands — terminal formatters around the history search.

The actual indexing logic lives in
:mod:`kohakuterrarium.studio.sessions.search.build` (write path) and
:mod:`kohakuterrarium.studio.sessions.search.search` (read path); this
module is strictly the rich-CLI presentation layer.
"""

import argparse
import sys

from kohakuterrarium.builtins.command_words.turn_error import said_service_error
from kohakuterrarium.cli.session_file import resolve_session
from kohakuterrarium.cli.words import say
from kohakuterrarium.session.search.beside import history_beside
from kohakuterrarium.session.search.embedding import (
    BaseEmbedder,
    create_embedder,
    session_embedding,
)
from kohakuterrarium.session.search.rebuild import (
    inspect_index,
    rebuild_history_index,
)
from kohakuterrarium.session.search.results import HistoryFilter
from kohakuterrarium.session.search.spent import record_tokens_in
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    detect_format_version,
)
from kohakuterrarium.studio.sessions.search.build import build_index
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.counted import counted
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def embedding_cli(
    session_query: str,
    provider: str = "model2vec",
    model: str | None = None,
    dimensions: int | None = None,
) -> int:
    """Build embeddings for a session (offline)."""
    path = resolve_session(session_query)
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
        print(say("Error: {error}", error=said_service_error(str(e))))
        return 1

    print(f"Session: {path.name}")
    print(f"Creatures: {', '.join(result['agents'])}")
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
                f"  {agent_name}: {counted(info['blocks'], 'block')} indexed ({counted(info['events'], 'event')})"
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
    path = resolve_session(session_query)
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
        print(
            "Plan: build the Search index of all creatures again, beside the "
            "Session, and compact the file."
        )
        if detect_format_version(path) < FORMAT_VERSION:
            print(
                "This file is of an older format: it stays as it is, and the "
                "Session goes on in a new file beside it."
            )
        print("Source history will remain unchanged; the database is backed up.")
        if dry_run:
            if current.vectors_present and vectors == "auto":
                print("Action required: choose --vectors rebuild or --vectors drop.")
            return 0

        if vectors == "auto" and current.vectors_present:
            if not is_terminal(sys.stdin):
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
            f"from {counted(result.events, 'event')} across {counted(len(result.agents), 'creature')}."
        )
        if result.vector_policy == "drop":
            print("Old vector index explicitly disabled; re-embed later to restore it.")
        if result.converted_from:
            print(
                f"The Session goes on in {result.path}. The older file "
                f"{result.converted_from.name} beside it was not changed; "
                "2.x can still open it."
            )
        print(f"Database backup: {result.backup}")
        print("Done. Search and Anchor metadata now use the current index format.")
        return 0
    except Exception as exc:
        # Report provider and index maintenance failures with retry guidance.
        print(f"Rebuild refused or incomplete: {said_service_error(str(exc))}")
        print(
            "Check that the Session is closed and the embedding provider is "
            "available, then retry. Any existing backup is left intact."
        )
        return 1


def _search_embedder(store: SessionStore) -> BaseEmbedder | None:
    """The model a session's vectors were made with, or None when unavailable."""
    try:
        return create_embedder(session_embedding(store))
    except Exception as e:
        logger.warning(
            "Failed to create embedder for search", error=str(e), exc_info=True
        )
        print(say("Searching by keywords only."), said_service_error(str(e)))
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
    path = resolve_session(session_query)
    if path is None:
        print(f"Session not found: {session_query}")
        return 1

    # Read-only: searching does not change when the session was last active.
    store = SessionStore.open_readonly(path)
    history = embedder = None
    names: list[str] = []
    try:
        wanted = HistoryFilter.of(agent=agent, types=types, tool=tool)
        history = history_beside(path, store)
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
        names = store.load_meta().get("agents", [])
        for name in names:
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
        record_tokens_in(path, names[0] if names else "", embedder)


def dispatch_history(args: argparse.Namespace) -> int:
    """Run the history action the arguments chose."""
    match args.history_action:
        case "search":
            return search_cli(
                args.session,
                args.query,
                args.mode,
                args.agent,
                args.k,
                args.type,
                args.tool,
            )
        case "index":
            return embedding_cli(
                args.session, args.provider, args.model, args.dimensions
            )
    return rebuild_index_cli(
        args.session,
        vectors=args.vectors,
        provider=args.provider,
        model=args.model,
        dimensions=args.dimensions,
        dry_run=args.dry_run,
    )
