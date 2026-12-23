"""Unit tests for :mod:`kohakuterrarium.studio.attach.session_creature`."""

from types import SimpleNamespace

from kohakuterrarium.studio.attach.session_creature import (
    ANY_SESSION,
    find_session_creature,
    pick_creature,
)


def _info(
    creature_id, name, graph_id, *, privileged=False, config="", former=(), ids=()
):
    return SimpleNamespace(
        creature_id=creature_id,
        name=name,
        graph_id=graph_id,
        is_privileged=privileged,
        config_name=config,
        former_names=former,
        former_ids=ids,
    )


class _Service:
    def __init__(self, *infos, links=()):
        self._infos = infos
        self._cluster_links = {frozenset(link) for link in links}

    async def list_creatures(self):
        return self._infos


class TestPickCreature:
    def test_id_beats_name_beats_root_alias(self):
        boss = _info("boss_1", "boss", "g", privileged=True)
        named = _info("x_1", "root", "g")
        by_id = _info("root", "other", "g")
        assert pick_creature([boss, named, by_id], "root") is by_id
        assert pick_creature([boss, named], "root") is named
        assert pick_creature([named, boss], "boss") is boss
        assert pick_creature([boss], "root") is boss

    def test_a_renamed_creature_answers_to_its_earlier_names(self):
        renamed = _info("a_1", "zed", "g", config="alice", former=("amy",))
        for name in ("zed", "alice", "amy"):
            assert pick_creature([renamed], name) is renamed
        # A current name wins, and a name two creatures gave up means neither.
        current = _info("b_1", "alice", "g")
        assert pick_creature([renamed, current], "alice") is current
        twin = _info("c_1", "cat", "g", former=("amy",))
        assert pick_creature([renamed, twin], "amy") is None

    def test_an_id_given_up_as_a_name_means_the_creature_now_shown_so(self):
        renamed = _info("alice", "zed", "g", config="alice")
        assert pick_creature([renamed], "alice") is renamed
        current = _info("b_1", "alice", "g")
        assert pick_creature([renamed, current], "alice") is current

    def test_the_id_of_an_earlier_run_counts_in_one_session_when_it_is_unique(self):
        resumed = _info("a_2", "zed", "g", ids=("a", "both"))
        other = _info("b_2", "bob", "g", ids=("both",))
        assert pick_creature([resumed, other], "a") is resumed
        assert pick_creature([resumed, other], "a", one_session=False) is None
        assert pick_creature([resumed, other], "both") is None
        current = _info("c_1", "a", "g")
        assert pick_creature([resumed, current], "a") is current

    def test_no_match(self):
        assert pick_creature([_info("a_1", "a", "g")], "root") is None
        assert pick_creature([], "a") is None


class TestFindSessionCreature:
    async def test_other_sessions_are_never_found(self):
        mine = _info("a_1", "alice", "g1")
        other = _info("b_1", "bob", "g2", privileged=True)
        service = _Service(other, mine)
        for ref in ("b_1", "bob", "root"):
            assert await find_session_creature(service, "g1", ref) is None
        assert await find_session_creature(service, "g1", "alice") is mine
        assert await find_session_creature(service, "g2", "b_1") is other
        assert await find_session_creature(service, "gone", "alice") is None

    async def test_same_name_resolves_inside_the_session(self):
        first = _info("a_1", "alice", "g1")
        second = _info("a_2", "alice", "g2")
        service = _Service(first, second)
        assert await find_session_creature(service, "g2", "alice") is second

    async def test_cluster_scope_covers_every_member_graph(self):
        alpha = _info("a_1", "alpha", "g1")
        bravo = _info("b_1", "bravo", "g2")
        other = _info("c_1", "carol", "g3")
        service = _Service(alpha, bravo, other, links=[(("w1", "g1"), ("w2", "g2"))])
        assert await find_session_creature(service, "g1", "bravo") is bravo
        assert await find_session_creature(service, "g2", "a_1") is alpha
        assert await find_session_creature(service, "g1", "c_1") is None

    async def test_any_session_searches_all(self):
        other = _info("b_1", "bob", "g2")
        service = _Service(_info("a_1", "alice", "g1"), other)
        assert await find_session_creature(service, ANY_SESSION, "b_1") is other
        assert await find_session_creature(service, ANY_SESSION, "bob") is other
