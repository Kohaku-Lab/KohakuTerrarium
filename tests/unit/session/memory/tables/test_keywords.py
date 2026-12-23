"""Unit tests for :mod:`kohakuterrarium.session.memory.tables.keywords`."""

import pytest
from kohakuvault import TextVault

from kohakuterrarium.session.memory.tables.keywords import (
    COLUMNS,
    TABLE,
    KeywordTable,
    facet_tokens,
    round_tokens,
)
from kohakuterrarium.session.vault.handles import dispose


@pytest.fixture
def table(tmp_path):
    vault = TextVault(str(tmp_path / "k.db"), table=TABLE, columns=list(COLUMNS))
    yield KeywordTable(vault)
    dispose(vault)


def add(table, *texts, group=0, kind=0, tool=0, round_num=0):
    facets = facet_tokens(group, kind, tool, round_num)
    return table.insert([(text, facets, {"text": text}) for text in texts])


@pytest.mark.parametrize(
    "first,last", [(0, 0), (3, 3), (0, 15), (1, 600), (255, 513), (16, 31), (5, 4)]
)
def test_round_tokens_cover_exactly_the_range(first, last):
    tokens = set(round_tokens(first, last))
    covered = [
        n for n in range(800) if tokens & set(facet_tokens(0, 0, 0, n).split()[3:])
    ]
    assert covered == list(range(first, last + 1))
    assert len(tokens) <= 2 * 15 + 2 * 15 + 3


def test_filters_choose_rows_without_changing_scores(table):
    add(table, "lock file", "lock lock", group=1, kind=1)
    (row_id,) = add(table, "lock here", group=12, kind=2, tool=3)
    plain = dict(table.search('"lock"', 10, 99))
    assert table.search('"lock"', 10, 99, without=["g1"]) == [(row_id, plain[row_id])]
    assert len(table.search('"lock"', 10, 99, only=["t0"])) == 2
    assert not table.search('"lock"', 10, 99, only=["t0"], without=["k1"])


def test_facets_are_not_text(table):
    add(table, "plain words", group=7)
    assert table.search('"g7"', 5, 99) == []


def test_rows_of_an_unfinished_step_are_not_found_and_hide_nothing(table):
    done = add(table, *(f"lock and more words {i}" for i in range(3)))
    add(table, *["lock"] * 9)
    found = table.search('"lock"', 3, done[-1])
    assert sorted(row_id for row_id, _ in found) == done


def test_ids_of_deleted_rows_are_not_used_again(table):
    ids = add(table, "row 0", "row 1")
    end = table.add_end_mark()
    table.delete([ids[1]])
    assert add(table, "later")[0] > end
    assert [row[1] for row in table.read(1, 10)] == ["row 0", "later"]
    assert table.get(ids[1]) is None


def test_text_comes_back_as_it_was(table):
    (row_id,) = add(table, "生態瓶 and lock")
    assert table.get(row_id)[0] == "生態瓶 and lock"
