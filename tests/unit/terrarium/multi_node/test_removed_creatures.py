"""Unit tests for :mod:`kohakuterrarium.terrarium.multi_node.away.removed_creatures`."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.terrarium.multi_node.away.removed_creatures import (
    RemovedCreature,
    RemovedCreatures,
)
from kohakuterrarium.terrarium.multi_node.record import (
    HostRecord,
    held_before,
    put_back,
)
from kohakuterrarium.terrarium.tools.across import later_text

ANN = RemovedCreature(
    "ann_2", frozenset({"ann_1"}), "ann", "w1", "p1", "g1", subtree=True, by_user=True
)


def test_the_next_process_reads_the_same_note(tmp_path):
    shelf = MessageShelf(tmp_path / "waiting.db")
    notes, later = RemovedCreatures(), RemovedCreatures()
    notes.keep_on(shelf.line("creatures"))
    notes.add(ANN)
    later.keep_on(shelf.line("creatures"))
    assert later.everything() == [ANN]
    assert later.names({"g1"}) == {"ann", "ann_2"} and later.graphs() == {"g1"}
    shelf.close()


@pytest.mark.parametrize(
    ("creature", "former", "graph", "machine", "same"),
    [
        ("ann_2", (), "g1", "w1", True),
        # The session was resumed elsewhere, where the creature got a new id.
        ("ann_3", ("ann_2",), "g1", "w2", True),
        # Its graph fell apart on its machine.
        ("ann_2", (), "g9", "w1", True),
        # A fork of the session runs somewhere else.
        ("ann_2", (), "g9", "w2", False),
        ("ann_4", ("ann_2",), "g9", "w1", False),
        ("bob", (), "g1", "w1", False),
    ],
)
def test_which_creature_a_note_means(creature, former, graph, machine, same):
    one = SimpleNamespace(creature_id=creature, former_ids=former, graph_id=graph)
    assert ANN.is_it(one, machine) is same


def test_a_resume_that_failed_leaves_the_note():
    service = SimpleNamespace(_record=HostRecord())
    notes = service._record.removed_creatures
    notes.add(ANN)
    before = held_before(service, "g1")
    service._record.forget(["g1"])
    assert not notes
    put_back(service, before)
    assert notes.everything() == [ANN]


def test_a_creature_that_is_only_held_back_is_not_gone():
    notes = RemovedCreatures()
    held = replace(ANN, action="stop")
    notes.add(held)
    assert notes.names({"g1"}) == notes.graphs() == set()
    assert notes.held_back("g1") == {"ann_2": "stop"} and notes.held_back("g2") == {}
    assert RemovedCreature.from_data(held.to_data()) == held
    notes.add(ANN)
    assert notes.everything() == [ANN] and notes.held_back("g1") == {}
    notes.withdraw("ann_2")
    assert not notes


def test_the_sentence_names_each_machine_once():
    waiting = [
        {"name": name, "machine": machine}
        for name, machine in (("a", "w1"), ("b", "w1"), ("c", "w2"))
    ]
    assert later_text(waiting) == (
        "Still to be removed: a, b on 'w1', as soon as that machine is back; "
        "c on 'w2', as soon as that machine is back."
    )
    assert later_text([]) == ""
