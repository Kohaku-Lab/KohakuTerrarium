"""Branch paths of stored events, kept once as lineage nodes (blocking I/O)."""

import threading
from collections import OrderedDict
from hashlib import blake2b
from typing import Any
from collections.abc import Callable

from kohakuterrarium.session.store.events.former_names import with_current_types
from kohakuterrarium.session.vault.io import key_text, read_prefix
from kohakuterrarium.session.vault.coded import CodedTable

# First session format whose events may carry a node instead of a path.
NODE_FORMAT_VERSION = 3
PATH_FIELD = "parent_branch_path"
NODE_FIELD = "pbn"
ROOT = 0
# Decoded paths kept between reads.
PATH_CACHE = 128

Pair = tuple[int, int]


def _pairs(path: Any) -> tuple[Pair, ...] | None:
    """``path`` as integer pairs, or None when it is not a plain branch path."""
    if not isinstance(path, (list, tuple)):
        return None
    out = []
    for item in path:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return None
        turn, branch = item
        if type(turn) is not int or type(branch) is not int:
            return None
        out.append((turn, branch))
    return tuple(out)


def node_id(parent: int, turn: int, branch: int) -> int:
    """The id of the node one ``(turn, branch)`` below ``parent``.

    Derived from what the node stands for, so two writers that record the
    same lineage name it alike and never overwrite each other's rows.
    """
    digest = blake2b(f"{parent}:{turn}:{branch}".encode(), digest_size=8).digest()
    return (int.from_bytes(digest, "big") >> 1) or 1


class BranchPathCodec:
    """Swap an event's ``parent_branch_path`` for the id of a stored lineage node.

    A node is ``[parent node, turn, branch]`` under its decimal id in the
    paths table, written before any event that names it. A read gives the path
    back as a list of pairs; events of one read that share a node share the list.
    """

    def __init__(self, table: Any, *, encodes: Callable[[], bool | None]) -> None:
        self._table = table
        # Asked at each write until it answers; None means not known yet.
        self._asks_encodes: Callable[[], bool | None] | None = encodes
        self._encodes = False
        self._lock = threading.RLock()
        self._rows: dict[int, tuple[int, int, int]] = {}
        self._loaded = False
        # Nodes whose rows are known to be in the table.
        self._stored: set[int] = set()
        self._last_pairs: tuple[Pair, ...] = ()
        self._last_path: list[list[int]] | None = None
        self._last_node = ROOT
        self._paths: OrderedDict[int, tuple[Pair, ...]] = OrderedDict()

    def encode(self, value: Any) -> Any:
        """``value`` with its branch path replaced by a node id, when it has one."""
        if not isinstance(value, dict):
            return value
        path = value.get(PATH_FIELD)
        if path is None or NODE_FIELD in value:
            return value
        with self._lock:
            if self._asks_encodes is not None:
                answer = self._asks_encodes()
                if answer is not None:
                    self._encodes = answer
                    self._asks_encodes = None
            node = self._node_for(path) if self._encodes else None
        if node is None:
            return value
        coded = {key: item for key, item in value.items() if key != PATH_FIELD}
        coded[NODE_FIELD] = node
        return coded

    def decode_many(self, values: list[Any]) -> list[Any]:
        """``values`` with every node id replaced by the path it stands for.

        A path that extends the one before it shares that path's pairs.
        """
        shared: dict[int, list[list[int]]] = {}
        pairs: tuple[Pair, ...] = ()
        path: list[list[int]] = []
        for value in values:
            if (
                not isinstance(value, dict)
                or NODE_FIELD not in value
                or PATH_FIELD in value
            ):
                continue
            node = value.pop(NODE_FIELD)
            known = shared.get(node) if type(node) is int else None
            if known is None:
                with self._lock:
                    wanted = self._path(node)
                start = len(pairs) if wanted[: len(pairs)] == pairs else 0
                path = path[:start] + [[t, b] for t, b in wanted[start:]]
                known = shared[node] = path
                pairs = wanted
            value[PATH_FIELD] = known
        return values

    def _node_for(self, path: Any) -> int | None:
        if self._last_path is not None and path == self._last_path:
            return self._last_node
        pairs = _pairs(path)
        if pairs is None:
            return None
        # A new turn extends the previous path by one pair.
        known = len(self._last_pairs)
        if pairs[:known] == self._last_pairs:
            node, start = self._last_node, known
        else:
            node, start = ROOT, 0
        rows = []
        for turn, branch in pairs[start:]:
            child = node_id(node, turn, branch)
            rows.append((child, (node, turn, branch)))
            node = child
        self._store(rows)
        self._last_pairs = pairs
        self._last_path = [list(pair) for pair in pairs]
        self._last_node = node
        return node

    def _store(self, rows: list[tuple[int, tuple[int, int, int]]]) -> None:
        """Write the rows the table lacks, parents first."""
        unknown = [(node, row) for node, row in rows if node not in self._stored]
        if not unknown:
            return
        found = self._table.get_many([str(node) for node, _ in unknown], None)
        missing = []
        for (node, row), stored in zip(unknown, found):
            if stored is None:
                missing.append((str(node), list(row)))
            elif _row(stored) != row:
                raise ValueError(f"branch path node {node} names another lineage")
        if missing:
            self._table.put_many(missing)
        for node, row in unknown:
            self._stored.add(node)
            self._rows[node] = row

    def _row(self, node: int) -> tuple[int, int, int]:
        row = self._rows.get(node)
        if row is None and not self._loaded:
            # One pass over the table serves a whole-log read; later misses
            # are nodes another writer added since.
            self._loaded = True
            for key, stored in read_prefix(self._table, what="branch path node"):
                name = key_text(key)
                try:
                    self._rows.setdefault(int(name), _row(stored))
                except ValueError:
                    # A bad row fails the read that needs it, not this pass.
                    continue
            row = self._rows.get(node)
        if row is None:
            stored = self._table.get(str(node))
            if stored is None:
                raise ValueError(f"unknown branch path node {node!r}")
            row = self._rows[node] = _row(stored)
        return row

    def _path(self, node: Any) -> tuple[Pair, ...]:
        if type(node) is not int or node < ROOT:
            raise ValueError(f"invalid branch path node {node!r}")
        cached = self._paths.get(node)
        if cached is not None:
            self._paths.move_to_end(node)
            return cached
        tail: list[Pair] = []
        head: tuple[Pair, ...] = ()
        seen: set[int] = set()
        current = node
        while current != ROOT:
            known = self._paths.get(current)
            if known is not None:
                head = known
                break
            if current in seen:
                raise ValueError(f"branch path node {node!r} is its own ancestor")
            seen.add(current)
            parent, turn, branch = self._row(current)
            tail.append((turn, branch))
            current = parent
        tail.reverse()
        path = head + tuple(tail)
        self._paths[node] = path
        if len(self._paths) > PATH_CACHE:
            self._paths.popitem(last=False)
        return path


def _row(stored: Any) -> tuple[int, int, int]:
    if (
        not isinstance(stored, (list, tuple))
        or len(stored) != 3
        or any(type(item) is not int for item in stored)
    ):
        raise ValueError(f"malformed branch path node {stored!r}")
    return (stored[0], stored[1], stored[2])


def writes_nodes(meta: Any) -> bool | None:
    """Whether a store with this ``meta`` table stores paths as nodes.

    None while the file carries no format marker yet.
    """
    version = meta.get("format_version")
    if version is None:
        return None
    if isinstance(version, str) and version.isdigit():
        version = int(version)
    return type(version) is int and version >= NODE_FORMAT_VERSION


def coded_events(events: Any, paths: Any, *, encodes: Callable[[], bool | None]) -> Any:
    """``events`` with whole branch paths (from the ``paths`` table) and present names."""
    codec = BranchPathCodec(paths, encodes=encodes)

    def decode_many(values: list[Any]) -> list[Any]:
        return with_current_types(codec.decode_many(values))

    return CodedTable(events, encode=codec.encode, decode_many=decode_many)
