"""Unit tests for :mod:`kohakuterrarium.session.memory.tables.previous`."""

import numpy as np
import pytest
from kohakuvault import KVault

from kohakuterrarium.session.memory.resources import MemoryResources
from kohakuterrarium.session.memory.tables import previous as previous_module
from kohakuterrarium.session.memory.tables.previous import PreviousIndex
from tests.unit.session.memory.former_index import write_former_index

TEXTS = {"alice": ["one", "two"], "a:b": ["three"]}
VECTORS = {"one": [1.0, 0.0], "three": [0.0, 1.0]}


@pytest.fixture
def open_previous(tmp_path):
    path = str(tmp_path / "old.kohakutr")
    resources = MemoryResources(path)
    state = resources.open(KVault, path, table="memory_state")
    state.enable_auto_pack()
    yield lambda: PreviousIndex(resources, path, state), path, state
    resources.close()


def test_a_file_without_it_has_nothing_to_remove(open_previous):
    build, _, state = open_previous
    state["index:head"] = {"version": 1}
    previous = build()
    assert not previous.exists and previous.dimensions == []
    assert previous.counts() == (0, 0) and list(previous.agents()) == []
    assert not previous.remove_step()
    assert "index:head" in state


def test_it_is_counted_and_its_agents_are_named(open_previous):
    build, path, _ = open_previous
    write_former_index(path, TEXTS, vectors=VECTORS)
    previous = build()
    assert previous.exists and previous.dimensions == [2]
    assert previous.counts() == (3, 2)
    assert previous.names == ["a:b", "alice"]
    assert set(previous.agents()) == {"a:b", "alice"}


def test_vectors_are_found_by_the_text_they_were_made_of(open_previous):
    build, path, _ = open_previous
    write_former_index(path, TEXTS, vectors=VECTORS)
    previous = build()
    assert previous.prepare_reuse(2, 1)
    while previous.prepare_reuse(2, 1):
        pass
    three, none, one = previous.reuse(2, ["three", "two", "one"])
    assert none is None
    assert np.allclose(three, [0, 1]) and np.allclose(one, [1, 0])


def test_removal_can_keep_the_vectors_and_forgets_the_rest_at_the_end(
    open_previous, monkeypatch
):
    monkeypatch.setattr(previous_module, "_CLEAR_ROWS", 0)
    build, path, state = open_previous
    write_former_index(path, TEXTS, vectors=VECTORS)
    state["index:head"] = {"version": 1}
    previous = build()
    steps = 0
    while previous.remove_step(1, vectors=False):
        steps += 1
    assert steps == 3 and previous.exists
    assert previous.counts() == (0, 2)
    assert not previous.remove_step(1)
    assert not previous.exists and not build().exists
    assert state["index:head"] == {"version": 1}
    assert "alice:indexed_events" not in state and "vec_dimensions" not in state
