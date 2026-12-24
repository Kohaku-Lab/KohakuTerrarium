"""Which creature a name or an id in an address means."""

import pytest
from fastapi import HTTPException

from kohakuterrarium.api.routes.sessions_v2._helpers import (
    resolve_connect_target_id,
    resolve_creature_id,
)
from kohakuterrarium.terrarium.service.service import CreatureInfo


def _info(creature_id, name, graph_id="g", config_name=""):
    return CreatureInfo(
        creature_id=creature_id,
        name=name,
        graph_id=graph_id,
        is_running=True,
        is_privileged=False,
        parent_creature_id=None,
        listen_channels=(),
        send_channels=(),
        config_name=config_name,
    )


class _Service:
    """Creatures of several sessions; ``graph_a`` and ``graph_b`` are one team."""

    _cluster_links = {
        frozenset({("w1", "graph_a"), ("w2", "graph_b")}),
        frozenset({("w3", "graph_x"), ("w4", "graph_y")}),
    }
    creatures = [
        _info("cat-1", "cat", "g1"),
        _info("cat-2", "cat", "g2"),
        _info("dog-1", "display", "g1", config_name="configured"),
        _info("cid-a", "alpha", "graph_a"),
        _info("cid-b", "bravo", "graph_b"),
        _info("cid-y", "yankee", "graph_y"),
        # ``sam`` is called max now, and rex took the name.
        _info("sam", "max", "g3", config_name="sam"),
        _info("rex", "sam", "g3", config_name="rex"),
        _info("first-id", "second-id", "g4"),
        _info("second-id", "other", "g4"),
    ]

    async def list_creatures(self):
        return self.creatures


@pytest.mark.parametrize(
    "asked, session, expected",
    [
        ("cat-1", None, "cat-1"),
        ("display", None, "dog-1"),
        ("configured", None, "dog-1"),
        ("nope", None, 404),
        # The same creature runs in two sessions.
        ("cat", None, 409),
        ("cat", "g1", "cat-1"),
        ("cat", "g2", "cat-2"),
        ("cat-1", "g2", 404),
        # A session on several machines is one, whichever part is named.
        ("cid-b", "graph_a", "cid-b"),
        ("bravo", "graph_a", "cid-b"),
        ("cid-b", "graph_b", "cid-b"),
        ("cid-y", "graph_x", "cid-y"),
        ("cid-y", "graph_a", 404),
        ("cat-1", "graph_a", 404),
        ("second-id", "g4", "second-id"),
        ("sam", "g3", "rex"),
        ("rex", "g3", "rex"),
    ],
)
async def test_a_name_means_one_creature_of_its_session(asked, session, expected):
    if isinstance(expected, str):
        assert await resolve_creature_id(_Service(), asked, session) == expected
        return
    with pytest.raises(HTTPException) as refused:
        await resolve_creature_id(_Service(), asked, session)
    assert refused.value.status_code == expected


async def test_an_id_that_was_a_name_too_and_a_creature_of_another_session():
    assert await resolve_creature_id(_Service(), "sam", by_id=True) == "sam"
    assert await resolve_connect_target_id(_Service(), "cat-2", "g1") == "cat-2"
    with pytest.raises(HTTPException) as refused:
        await resolve_connect_target_id(_Service(), "alpha", "g1")
    assert refused.value.status_code == 404


async def test_a_lost_connection_is_not_a_missing_creature():
    class Lost(_Service):
        async def list_creatures(self):
            raise RuntimeError("link dead")

    for resolve in (resolve_creature_id, resolve_connect_target_id):
        with pytest.raises(HTTPException) as refused:
            await resolve(Lost(), "alice", "g1")
        assert refused.value.status_code == 503
