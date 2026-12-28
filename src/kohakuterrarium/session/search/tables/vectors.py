"""Vector table of the history index: compact packs scanned in full per search.

A vector is stored as signed bytes with one scale factor, many vectors to a
pack, next to the properties a search filters on. Filters apply before
ranking, so a narrow search still fills its result list.
"""

import hashlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from kohakuterrarium.session.search.tables.stored_vectors import (
    ACTIVE_KEY,
    MODEL_KEY,
    SEALS_KEY,
    space_row,
)
from kohakuterrarium.session.vault.io import key_text

PACK_ROWS = 512
# A last pack below this size is written again together with the next rows.
_SMALL_PACK = 64
_SCORE_ROWS = 256
_PACKS_PER_STEP = 8


@dataclass(frozen=True)
class RowFacts:
    """The properties of one index row that a vector search filters on."""

    row_id: int
    group: int
    kind: int
    tool: int
    round_num: int


@dataclass(frozen=True)
class VectorFilter:
    """Which rows may be ranked; ``None`` leaves a property unrestricted."""

    groups: np.ndarray
    kinds: np.ndarray | None = None
    tool: int | None = None
    rounds: tuple[int, int] | None = None

    def rows(self, facts: np.ndarray) -> np.ndarray:
        """Indexes of the allowed rows of one pack."""
        group = facts[1]
        keep = group < len(self.groups)
        keep[keep] = self.groups[group[keep]]
        if self.kinds is not None:
            keep &= self.kinds[facts[2]]
        if self.tool is not None:
            keep &= facts[3] == self.tool
        if self.rounds is not None:
            keep &= (facts[4] >= self.rounds[0]) & (facts[4] <= self.rounds[1])
        return np.flatnonzero(keep)


def space_key(identity: str) -> str:
    """The key prefix of the vectors one embedding model made."""
    return hashlib.sha256(identity.encode()).hexdigest()[:12]


def quantize(vectors: Any) -> tuple[np.ndarray, np.ndarray]:
    """Unit-length vectors as signed bytes, with the factor that restores each."""
    matrix = np.asarray(vectors, dtype=np.float32)
    matrix = np.nan_to_num(matrix, nan=0.0, posinf=0.0, neginf=0.0)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    matrix = matrix / np.where(norms == 0, 1, norms)
    peaks = np.abs(matrix).max(axis=1, initial=0)
    scales = np.where(peaks == 0, 1, peaks) / 127
    data = np.round(matrix / scales[:, None]).astype(np.int8)
    return data, scales.astype(np.float32)


class VectorScan:
    """One search over every pack, a few packs per :meth:`step`."""

    def __init__(
        self, vault: Any, keys: list[str], query: Any, allowed: VectorFilter, k: int
    ) -> None:
        data, scales = quantize(np.asarray(query)[None, :])
        self._vault = vault
        self._keys = keys
        self._query = data[0].astype(np.float32) * scales[0]
        self._allowed = allowed
        self._k = k
        self._best: list[tuple[float, int]] = []

    def step(self) -> bool:
        """Score the next packs; False once every pack has been scored."""
        keys, self._keys = self._keys[:_PACKS_PER_STEP], self._keys[_PACKS_PER_STEP:]
        for pack in self._vault.get_many(keys) if keys else ():
            if pack is not None:
                self._score(pack)
        return bool(self._keys)

    def _score(self, pack: dict) -> None:
        facts = _facts(pack)
        rows = self._allowed.rows(facts)
        if not len(rows) or self._k <= 0:
            return
        data = _data(pack)[rows]
        scores = np.concatenate(
            [
                data[i : i + _SCORE_ROWS].astype(np.float32) @ self._query
                for i in range(0, len(data), _SCORE_ROWS)
            ]
        )
        scores *= np.frombuffer(pack["scales"], dtype=np.float32)[rows]
        order = np.argsort(-scores, kind="stable")[: self._k]
        ids = facts[0][rows]
        self._best.extend((float(scores[i]), int(ids[i])) for i in order)
        self._best.sort(key=lambda hit: (-hit[0], hit[1]))
        del self._best[self._k :]

    def hits(self) -> list[tuple[int, float]]:
        """``(row id, cosine similarity)`` of the best rows, best first."""
        return [(row_id, score) for score, row_id in self._best]


def _facts(pack: dict) -> np.ndarray:
    return np.frombuffer(pack["facts"], dtype=np.int32).reshape(5, -1)


def _data(pack: dict) -> np.ndarray:
    return np.frombuffer(pack["data"], dtype=np.int8).reshape(-1, pack["dimensions"])


def _pack(facts: np.ndarray, data: np.ndarray, scales: np.ndarray) -> dict:
    return {
        "dimensions": data.shape[1],
        "facts": facts.astype(np.int32).tobytes(),
        "scales": scales.astype(np.float32).tobytes(),
        "data": data.tobytes(),
    }


class VectorTable:
    """Vectors of index rows, kept apart per embedding model."""

    def __init__(self, vault: Any) -> None:
        self._vault = vault
        vault.enable_auto_pack()

    def active(self) -> dict | None:
        """The space of the model that was used last, or None."""
        key = self._vault.get(ACTIVE_KEY)
        return self._vault.get(space_row(key)) if key else None

    def space(self, identity: str) -> dict | None:
        """What is stored for one embedding model, or None."""
        return self._vault.get(space_row(space_key(identity)))

    def activate(self, identity: str, dimensions: int) -> dict:
        """Make a model's space the active one, creating it when needed."""
        key = space_key(identity)
        space = self._vault.get(space_row(key)) or {
            "key": key,
            "model": identity,
            "dimensions": dimensions,
            # Every index row up to this id has a vector.
            "rows_end": 0,
            "vectors": 0,
            "packs": 0,
        }
        if self._vault.get(ACTIVE_KEY) != key:
            self._vault.put_many([(space_row(key), space), (ACTIVE_KEY, key)])
        return space

    def add(
        self, space: dict, facts: Sequence[RowFacts], vectors: Any, rows_end: int
    ) -> dict:
        """Store vectors and the row id they reach in one transaction."""
        space = {
            **space,
            "rows_end": rows_end,
            "vectors": space["vectors"] + len(facts),
        }
        rows = []
        if facts:
            table = np.array(
                [(f.row_id, f.group, f.kind, f.tool, f.round_num) for f in facts],
                dtype=np.int32,
            ).T
            data, scales = quantize(vectors)
            if data.shape != (len(facts), space["dimensions"]):
                raise ValueError(
                    f"The embedding model returned {data.shape} values for "
                    f"{len(facts)} texts of {space['dimensions']} dimensions"
                )
            last = self._vault.get(self._pack_key(space, space["packs"] - 1))
            if last is not None and len(last["scales"]) < 4 * _SMALL_PACK:
                space["packs"] -= 1
                table = np.concatenate([_facts(last), table], axis=1)
                data = np.concatenate([_data(last), data])
                scales = np.concatenate(
                    [np.frombuffer(last["scales"], dtype=np.float32), scales]
                )
            for start in range(0, len(data), PACK_ROWS):
                part = slice(start, start + PACK_ROWS)
                pack = _pack(table[:, part], data[part], scales[part])
                rows.append((self._pack_key(space, space["packs"]), pack))
                space["packs"] += 1
        rows.append((space_row(space["key"]), space))
        self._vault.put_many(rows)
        return space

    @staticmethod
    def _pack_key(space: dict, number: int) -> str:
        return f"pack:{space['key']}:{number:08d}"

    @property
    def model(self) -> dict | None:
        """The embedding settings the vectors were made with last, if they are known."""
        return self._vault.get(MODEL_KEY)

    def made_with(self, settings: dict, seals: dict) -> None:
        """Note the settings, and with ``seals`` that they were used here."""
        self._vault[MODEL_KEY] = settings
        self._vault[SEALS_KEY] = seals

    @property
    def seals(self) -> dict | None:
        """The seals of the settings that the vectors were made with last."""
        return self._vault.get(SEALS_KEY)

    def scan(
        self, space: dict, query: Any, allowed: VectorFilter, k: int
    ) -> VectorScan:
        """Prepare a search over one space."""
        keys = [self._pack_key(space, number) for number in range(space["packs"])]
        return VectorScan(self._vault, keys, query, allowed, k)

    def vectors(self, space: dict) -> Iterator[tuple[int, np.ndarray, float]]:
        """``(row id, signed bytes, scale factor)`` of every vector of a space."""
        for number in range(space["packs"]):
            if pack := self._vault.get(self._pack_key(space, number)):
                scales = np.frombuffer(pack["scales"], dtype=np.float32)
                yield from zip(_facts(pack)[0].tolist(), _data(pack), scales.tolist())

    def spaces(self) -> Iterator[dict]:
        """Every stored space."""
        for key in list(self._vault.keys(prefix=space_row(""))):
            yield self._vault[key_text(key)]

    def recount(self, groups: np.ndarray) -> None:
        """Count only the vectors whose group is still in use."""
        for space in list(self.spaces()):
            allowed = VectorFilter(groups)
            total = 0
            for number in range(space["packs"]):
                pack = self._vault.get(self._pack_key(space, number))
                total += len(allowed.rows(_facts(pack))) if pack else 0
            self._vault[space_row(space["key"])] = {**space, "vectors": total}

    def start_over(self) -> None:
        """Delete every vector; the models that are in use stay known.

        Another handle may have named its own just before, and makes vectors for it next.
        """
        kept = [
            (key, self._vault.get(key)) for key in (ACTIVE_KEY, MODEL_KEY, SEALS_KEY)
        ]
        rows = [(key, value) for key, value in kept if value is not None]
        for space in self.spaces():
            empty = {**space, "rows_end": 0, "vectors": 0, "packs": 0}
            rows.append((space_row(space["key"]), empty))
        self._vault.clear()
        if rows:
            self._vault.put_many(rows)

    def clear(self) -> None:
        """Delete the vectors of every model, and which these were."""
        self._vault.clear()
