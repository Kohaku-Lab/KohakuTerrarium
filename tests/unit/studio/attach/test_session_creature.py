"""Which creature a name or id in an address means, and in whose session."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.studio.attach.session_creature import (
    ANY_SESSION,
    find_session_creature,
    pick_creature,
)


def _info(creature_id, name, graph_id="g", **more):
    unset = {"is_privileged": False, "config_name": "", "former_names": ()}
    about = unset | {"former_ids": ()} | more
    return SimpleNamespace(
        creature_id=creature_id, name=name, graph_id=graph_id, **about
    )


BOSS = _info("boss_1", "boss", is_privileged=True)
NAMED_ROOT = _info("x_1", "root")
ROOT_BY_ID = _info("root", "other")
ZED = _info("a_1", "zed", config_name="alice", former_names=("amy",))
CAT = _info("c_1", "cat", former_names=("amy",))
ALICE = _info("b_1", "alice")
# Its id is a name that it gave up.
FIRST = _info("alice", "zed", config_name="alice")
AGAIN = _info("a_2", "zed", former_ids=("a", "both"))
CALLED_A = _info("c_1", "a")
OTHER = _info("b_2", "bob", former_ids=("both",))


@pytest.mark.parametrize(
    "there, asked, meant",
    [
        # An id goes before a name, and a name before what ``root`` stands for.
        ([BOSS, NAMED_ROOT, ROOT_BY_ID], "root", ROOT_BY_ID),
        ([BOSS, NAMED_ROOT], "root", NAMED_ROOT),
        ([NAMED_ROOT, BOSS], "boss", BOSS),
        ([BOSS], "root", BOSS),
        ([ZED], "root", None),
        ([], "a", None),
        # Earlier names, unless somebody has the name now or two gave it up.
        ([ZED], "zed", ZED),
        ([ZED], "alice", ZED),
        ([ZED], "amy", ZED),
        ([ZED, ALICE], "alice", ALICE),
        ([ZED, CAT], "amy", None),
        ([FIRST], "alice", FIRST),
        ([FIRST, ALICE], "alice", ALICE),
        # The id of an earlier run.
        ([AGAIN, OTHER], "a", AGAIN),
        ([AGAIN, OTHER], "both", None),
        ([AGAIN, CALLED_A], "a", CALLED_A),
    ],
)
def test_who_is_meant(there, asked, meant):
    assert pick_creature(there, asked) is meant


def test_the_id_of_an_earlier_run_counts_in_one_session_only():
    assert pick_creature([AGAIN], "a", one_session=False) is None


async def test_a_session_finds_only_its_own():
    alice, twin = _info("a_1", "alice", "g1"), _info("a_2", "alice", "g2")
    bob = _info("b_1", "bob", "g2", is_privileged=True)
    carol = _info("c_1", "carol", "g3")

    class Service:
        # The sessions g1 and g3 are one, on two machines.
        _cluster_links = {frozenset({("w1", "g1"), ("w2", "g3")})}

        async def list_creatures(self):
            return [bob, twin, alice, carol]

    async def found(session, name):
        return await find_session_creature(Service(), session, name)

    for name in ("b_1", "bob", "root", "a_2"):
        assert await found("g1", name) is None, name
    assert [await found(one, "alice") for one in ("g1", "g2")] == [alice, twin]
    assert await found("g2", "b_1") is bob
    assert await found("gone", "alice") is None
    assert await found("g1", "carol") is carol and await found("g3", "a_1") is alice
    assert await found("g2", "carol") is None
    assert await found(ANY_SESSION, "bob") is bob
