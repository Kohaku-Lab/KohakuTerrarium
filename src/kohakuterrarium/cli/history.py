"""CLI history commands — terminal formatters around the history search.

The actual indexing logic lives in
:mod:`kohakuterrarium.studio.sessions.search.build` (write path) and
:mod:`kohakuterrarium.studio.sessions.search.search` (read path); this
module is strictly the rich-CLI presentation layer.
"""

import argparse
import sys
import time

from kohakuterrarium.builtins.command_words.turn_error import said_service_error
from kohakuterrarium.cli.session_file import resolve_session
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.session.search.beside import history_beside
from kohakuterrarium.session.search.models.embedding import (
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
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _tell_unknown(query: str) -> None:
    unknown = "No session fits '{query}'. All of them: {command}"
    print(say(unknown, query=query, command="kt resume"))


def _age(ts: float) -> str:
    """How long ago ``ts`` was, or nothing when it is not known."""
    if ts <= 0:
        return ""
    minutes = int((time.time() - ts) / 60)
    if minutes < 1:
        return say("just now")
    if minutes < 60:
        return say("{count} min ago", count=minutes)
    if minutes < 48 * 60:
        return say("{count} h ago", count=minutes // 60)
    return say("{count} days ago", count=minutes // (24 * 60))


def embedding_cli(
    session_query: str,
    provider: str = "model2vec",
    model: str | None = None,
    dimensions: int | None = None,
) -> int:
    """Build embeddings for a session (offline)."""
    path = resolve_session(session_query)
    if path is None:
        _tell_unknown(session_query)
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

    print(say("Session: {name}", name=path.name))
    print(say("Creatures: {names}", names=", ".join(result["agents"])))
    # Report the resolved provider because automatic selection may change it.
    made_with = result.get("provider", provider) + (f" ({model})" if model else "")
    print(say("Embeddings made with: {name}", name=made_with))
    print()

    for agent_name, info in result["indexed_per_agent"].items():
        if info["events"] == 0:
            print(f"  {say('{name}: nothing to index', name=agent_name)}")
        else:
            passages = "{name}: passages in the index: {count}, from {events} events"
            values = {"count": info["blocks"], "events": info["events"]}
            print(f"  {say(passages, name=agent_name, **values)}")

    stats = result["stats"] or {}
    done = "Done. Passages to find by words: {words}, by meaning: {meaning}"
    words, meaning = stats.get("fts_blocks", 0), stats.get("vec_blocks", 0)
    print(f"\n{say(done, words=words, meaning=meaning)}")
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
        _tell_unknown(session_query)
        return 1
    try:
        current = inspect_index(path)
        print(say("Session: {name}", name=path.name))
        now = "In the index now, to find by words: {count}"
        print(say(now, count=current.fts_rows))
        counts = ", ".join(
            say("{count} ({dimensions} dimensions)", count=count, dimensions=dims)
            for dims, count in current.vector_rows
        )
        print(say("To find by meaning: {counts}", counts=counts or say("none")))
        print(
            say(
                "The search index of all creatures is built again, beside the session, "
                "and the file is made smaller."
            )
        )
        if detect_format_version(path) < FORMAT_VERSION:
            print(
                say(
                    "This file is of an older format: it stays as it is, and the "
                    "session goes on in a new file beside it."
                )
            )
        print(say("The conversation does not change, and the file is backed up."))
        choose = (
            "It can also be searched by meaning. Say what becomes of that: --vectors "
            "rebuild makes it anew (a paid model may cost something), --vectors drop "
            "leaves it out."
        )
        if dry_run:
            if current.vectors_present and vectors == "auto":
                print(say(choose))
            return 0

        if vectors == "auto" and current.vectors_present:
            if not is_terminal(sys.stdin):
                print(say(choose))
                return 1
            choice = input(
                say(
                    "Search by meaning: build it again [r], leave it out [d], stop "
                    "[Enter]? "
                )
            )
            if choice.strip().lower() in ("r", "rebuild"):
                vectors = "rebuild"
            elif choice.strip().lower() in ("d", "drop"):
                vectors = "drop"
            else:
                print(say("Cancelled. The session was not changed."))
                return 1

        result = rebuild_history_index(
            path,
            vectors=vectors,
            provider=provider,
            model=model,
            dimensions=dimensions,
        )
        built = (
            "Built from {events} events across {creatures} creatures. To find by words: "
            "{words}, by meaning: {meaning}"
        )
        print(
            say(
                built,
                events=result.events,
                creatures=len(result.agents),
                words=result.fts_rows,
                meaning=result.vector_rows,
            )
        )
        if result.vector_policy == "drop":
            again = "It cannot be searched by meaning now. To have that back: {command}"
            print(say(again, command=f"kt history index {result.path.stem}"))
        if result.converted_from:
            goes_on = (
                "The session goes on in {path}. The older file {name} beside it was not "
                "changed; KT 2 can still open it."
            )
            older = result.converted_from.name
            print(say(goes_on, path=result.path, name=older))
        print(say("Backup: {path}", path=result.backup))
        return 0
    except Exception as exc:
        # Report provider and index maintenance failures with retry guidance.
        why = said_service_error(str(exc))
        print(say("The index was not built: {reason}", reason=why))
        print(
            say(
                "Close the session wherever it is open, see that the embedding model "
                "can be reached, then try again. A backup that was made stays."
            )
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
        _tell_unknown(session_query)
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
                missing = (
                    "It cannot be searched by meaning yet. Prepare that with {command}, "
                    "or search by words with {words}"
                )
                command = f"kt embedding {path.stem}"
                print(say(missing, command=command, words="--mode fts"))
            if mode == "semantic":
                return 1
            mode = "fts"
        if mode != "fts" and (embedder := _search_embedder(store)) is not None:
            history.attach_embedder(embedder)
        names = store.with_originals(store.load_meta().get("agents", []))
        for name in names:
            history.update(name)

        results = history.search(query, mode=mode, k=k, wanted=wanted)
        if results.warning:
            print(say("Warning: {text}", text=results.warning))

        if not results:
            print(say("Nothing was found."))
            return 0

        found = say('Found for "{query}": {count}', query=query, count=len(results))
        how = {"fts": "(by words)", "semantic": "(by meaning)"}
        print(found, say(how.get(mode, "(by words and by meaning)")))
        print()

        for i, r in enumerate(results, 1):
            age = _age(r.ts)
            number = say("round {number}", number=r.round_num)
            header = f"#{i}  [{number}]  {r.block_type}"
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
        print(say("Error: {error}", error=reason(e)))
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
