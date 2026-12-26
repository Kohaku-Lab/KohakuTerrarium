"""Whom a client means by a name that another had, and by ``root``."""

import pytest

from kohakuterrarium.studio.node.attach.input_ops import addressed_name
from kohakuterrarium.studio.node.find import find_addressed, find_creature
from kohakuterrarium.terrarium.creature.naming import rename_creature
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


async def test_a_name_given_up_means_who_is_shown_so_now():
    """The id of a creature is the name it was given first."""
    async with (
        await TestTerrariumBuilder().with_creature("sam").with_creature("rex").build()
    ) as engine:
        sam, rex = engine.get_creature("sam"), engine.get_creature("rex")
        rename_creature(engine, sam, "max")
        assert find_addressed(engine, sam.graph_id, "sam") is sam
        rename_creature(engine, rex, "sam")
        assert find_addressed(engine, sam.graph_id, "sam") is rex
        assert find_creature(engine, sam.graph_id, "sam") is sam
        # Being called like the id of another does not take the id over.
        for creature, name in ((sam, "sam-again"), (rex, "rex"), (sam, "sam")):
            rename_creature(engine, creature, name)
        assert find_addressed(engine, sam.graph_id, "sam") is sam


async def test_root_is_the_first_privileged_creature_of_its_session():
    async with (
        await TestTerrariumBuilder().with_creature("sam").with_creature("rex").build()
    ) as engine:
        rex = engine.get_creature("rex")
        with pytest.raises(KeyError):
            find_creature(engine, rex.graph_id, "root")
        rex.is_privileged = True
        assert find_creature(engine, rex.graph_id, "root") is rex
        # Its frames carry its name, or the one that the client chose.
        assert addressed_name(rex, "root") == "rex"
        assert addressed_name(rex, "root", "sam") == "sam"
