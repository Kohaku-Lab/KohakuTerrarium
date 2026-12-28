"""Index session history for keyword, semantic, and hybrid search.

Recorded content events become searchable blocks. Every block is indexed once,
whatever branch it belongs to; which branches a search sees is decided when it
runs. Indexing advances in short committed steps and goes on where it stopped.
"""

import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from kohakuterrarium.core.config.secrets.home import hidden_options
from kohakuterrarium.session.conversation.chosen import load_persisted_branch_view
from kohakuterrarium.session.own.parts import search_seals
from kohakuterrarium.session.search.block_types import BLOCK_TYPES
from kohakuterrarium.session.search.blocks import (
    Block,
    BlockReader,
    fingerprint,
)
from kohakuterrarium.session.search.models.embedding import (
    BaseEmbedder,
    NullEmbedder,
    configured_model,
)
from kohakuterrarium.session.search.query import keyword_expressions
from kohakuterrarium.session.search.resources import IndexResources
from kohakuterrarium.session.search.results import (
    HistoryFilter,
    Ranking,
    SearchHits,
    SearchResult,
    fuse,
)
from kohakuterrarium.session.search.shared_rows import SharedRows
from kohakuterrarium.session.search.source_events import ListedEvents, StoredEvents
from kohakuterrarium.session.search.tables.stored_vectors import STATE_TABLE
from kohakuterrarium.session.search.tables.stored_vectors import TABLE as VECTORS
from kohakuterrarium.session.search.tables.keywords import (
    KeywordTable,
    facet_tokens,
    round_tokens,
)
from kohakuterrarium.session.search.tables.inside import VectorsInside
from kohakuterrarium.session.search.tables.previous import PreviousIndex
from kohakuterrarium.session.search.tables.state import IndexState
from kohakuterrarium.session.search.tables.vectors import (
    RowFacts,
    VectorFilter,
    VectorScan,
    VectorTable,
)
from kohakuterrarium.session.search.write_lock import (
    TURN_POLL_SECONDS,
    EmbeddingTurn,
    IndexWriteLock,
)
from kohakuterrarium.session.store.lifecycle.lock import is_being_written
from kohakuterrarium.session.store.lifecycle.version import require_writable_format
from kohakuterrarium.session.vault.library import Vault, mapped_bytes
from kohakuterrarium.session.vault.pages import PAGE_SIZE
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Bounds of one indexing step; the first one reached ends it.
STEP_EVENTS = 256
STEP_ROWS = 256
STEP_CHARS = 200_000
# Events read at once: a step of long ones ends after a few.
_READ_EVENTS = 32
# Texts handed to an embedding model at once by a blocking update.
ENCODE_ROWS = 256
# An embedding covers the beginning of a block; hosted models refuse longer input.
EMBED_CHARS = 6_000
_REUSE_ROWS = 512
_SWEEP_ROWS = 256
_REMOVE_ROWS = 64

Progress = Callable[[str, int, int], None]


def _read_along(
    source: ListedEvents | StoredEvents, start: int, stop: int
) -> Iterator[dict]:
    """The events ``start`` to ``stop``, read as far as they are used."""
    for at in range(start, stop, _READ_EVENTS):
        yield from source.read(at, min(stop, at + _READ_EVENTS))


@dataclass
class VectorBatch:
    """Consecutive index rows that have no vector yet."""

    epoch: int
    start: int
    rows_end: int
    facts: list[RowFacts] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)
    # The stored vector of each text, None where the model has to make one.
    stored: list[np.ndarray | None] = field(default_factory=list)

    @property
    def missing(self) -> list[str]:
        """The texts the embedding model has to encode, in order."""
        return [text for text, known in zip(self.texts, self.stored) if known is None]


class HistoryIndex:
    """Search index over session event history.

    Manages the keyword and vector indexes at ``db_path``, beside the session file
    ``inside``, which is only read, or without one in the session file itself. With
    a caller's open Store, a search follows the same persisted branch view as Resume;
    without one it uses the default selection. The Store remains caller-owned. Every method blocks. Other handles, in this
    process or another one, may extend the same index at the same time.
    """

    def __init__(
        self,
        db_path: str,
        embedder: BaseEmbedder | None = None,
        *,
        store: Any = None,
        inside: str | Path | None = None,
    ):
        require_writable_format(inside or db_path)
        self._path = db_path
        self._inside = inside
        # Borrow the caller's Store for its authoritative branch selection.
        self._store = store
        self._embedder: BaseEmbedder = NullEmbedder()
        self._writing = IndexWriteLock(db_path)
        self._turn = EmbeddingTurn(db_path)
        self._resources = IndexResources(db_path)
        try:
            self._open_indexes(db_path)
            if embedder is not None:
                self.attach_embedder(embedder)
        except BaseException as primary:
            self._writing.close()
            self._turn.close()
            try:
                self._resources.close()
            except BaseException as cleanup:
                tail = primary
                seen = {id(primary)}
                while tail.__cause__ is not None and id(tail.__cause__) not in seen:
                    tail = tail.__cause__
                    seen.add(id(tail))
                tail.__cause__ = cleanup
                raise primary
            raise

    def _open_indexes(self, db_path: str) -> None:
        self._file = self._resources.open(
            Vault, db_path, page_size=PAGE_SIZE, mmap_size=mapped_bytes(db_path)
        )
        self._state = self._file.kv(STATE_TABLE)
        self._state.enable_auto_pack()
        self._keywords = KeywordTable.of(self._file)
        self._vectors = VectorTable(self._file.kv(VECTORS))
        self._index = IndexState(self._state)
        self._previous = (
            PreviousIndex(self._resources, db_path, self._state)
            if self._inside is None
            else VectorsInside(
                self._resources,
                Path(self._inside),
                STATE_TABLE,
                still=self._store.read_only,
            )
        )

    @contextmanager
    def _as_one(self) -> Iterator[None]:
        """What is written to the index inside is committed together, or not at all."""
        with self._writing:
            try:
                with self._file.batch():
                    yield
            except BaseException:
                self._index.invalidate()
                raise

    def close(self) -> None:
        """Release the native SQLite handles this index opened.

        These indexes own handles separate from ``SessionStore``.
        """
        try:
            self._resources.close()
        finally:
            self._writing.close()
            self._turn.close()

    # -- embedding model ---------------------------------------------------

    @property
    def embeds(self) -> bool:
        """Whether an embedding model is attached."""
        return self._embedder.dimensions > 0

    @property
    def has_vectors(self) -> bool:
        """Whether a model is attached or vectors of an earlier one are stored."""
        return self.embeds or bool(self._vectors.active() or self._previous.dimensions)

    def attach_embedder(self, embedder: BaseEmbedder) -> None:
        """Use a model for searches by meaning and for the vectors to come."""
        self._embedder = embedder
        if self.embeds:
            with self._writing:
                self._vectors.activate(embedder.identity, embedder.dimensions)

    @property
    def model(self) -> dict | None:
        """The embedding settings its vectors were made with last, if they are known."""
        return self._vectors.model

    def remember_model(self, settings: dict[str, Any]) -> None:
        """Have later searches use these settings; those that name no model are not kept."""
        settings = {key: value for key, value in settings.items() if value}
        settings = hidden_options(settings)
        if settings.get("provider") in (None, "auto", "none"):
            return
        if settings == self.model and self._vectors.seals is not None:
            return
        seals = search_seals(self._inside or self._path, settings)
        with self._writing:
            self._vectors.made_with(settings, seals)

    def _space(self) -> dict | None:
        """The vectors of the attached model, else of the one used last."""
        if self.embeds:
            return self._vectors.space(self._embedder.identity)
        return self._vectors.active()

    # -- indexing ----------------------------------------------------------

    @property
    def outdated(self) -> bool:
        """Whether the file holds only the former index, which is not searched."""
        return self._previous.exists and not self._index.refresh()

    def _read_index(self) -> bool:
        """Load the committed record, or an empty one; whether one was stored."""
        stored = self._index.refresh()
        if not stored:
            self._index.begin()
        return stored

    def _hidden(self, agent: str) -> bool:
        """Whether an agent's events are read, and indexed, under another name."""
        joined = getattr(self._store, "joined", None)
        return bool(joined) and joined.head(agent) != agent

    def _prepare_tables(self) -> None:
        if not self._read_index():
            with self._as_one():
                self._keywords.clear()
                self._vectors.start_over()

    def index_step(self, agent: str) -> bool:
        """Index the next events of an agent from the Store; True while more remain."""
        if self._hidden(agent):
            return False
        source = self._stored_events(agent)
        return self._index_step(agent, source, source.shared)[1]

    def _stored_events(self, agent: str) -> StoredEvents:
        """The events of ``agent``, all of them in the file, where other programs read them."""
        self._store.flush_or_hold()
        return StoredEvents(self._store, agent)

    def _index_step(
        self, agent: str, source: ListedEvents | StoredEvents, first: int = 0
    ) -> tuple[int, bool]:
        """Commit one step; ``(blocks added, whether more events remain)``."""
        with self._writing:
            try:
                return self._next_events(agent, source, first)
            except BaseException:
                self._index.invalidate()
                raise

    def _next_events(
        self, agent: str, source: ListedEvents | StoredEvents, first: int
    ) -> tuple[int, bool]:
        self._prepare_tables()
        if not len(source) and self._index.known_agent(agent) is None:
            return 0, False
        number = self._index.agent_number(agent)
        cursor = self._index.cursor(number)
        count = cursor["count"]
        if count > len(source):
            is_behind = self._is_written_elsewhere()
            source.look_again()
            if count > len(source) and is_behind:
                return 0, False
        total = len(source)
        events = _read_along(source, max(count - 1, 0), min(total, count + STEP_EVENTS))
        last = next(events, {}) if count else None
        if count and (
            count > total
            or fingerprint(last) != cursor["anchor"]
            or (source.sourced and not cursor["sourced"])
        ):
            self._retire(number)
            return 0, True
        if count == total:
            return 0, False
        rows = self._read_events(number, agent, cursor, last, events, first)
        cursor["sourced"] = cursor["sourced"] and source.sourced
        self._index.touch(number)
        with self._as_one():
            if rows:
                ids = self._keywords.insert(rows)
                self._extend(ids[0], ids[-1])
            self._index.commit()
        return len(rows), cursor["count"] < total

    def _is_written_elsewhere(self) -> bool:
        """Whether another store has the session open, and may have events that its file
        has not yet."""
        store = self._store
        if store is None or store.holds_writer_lock:
            return False
        return is_being_written(store.path)

    def _read_events(
        self,
        number: int,
        agent: str,
        cursor: dict,
        last: dict | None,
        events: Iterable[dict],
        first: int,
    ) -> list[tuple[str, str, dict]]:
        """The rows of new events, which follow ``last``; advances the cursor."""
        head, position = self._index.head, cursor["count"]
        reader = BlockReader(agent, cursor)
        if last is not None:
            reader.skip(last)
        rows: list[tuple[str, str, dict]] = []
        chars = 0
        event: dict = {}
        for event in events:
            group = self._index.group_of(number, event)
            blocks = reader.read(position, event)
            for block in blocks if position >= first else ():
                tool = self._index.tool_number(block.tool_name)
                facets = facet_tokens(
                    group, BLOCK_TYPES.index(block.block_type), tool, block.round_num
                )
                rows.append((block.content, facets, _row_metadata(block, group)))
                chars += len(block.content)
                head["max_round"] = max(head["max_round"], block.round_num)
            position += 1
            if len(rows) >= STEP_ROWS or chars >= STEP_CHARS:
                break
        head["rows"] += len(rows)
        cursor["rows"] += len(rows)
        cursor["count"] = position
        cursor["anchor"] = fingerprint(event)
        return rows

    def _extend(self, first: int, last: int) -> None:
        """Take the new rows ``first`` to ``last`` into the index.

        Ids before ``first`` that it does not hold are rows of a step that an
        earlier KT wrote and did not finish.
        """
        head = self._index.head
        self._keywords.delete(range(head["rows_end"] + 1, first))
        head["rows_end"] = last

    def _retire(self, number: int) -> None:
        """Take an agent's rows out of every search and index it from the start."""
        with self._as_one():
            self._index.retire(number)
            mark = self._keywords.add_end_mark()
            self._extend(mark, mark)
            self._index.commit()
            owners = (owner for owner, *_ in self._index.groups)
            self._vectors.recount(np.array([one >= 0 for one in owners], dtype=bool))

    def reset(self, agent: str) -> None:
        """Have an agent's whole history indexed again."""
        with self._writing:
            self._prepare_tables()
            self._retire(self._index.agent_number(agent))

    def forget_others(self) -> None:
        """Leave out every agent that the Store has no events of."""
        for agent in self.indexed_agents():
            if not self._store.event_count(agent):
                self.reset(agent)

    def index_events(
        self, agent: str, events: Sequence[dict], start_from: int = 0
    ) -> int:
        """Index the events not indexed yet and return the number of blocks added.

        ``events`` is the agent's whole history; events before ``start_from``
        are passed over.
        """
        source = ListedEvents(events)
        added, more = 0, not self._hidden(agent)
        while more:
            step, more = self._index_step(agent, source, start_from)
            added += step
            self._make_room()
        embedded = self.update_vectors()
        self.tidy()
        return max(added, embedded)

    def update(self, agent: str, progress: Progress | None = None) -> int:
        """Index an agent's recorded events from the Store; the blocks added.

        ``progress`` receives ``(phase, done, total)`` after each step, where
        the phase is ``"events"`` or ``"vectors"``.
        """
        source = self._stored_events(agent)
        added, more = 0, not self._hidden(agent)
        while more:
            step, more = self._index_step(agent, source, source.shared)
            added += step
            self._make_room()
            if progress is not None:
                number = self._index.known_agent(agent)
                done = 0 if number is None else self._index.cursor(number)["count"]
                progress("events", done, len(source))
        embedded = self.update_vectors(progress)
        self.tidy()
        return max(added, embedded)

    def drop_former_vectors(self) -> None:
        """Free the space of former vectors that will not be used again."""
        if self._previous.exists and not self._keeps_previous():
            with self._writing:
                self._previous.remove_vectors()

    def _make_room(self) -> None:
        """Free the pages of the former index once the new one has begun."""
        while self._index.refresh() and self._remove_previous():
            pass

    # -- vectors -----------------------------------------------------------

    def _reusable_model(self) -> str:
        """The model of former vectors worth keeping, or an empty string.

        A static local model encodes a text faster than its stored vector is
        found again.
        """
        if self._store is None or not self._previous.dimensions:
            return ""
        config = self._store.state.get("embedding_config")
        if not isinstance(config, dict) or config.get("provider") == "model2vec":
            return ""
        return configured_model(config)

    def _reuses_previous(self) -> bool:
        model = self._reusable_model()
        return (
            bool(model)
            and model == getattr(self._embedder, "model_name", "")
            and self._embedder.dimensions in self._previous.dimensions
        )

    def prepare_vectors(self) -> bool:
        """Look up vectors that need not be made again; True while more remain."""
        if not self._reuses_previous():
            return False
        done, rows = self.vector_coverage()
        return done < rows and self._previous.prepare_reuse(
            self._embedder.dimensions, _REUSE_ROWS
        )

    def vector_batch(self, limit: int | None = None) -> VectorBatch | None:
        """The next rows without a vector, or None when every row has one."""
        space = self._space()
        if not self.embeds or space is None or not self._index.refresh():
            return None
        start, end = space["rows_end"], self._index.head["rows_end"]
        if start >= end:
            return None
        batch = VectorBatch(self._index.head["epoch"], start, start)
        stop = min(end, start + (limit or ENCODE_ROWS))
        chars = 0
        for row_id, text, meta in self._keywords.read(start + 1, stop + 1):
            if chars >= STEP_CHARS:
                break
            batch.rows_end = row_id
            if self._index.groups[meta["group"]][0] < 0:
                continue
            batch.facts.append(self._facts(row_id, meta))
            batch.texts.append(text)
            chars += min(len(text), EMBED_CHARS)
        else:
            batch.rows_end = stop
        if self._reuses_previous():
            batch.stored = self._previous.reuse(self._embedder.dimensions, batch.texts)
        else:
            batch.stored = [None] * len(batch.texts)
        batch.texts = [text[:EMBED_CHARS] for text in batch.texts]
        return batch

    def _facts(self, row_id: int, meta: dict) -> RowFacts:
        return RowFacts(
            row_id=row_id,
            group=meta["group"],
            kind=BLOCK_TYPES.index(meta["type"]),
            tool=self._index.tool_number(meta["tool_name"]),
            round_num=meta["round"],
        )

    def store_vectors(self, batch: VectorBatch, made: Any) -> bool:
        """Commit a batch; ``made`` holds one vector per missing text.

        False when another writer has replaced the index or stored these
        vectors since the batch was read; :meth:`vector_batch` then goes on
        behind them.
        """
        if len(made) != len(batch.missing):
            raise ValueError("Embedding result count does not match the history blocks")
        fresh = iter(made)
        vectors = [next(fresh) if known is None else known for known in batch.stored]
        with self._writing:
            space = self._space()
            if (
                space is None
                or space["rows_end"] != batch.start
                or not self._index.refresh()
                or self._index.head["epoch"] != batch.epoch
            ):
                return False
            self._vectors.add(space, batch.facts, vectors, batch.rows_end)
        return True

    def update_vectors(self, progress: Progress | None = None) -> int:
        """Give every indexed row a vector of the attached model; how many were added."""
        added = 0
        while self.prepare_vectors():
            pass
        while (step := self.vector_step()) is not None:
            added += step
            if progress is not None:
                progress("vectors", *self.vector_coverage())
        return added

    def take_turn(self) -> bool:
        """Take the turn to make vectors; False while another handle makes some."""
        return self._turn.take(self.vector_coverage()[0])

    def end_turn(self) -> None:
        """Give the turn back that :meth:`take_turn` took."""
        self._turn.give_back()

    def vector_step(self, until: float | None = None) -> int | None:
        """Encode the next rows; how many got a vector, None when all have one.

        Vectors that another handle makes are waited for, at most ``until`` this time
        of the monotonic clock.
        """
        if self.vector_batch(1) is None:
            return None
        try:
            while not self.take_turn():
                if until is not None and time.monotonic() >= until:
                    return 0
                time.sleep(TURN_POLL_SECONDS)
            if (batch := self.vector_batch()) is None:
                return 0
            missing = batch.missing
            made = self._embedder.encode(missing) if missing else []
            return len(batch.facts) if self.store_vectors(batch, made) else 0
        finally:
            self.end_turn()

    # -- housekeeping ------------------------------------------------------

    def _keeps_previous(self) -> bool:
        """Whether vectors of the former index may still save encoding work."""
        model = self._reusable_model()
        if not model:
            return False
        if not self.embeds:
            return True
        events, recorded = self.event_coverage(self._previous.names)
        rows, stored = self.vector_coverage()
        return self._reuses_previous() and (events < recorded or rows < stored)

    def tidy_step(self, limit: int | None = _REMOVE_ROWS) -> bool:
        """Delete a few rows nothing reads any more; True while more remain."""
        if not self._index.refresh() or not (
            self._previous.exists or self._index.head["sweep_from"]
        ):
            return False
        with self._writing:
            return self._remove_previous(limit) or self._sweep_step()

    def _remove_previous(self, limit: int | None = None) -> bool:
        """Delete rows of the former index; True while more remain."""
        if not self._previous.exists:
            return False
        with self._writing:
            return self._previous.remove_step(limit, vectors=not self._keeps_previous())

    def _sweep_step(self) -> bool:
        """Delete the next rows that belong to retired groups."""
        self._read_index()
        head = self._index.head
        start = head["sweep_from"]
        if not start:
            return False
        stop = min(head["rows_end"], start + _SWEEP_ROWS - 1)
        retired = [
            row_id
            for row_id, _, meta in self._keywords.read(start, stop + 1)
            if self._index.groups[meta["group"]][0] < 0
        ]
        head["sweep_from"] = stop + 1
        if stop >= head["rows_end"]:
            self._index.finish_sweep()
        with self._as_one():
            self._keywords.delete(retired)
            self._index.commit()
        return bool(head["sweep_from"])

    def tidy(self) -> None:
        """Delete every row nothing reads any more."""
        while self.tidy_step(limit=None):
            pass

    def clear(self) -> None:
        """Empty the index, the former one included."""
        with self._writing:
            while self._previous.remove_step():
                pass
            with self._as_one():
                self._index.begin()
                self._index.commit()
                self._keywords.clear()
                self._vectors.clear()
                if self.embeds:
                    self.attach_embedder(self._embedder)

    # -- search ------------------------------------------------------------

    def _live_groups(self, wanted: HistoryFilter) -> set[int]:
        """Groups on the selected branches of the agents a search covers."""
        live = self._index.live_groups(
            (number, load_persisted_branch_view(self._store, name))
            for number, name in enumerate(self._index.head["agents"])
            if (not wanted.agent or name == wanted.agent) and not self._hidden(name)
        )
        shared = SharedRows.of(self._store, wanted.agent)
        return live if shared is None else live | shared.groups(self._index)

    def visible(self, ranking: Ranking, wanted: HistoryFilter) -> Ranking:
        """``ranking`` without rows that an original recorded after its bud."""
        shared = SharedRows.of(self._store, wanted.agent)
        if shared is None:
            return ranking
        return [row for row in ranking if shared.holds(self._keywords.get(row[0]))]

    def _round_range(self, wanted: HistoryFilter) -> tuple[int, int] | None:
        if wanted.first_round is None and wanted.last_round is None:
            return None
        last = self._index.head["max_round"]
        return (
            0 if wanted.first_round is None else wanted.first_round,
            last if wanted.last_round is None else min(wanted.last_round, last),
        )

    def _tool(self, wanted: HistoryFilter) -> int | None:
        tools = self._index.head["tools"]
        return tools.index(wanted.tool) if wanted.tool in tools[1:] else None

    def rank_keywords(
        self, query: str, k: int, wanted: HistoryFilter = HistoryFilter()
    ) -> tuple[Ranking, bool]:
        """The best rows by keyword, and whether they hold only part of the query."""
        self._read_index()
        live, tool = self._live_groups(wanted), self._tool(wanted)
        if k <= 0 or not live or (wanted.tool and tool is None):
            return [], False
        without = [
            f"g{number}"
            for number, (owner, *_) in enumerate(self._index.groups)
            if number not in live and owner >= -1
        ]
        if wanted.types:
            without += [
                f"k{i}"
                for i, kind in enumerate(BLOCK_TYPES)
                if kind not in wanted.types
            ]
        if (rounds := self._round_range(wanted)) is not None:
            without += round_tokens(0, rounds[0] - 1)
            without += round_tokens(rounds[1] + 1, self._index.head["max_round"])
        only = [] if tool is None else [f"t{tool}"]
        found: dict[int, float] = {}
        whole = True
        for part, words in enumerate(keyword_expressions(query)):
            for row_id, score in self._keyword_rows(words, k, wanted, only, without):
                found.setdefault(row_id, score)
            if part == 0:
                whole = bool(found)
            if len(found) >= k:
                break
        return list(found.items())[:k], not whole and bool(found)

    def _keyword_rows(
        self,
        words: str,
        k: int,
        wanted: HistoryFilter,
        only: list[str],
        without: list[str],
    ) -> Ranking:
        """The best ``k`` rows for an expression among those the search covers."""
        depth, end = k, self._index.head["rows_end"]
        while True:
            rows = list(
                self._keywords.search(words, depth, end, only=only, without=without)
            )
            found = self.visible(rows, wanted)
            if len(found) >= k or len(rows) < depth:
                return found[:k]
            depth *= 4

    def scan_vectors(
        self, vector: Any, k: int, wanted: HistoryFilter = HistoryFilter()
    ) -> VectorScan | None:
        """A search by meaning to be stepped through, or None without vectors."""
        self._read_index()
        space, tool = self._space(), self._tool(wanted)
        if space is None or (wanted.tool and tool is None):
            return None
        live = np.zeros(len(self._index.groups), dtype=bool)
        live[list(self._live_groups(wanted))] = True
        kinds = None
        if wanted.types:
            kinds = np.array([kind in wanted.types for kind in BLOCK_TYPES])
        allowed = VectorFilter(live, kinds, tool, self._round_range(wanted))
        return self._vectors.scan(space, vector, allowed, k)

    def results(
        self, ranking: Ranking, wanted: HistoryFilter = HistoryFilter()
    ) -> SearchHits:
        """The ranked rows as results of the search ``wanted``."""
        hits = SearchHits()
        shared = SharedRows.of(self._store, wanted.agent)
        for row_id, score in ranking:
            row = self._keywords.get(row_id)
            if row is None:
                continue
            text, meta = row
            hit = SearchResult(
                content=text,
                round_num=meta["round"],
                block_num=meta["block"],
                agent=meta["agent"],
                block_type=meta["type"],
                score=score,
                ts=meta["ts"],
                tool_name=meta["tool_name"],
                channel=meta["channel"],
                block_id=meta["block_id"],
                source_ref=meta.get("source_ref", ""),
                source_fingerprint=meta.get("source_fingerprint", ""),
            )
            hits.append(hit if shared is None else shared.as_own(hit))
        return hits

    def search(
        self,
        query: str,
        mode: str = "auto",
        k: int = 10,
        agent: str | None = None,
        wanted: HistoryFilter | None = None,
    ) -> SearchHits:
        """Return relevance-ranked search results under optional filters.

        ``auto`` selects hybrid search when embeddings are configured and keyword
        search otherwise. Explicit semantic search requires embeddings.
        """
        wanted = wanted or HistoryFilter.of(agent=agent)
        if mode not in ("auto", "fts", "semantic", "hybrid"):
            raise ValueError(
                f"Unknown search mode {mode!r} — expected 'fts', "
                "'semantic', 'hybrid', or 'auto'"
            )
        if mode == "semantic" and not self.embeds:
            # Explicit semantic mode must not silently degrade to keywords.
            raise ValueError(
                "semantic search needs an embedding model — "
                "pass embedder= (see session.embedding."
                "create_embedder) or run `kt embedding` first; "
                "use mode='auto'/'hybrid' for graceful fallback"
            )
        if mode == "fts" or not self.embeds:
            return self.keyword_results(*self.rank_keywords(query, k, wanted), wanted)
        depth = k if mode == "semantic" else k * 2
        scan = self.scan_vectors(self._embedder.encode_one(query), depth, wanted)
        while scan is not None and scan.step():
            pass
        meaning = self.visible(scan.hits(), wanted) if scan is not None else []
        if mode == "semantic":
            return self.results(meaning, wanted)
        words, _ = self.rank_keywords(query, depth, wanted)
        return self.results(fuse([words, meaning], k), wanted)

    def keyword_results(
        self,
        ranking: Ranking,
        partial: bool,
        wanted: HistoryFilter = HistoryFilter(),
    ) -> SearchHits:
        """Keyword results, with a notice when no event holds the whole query."""
        hits = self.results(ranking, wanted)
        if partial and hits:
            hits.warning = (
                "No event holds every word of the query; "
                "these events hold some of them."
            )
        return hits

    # -- what is covered ---------------------------------------------------

    def selected_view(self, agent: str) -> dict[int, int] | None:
        """The live branch of every indexed turn of an agent, or None."""
        self._read_index()
        number = self._index.known_agent(agent)
        if number is None:
            return None
        view = load_persisted_branch_view(self._store, agent)
        return self._index.lineage(number).select(view)

    def event_coverage(self, agents: Sequence[str]) -> tuple[int, int]:
        """``(indexed, recorded)`` events of the given agents."""
        self._read_index()
        done = total = 0
        for agent in agents:
            if self._hidden(agent):
                continue
            recorded = self._store.event_count(agent)
            number = self._index.known_agent(agent)
            count = 0 if number is None else self._index.cursor(number)["count"]
            done += min(count, recorded)
            total += recorded
        return done, total

    def vector_coverage(self) -> tuple[int, int]:
        """``(with a vector, all)`` index rows, by row id."""
        self._read_index()
        space = self._space()
        end = self._index.head["rows_end"]
        return min(space["rows_end"], end) if space else 0, end

    def indexed_agents(self) -> list[str]:
        """Agents with searchable rows in this index or in the former one."""
        self._read_index()
        names = {
            name
            for number, name in enumerate(self._index.head["agents"])
            if self._index.cursor(number)["rows"]
        }
        return sorted(names.union(self._previous.agents()))

    def get_stats(self) -> dict[str, Any]:
        """Get index statistics."""
        self._read_index()
        texts, space = self._index.head["rows"], self._space()
        vectors = space["vectors"] if space else 0
        if self.outdated:
            texts, vectors = self._previous.counts()
        return {
            "fts_blocks": texts,
            "vec_blocks": vectors,
            "has_vectors": self.embeds,
            "dimensions": space["dimensions"] if space else 0,
        }


def _row_metadata(block: Block, group: int) -> dict[str, Any]:
    """What an index row stores next to its text."""
    meta: dict[str, Any] = {
        "round": block.round_num,
        "block": block.block_num,
        "agent": block.agent,
        "type": block.block_type,
        "ts": block.ts,
        "tool_name": block.tool_name,
        "channel": block.channel,
        "block_id": block.block_id,
        "group": group,
    }
    if block.source_ref and block.source_fingerprint:
        meta["source_ref"] = block.source_ref
        meta["source_fingerprint"] = block.source_fingerprint
    return meta
