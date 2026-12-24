"""Unit tests for :mod:`kohakuterrarium.session.search.tables.vectors`."""

import numpy as np
import pytest
from kohakuvault import KVault

from kohakuterrarium.session.search.tables import vectors as vectors_module
from kohakuterrarium.session.search.tables.stored_vectors import TABLE
from kohakuterrarium.session.search.tables.vectors import (
    RowFacts,
    VectorFilter,
    VectorTable,
    quantize,
)


@pytest.fixture
def table(tmp_path):
    vault = KVault(str(tmp_path / "v.db"), table=TABLE)
    yield VectorTable(vault)
    vault.close()


def facts(count, start=1, **fields):
    row = {"group": 0, "kind": 0, "tool": 0, "round_num": 0, **fields}
    return [RowFacts(row_id=start + i, **row) for i in range(count)]


def found(table, space, query, k=5, groups=(True, True), **wanted):
    scan = table.scan(space, query, VectorFilter(np.array(groups), **wanted), k)
    while scan.step():
        pass
    return scan.hits()


def test_scores_are_the_cosine_similarity(table):
    rng = np.random.default_rng(3)
    data = rng.normal(size=(300, 64)) * rng.uniform(0.01, 50, size=(300, 1))
    space = table.activate("m", 64)
    space = table.add(space, facts(300), data, 300)
    query = rng.normal(size=64)
    exact = data @ query / np.linalg.norm(data, axis=1) / np.linalg.norm(query)
    hits = found(table, space, query, k=300)
    assert sorted(row for row, _ in hits) == list(range(1, 301))
    for row, score in hits:
        assert score == pytest.approx(exact[row - 1], abs=0.01)
    assert hits == sorted(hits, key=lambda hit: -hit[1])


def test_rows_spread_over_packs_and_small_packs_are_joined(table, monkeypatch):
    monkeypatch.setattr(vectors_module, "PACK_ROWS", 300)
    space = table.activate("m", 2)
    for start in range(0, 700, 7):
        space = table.add(space, facts(7, start + 1), np.ones((7, 2)), start + 7)
    assert space["vectors"] == space["rows_end"] == 700
    assert space["packs"] <= 700 // 64 + 1
    assert len(found(table, space, [1, 1], k=1000)) == 700


def test_filters_apply_before_ranking(table):
    space = table.activate("m", 2)
    space = table.add(space, facts(50), np.tile([1.0, 0.0], (50, 1)), 50)
    odd = facts(1, 51, group=1, kind=2, tool=4, round_num=9)
    space = table.add(space, odd, [[0.0, 1.0]], 51)
    for wanted in (
        {"groups": (False, True)},
        {"kinds": np.array([False, False, True])},
        {"tool": 4},
        {"rounds": (8, 9)},
    ):
        assert [row for row, _ in found(table, space, [1, 0], k=1, **wanted)] == [51]
    assert found(table, space, [1, 0], groups=(False,)) == []
    assert found(table, space, [1, 0], k=0) == []


def test_each_model_keeps_its_own_vectors(table):
    one = table.add(table.activate("one", 2), facts(1), [[1, 0]], 1)
    two = table.activate("two", 3)
    assert table.active() == two and two["rows_end"] == 0
    assert found(table, two, [1, 0, 0]) == []
    assert table.activate("one", 2) == one == table.space("one")
    assert {space["model"] for space in table.spaces()} == {"one", "two"}
    table.clear()
    assert table.active() is None and table.space("one") is None


def test_only_vectors_of_groups_in_use_are_counted(table):
    space = table.activate("m", 2)
    space = table.add(space, facts(3, group=0), np.ones((3, 2)), 3)
    table.add(space, facts(2, 4, group=1), np.ones((2, 2)), 5)
    table.recount(np.array([False, True]))
    assert table.space("m")["vectors"] == 2


def test_wrong_dimensions_are_refused(table):
    space = table.activate("m", 2)
    with pytest.raises(ValueError, match="dimensions"):
        table.add(space, facts(1), [[1, 2, 3]], 1)
    assert table.space("m")["rows_end"] == 0


def test_zero_and_broken_vectors_are_stored_as_no_direction():
    data, scales = quantize([[0, 0], [np.nan, np.inf], [3, 4]])
    assert not data[:2].any() and np.isfinite(scales).all()
    assert data[2] * scales[2] == pytest.approx([0.6, 0.8], abs=0.01)
