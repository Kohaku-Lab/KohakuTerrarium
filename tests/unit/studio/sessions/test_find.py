"""Which creature a client means by an id, a shown name or an earlier name."""

import pytest

from kohakuterrarium.studio.node.attach.input_ops import addressed_name
from kohakuterrarium.studio.node.find import find_addressed, find_creature
from kohakuterrarium.terrarium.creature.naming import rename_creature
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


async def test_names_follow_renames_and_ids_do_not():
    engine = (
        await TestTerrariumBuilder().with_creature("sam").with_creature("rex").build()
    )
    sam, rex = engine.get_creature("sam"), engine.get_creature("rex")
    graph_id = sam.graph_id
    rename_creature(engine, sam, "max")
    for find in (find_creature, find_addressed):
        for name in ("sam", "max"):
            assert find(engine, graph_id, name) is sam
        with pytest.raises(KeyError):
            find(engine, graph_id, "nobody")

    rename_creature(engine, rex, "sam")
    assert find_addressed(engine, graph_id, "sam") is rex
    assert find_creature(engine, graph_id, "sam") is sam
    # Being called like another creature's id does not take the id over.
    rename_creature(engine, sam, "sam-again")
    rename_creature(engine, rex, "rex")
    rename_creature(engine, sam, "sam")
    assert find_addressed(engine, graph_id, "sam") is sam
    assert find_addressed(engine, graph_id, "max") is sam
    await engine.shutdown()


async def test_frames_carry_the_name_the_client_used():
    engine = await TestTerrariumBuilder().with_creature("sam").build()
    sam = engine.get_creature("sam")
    rename_creature(engine, sam, "max")
    assert addressed_name(sam, "sam") == "sam"
    assert addressed_name(sam, " max ") == "max"
    assert addressed_name(sam, "root") == addressed_name(sam, None) == "max"
    assert addressed_name(sam, "root", "sam") == "sam"
    await engine.shutdown()
