"""Unit tests for :mod:`kohakuterrarium.terrarium.graph.topology`."""

import pytest

from kohakuterrarium.terrarium.graph.topology import (
    ChannelInfo,
    GraphTopology,
    TopologyDelta,
    TopologyState,
    _merge_graphs,
    add_channel,
    add_creature,
    connect,
    disconnect,
    enroll_members,
    find_components,
    link_parent,
    new_graph_id,
    remove_channel,
    remove_creature,
    rename_channel,
    set_listen,
    set_member_group,
    set_send,
    successor,
    update_channel,
)

# ── dataclasses ──────────────────────────────────────────────────


class TestChannelInfo:
    def test_default_description(self):
        c = ChannelInfo(name="x")
        assert c.name == "x"
        assert c.description == ""

    def test_frozen(self):
        c = ChannelInfo(name="x")
        with pytest.raises(Exception):
            c.name = "y"  # type: ignore


class TestGraphTopology:
    def test_has_creature(self):
        g = GraphTopology(graph_id="g1")
        assert not g.has_creature("c1")
        g.creature_ids.add("c1")
        assert g.has_creature("c1")

    def test_has_channel(self):
        g = GraphTopology(graph_id="g1")
        assert not g.has_channel("x")
        g.channels["x"] = ChannelInfo(name="x")
        assert g.has_channel("x")


class TestTopologyState:
    def test_empty_counts(self):
        s = TopologyState()
        assert s.creature_count() == 0
        assert s.graph_count() == 0

    def test_graph_of_unknown_raises(self):
        s = TopologyState()
        with pytest.raises(KeyError):
            s.graph_of("nope")


# ── new_graph_id ─────────────────────────────────────────────────


class TestNewGraphId:
    def test_unique(self):
        a = new_graph_id()
        b = new_graph_id()
        assert a != b
        assert a.startswith("graph_")


# ── add_creature ─────────────────────────────────────────────────


class TestAddCreature:
    def test_creates_singleton_graph(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        assert s.creature_count() == 1
        assert s.graph_count() == 1
        assert s.creature_to_graph["c1"] == gid

    def test_join_existing_graph(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        add_creature(s, "c2", graph_id=gid)
        assert s.creature_count() == 2
        # Still one graph.
        assert s.graph_count() == 1

    def test_duplicate_raises(self):
        s = TopologyState()
        add_creature(s, "c1")
        with pytest.raises(ValueError, match="already exists"):
            add_creature(s, "c1")

    def test_unknown_graph_raises(self):
        s = TopologyState()
        with pytest.raises(KeyError):
            add_creature(s, "c1", graph_id="ghost")


# ── remove_creature ──────────────────────────────────────────────


class TestRenameChannel:
    def test_preserves_graph_edges_and_description(self):
        state = TopologyState()
        gid = add_creature(state, "a")
        add_creature(state, "b", graph_id=gid)
        add_channel(state, gid, "old", description="Shared work")
        set_send(state, "a", "old", sending=True)
        set_listen(state, "b", "old", listening=True)
        graph = state.graphs[gid]
        renamed = rename_channel(state, gid, "old", "new")
        assert renamed.name == "new"
        assert renamed.description == "Shared work"
        assert graph.send_edges["a"] == {"new"}
        assert graph.listen_edges["b"] == {"new"}
        assert state.creature_to_graph == {"a": gid, "b": gid}
        assert list(state.graphs) == [gid]
        assert rename_channel(state, gid, "new", "new") is renamed
        add_channel(state, gid, "taken")
        with pytest.raises(ValueError):
            rename_channel(state, gid, "new", "taken")
        assert graph.channels["new"] is renamed
        with pytest.raises(KeyError):
            rename_channel(state, gid, "missing", "other")


class TestRemoveCreature:
    def test_remove_only_creature_drops_graph(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        delta = remove_creature(s, "c1")
        assert delta.kind == "nothing"
        assert s.graph_count() == 0
        assert gid not in s.graphs

    def test_remove_one_of_many(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        add_creature(s, "c2", graph_id=gid)
        # Connect them so they really are one component.
        connect(s, "c1", "c2", channel="ch")
        delta = remove_creature(s, "c2")
        assert delta.kind == "nothing"
        assert s.creature_count() == 1

    def test_split_false_keeps_unconnected_members_together(self):
        s = TopologyState()
        gid = add_creature(s, "a")
        add_creature(s, "b", graph_id=gid)
        add_creature(s, "new", graph_id=gid)
        delta = remove_creature(s, "new", split=False)
        assert delta.kind == "nothing"
        assert s.graph_count() == 1
        assert s.graphs[gid].creature_ids == {"a", "b"}
        add_creature(s, "new2", graph_id=gid)
        assert remove_creature(s, "new2").kind == "split"
        assert s.graph_count() == 2


class TestCreatureOrder:
    IDS = ["z", "m", "a", "k", "b"]

    def _graph(self, ids=None):
        s = TopologyState()
        ids = ids or self.IDS
        gid = add_creature(s, ids[0])
        for cid in ids[1:]:
            add_creature(s, cid, graph_id=gid)
        return s, gid

    def test_members_stay_in_the_order_they_joined(self):
        s, gid = self._graph()
        assert list(s.graphs[gid].creature_ids) == self.IDS
        enroll_members(s, gid)
        remove_creature(s, "m")
        add_creature(s, "m", graph_id=gid)
        assert list(s.graphs[gid].creature_ids) == ["z", "a", "k", "b", "m"]

    def test_a_merge_puts_the_joining_graph_after_the_first(self):
        s, gid = self._graph(["z", "m"])
        other = add_creature(s, "k")
        add_creature(s, "a", graph_id=other)
        _merge_graphs(s, gid, other)
        assert list(s.graphs[gid].creature_ids) == ["z", "m", "k", "a"]

    def test_a_split_keeps_the_order_on_each_side(self):
        s, gid = self._graph()
        for pair in (("b", "z"), ("z", "a"), ("k", "m")):
            connect(s, *pair, channel="-".join(pair))
        delta = remove_channel(s, gid, add_channel(s, gid, "spare").name)
        assert delta.kind == "split"
        sides = [list(s.graphs[g].creature_ids) for g in delta.new_graph_ids]
        assert sides == [["z", "a", "b"], ["m", "k"]]


# ── parent links ─────────────────────────────────────────────────


class TestParentLinks:
    def _team(self):
        """root -ch- bob, plus a channel-less child linked to root."""
        s = TopologyState()
        gid = add_creature(s, "root")
        add_creature(s, "bob", graph_id=gid)
        connect(s, "root", "bob", channel="ch")
        add_creature(s, "kid", graph_id=gid)
        return s, gid

    def test_link_requires_same_graph_and_distinct_ids(self):
        s, gid = self._team()
        other = add_creature(s, "stranger")
        assert other != gid
        assert link_parent(s, "stranger", "root") is False
        assert link_parent(s, "root", "root") is False
        assert link_parent(s, "ghost", "root") is False
        assert s.graphs[gid].parent_links == {}
        assert link_parent(s, "kid", "root") is True
        assert s.graphs[gid].parent_links == {"kid": "root"}

    def test_link_connects_like_a_channel(self):
        s, gid = self._team()
        assert len(find_components(s.graphs[gid])) == 2
        link_parent(s, "kid", "root")
        assert find_components(s.graphs[gid]) == [{"root", "bob", "kid"}]

    def test_linked_child_survives_a_split_elsewhere(self):
        s, gid = self._team()
        link_parent(s, "kid", "root")
        delta = remove_creature(s, "bob")
        assert delta.kind == "nothing"
        assert s.creature_to_graph["kid"] == gid
        assert s.graphs[gid].creature_ids == {"root", "kid"}

    def test_unlinked_child_splits_off(self):
        s, gid = self._team()
        assert remove_creature(s, "bob").kind == "split"
        assert s.creature_to_graph["kid"] != s.creature_to_graph["root"]

    def test_removing_the_parent_drops_its_links(self):
        s, gid = self._team()
        link_parent(s, "kid", "root")
        delta = remove_creature(s, "root")
        assert delta.kind == "split"
        assert all(not g.parent_links for g in s.graphs.values())

    def test_removing_the_child_drops_its_link(self):
        s, gid = self._team()
        link_parent(s, "kid", "root")
        remove_creature(s, "kid")
        assert s.graphs[gid].parent_links == {}

    def test_merge_keeps_links_and_split_partitions_them(self):
        s = TopologyState()
        g1 = add_creature(s, "a")
        add_creature(s, "a_kid", graph_id=g1)
        link_parent(s, "a_kid", "a")
        g2 = add_creature(s, "b")
        add_creature(s, "b_kid", graph_id=g2)
        link_parent(s, "b_kid", "b")
        _, delta = connect(s, "a", "b", channel="bridge")
        assert delta.kind == "merge"
        merged = s.graph_of("a")
        assert merged.parent_links == {"a_kid": "a", "b_kid": "b"}

        assert (merged.graph_id, successor(s.went_on, g2)) == (g1, g1)
        add_creature(s, "c")
        connect(s, "c", "a", channel="further")
        assert successor(s.went_on, g2) == s.graph_of("a").graph_id != g1
        assert successor(s.went_on, s.graph_of("a").graph_id) is None
        disconnect(s, "c", "a", channel="further")

        delta = disconnect(s, "a", "b", channel="bridge")
        assert delta.kind == "split"
        assert s.graph_of("a").parent_links == {"a_kid": "a"}
        assert s.graph_of("b").parent_links == {"b_kid": "b"}
        assert s.graph_of("a_kid") is s.graph_of("a")
        assert s.graph_of("b_kid") is s.graph_of("b")


# ── member groups ────────────────────────────────────────────────


class TestMemberGroups:
    def _session(self):
        """Three creatures in one graph, none sharing a channel."""
        s = TopologyState()
        gid = add_creature(s, "a")
        add_creature(s, "b", graph_id=gid)
        add_creature(s, "c", graph_id=gid)
        return s, gid

    def test_enrolled_members_connect_like_a_channel(self):
        s, gid = self._session()
        assert len(find_components(s.graphs[gid])) == 3
        key = enroll_members(s, gid)
        assert s.graphs[gid].member_groups == {"a": key, "b": key, "c": key}
        assert find_components(s.graphs[gid]) == [{"a", "b", "c"}]

    def test_unrelated_changes_keep_enrolled_members(self):
        s, gid = self._session()
        enroll_members(s, gid)
        add_channel(s, gid, "scratch")
        assert remove_channel(s, gid, "scratch").kind == "nothing"
        connect(s, "a", "b", channel="ops")
        assert disconnect(s, "a", "b", channel="ops").kind == "nothing"
        assert s.graph_count() == 1
        assert s.graphs[gid].creature_ids == {"a", "b", "c"}

    def test_removing_the_first_member_keeps_the_rest(self):
        s, gid = self._session()
        key = enroll_members(s, gid)
        assert remove_creature(s, "a").kind == "nothing"
        assert s.graphs[gid].creature_ids == {"b", "c"}
        assert s.graphs[gid].member_groups == {"b": key, "c": key}

    def test_unenrolled_newcomer_still_splits_off(self):
        s, gid = self._session()
        enroll_members(s, gid)
        add_creature(s, "x", graph_id=gid)
        delta = remove_creature(s, "c")
        assert delta.kind == "split"
        assert s.graphs[gid].creature_ids == {"a", "b"}
        assert "c" not in s.graphs[gid].member_groups
        assert "x" not in s.graphs[gid].member_groups
        assert s.graph_of("x").graph_id != gid

    def test_merge_unions_groups_and_split_keeps_each_group_whole(self):
        s = TopologyState()
        g1 = add_creature(s, "a")
        add_creature(s, "b", graph_id=g1)
        k1 = enroll_members(s, g1)
        g2 = add_creature(s, "c")
        add_creature(s, "d", graph_id=g2)
        k2 = enroll_members(s, g2)
        connect(s, "a", "c", channel="bridge")
        assert s.graph_count() == 1
        assert s.graph_of("a").member_groups == {"a": k1, "b": k1, "c": k2, "d": k2}
        assert disconnect(s, "a", "c", channel="bridge").kind == "split"
        assert s.graph_of("a").creature_ids == {"a", "b"}
        assert s.graph_of("c").creature_ids == {"c", "d"}
        assert s.graph_of("a").member_groups == {"a": k1, "b": k1}
        assert s.graph_of("c").member_groups == {"c": k2, "d": k2}

    def test_enroll_unknown_graph_raises(self):
        with pytest.raises(KeyError):
            enroll_members(TopologyState(), "ghost")

    def test_set_member_group_restores_a_saved_key(self):
        s, gid = self._session()
        set_member_group(s, "a", "members_saved")
        set_member_group(s, "b", "members_saved")
        assert find_components(s.graphs[gid]) in (
            [{"a", "b"}, {"c"}],
            [{"c"}, {"a", "b"}],
        )
        with pytest.raises(KeyError):
            set_member_group(s, "ghost", "members_saved")


# ── add_channel / remove_channel ─────────────────────────────────


class TestAddRemoveChannel:
    def test_add_channel(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        info = add_channel(s, gid, "ch")
        assert info.name == "ch"
        assert s.graphs[gid].has_channel("ch")

    def test_add_duplicate_channel_raises(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        add_channel(s, gid, "ch")
        with pytest.raises(ValueError, match="already declared"):
            add_channel(s, gid, "ch")

    def test_add_channel_unknown_graph(self):
        s = TopologyState()
        with pytest.raises(KeyError):
            add_channel(s, "ghost", "ch")

    def test_remove_channel(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        add_channel(s, gid, "ch")
        delta = remove_channel(s, gid, "ch")
        assert delta.kind == "nothing"
        assert not s.graphs[gid].has_channel("ch")

    def test_remove_unknown_channel_raises(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        with pytest.raises(KeyError):
            remove_channel(s, gid, "nope")

    def test_remove_channel_unknown_graph(self):
        s = TopologyState()
        with pytest.raises(KeyError):
            remove_channel(s, "ghost", "ch")

    def test_remove_channel_drops_edges(self):
        # Use a third anchoring creature so the graph doesn't split when
        # the channel is removed — the anchor keeps c1 and c2 in the
        # same component via a separate channel.
        s = TopologyState()
        gid = add_creature(s, "c1")
        add_creature(s, "c2", graph_id=gid)
        add_creature(s, "anchor", graph_id=gid)
        add_channel(s, gid, "ch")
        add_channel(s, gid, "anchor_ch")
        set_send(s, "c1", "ch", sending=True)
        set_listen(s, "c2", "ch", listening=True)
        # Anchor links c1 and c2 even without ``ch``.
        set_send(s, "c1", "anchor_ch", sending=True)
        set_send(s, "c2", "anchor_ch", sending=True)
        set_listen(s, "anchor", "anchor_ch", listening=True)
        remove_channel(s, gid, "ch")
        assert "ch" not in s.graphs[gid].send_edges["c1"]
        assert "ch" not in s.graphs[gid].listen_edges["c2"]

    def test_remove_channel_may_split(self):
        # Two creatures only connected via the channel — removing it
        # should split the graph into two.
        s = TopologyState()
        gid = add_creature(s, "c1")
        add_creature(s, "c2", graph_id=gid)
        add_channel(s, gid, "ch")
        set_send(s, "c1", "ch", sending=True)
        set_listen(s, "c2", "ch", listening=True)
        delta = remove_channel(s, gid, "ch")
        assert delta.kind == "split"
        assert s.graph_count() == 2


# ── set_listen / set_send ────────────────────────────────────────


class TestSetEdges:
    def test_set_listen_toggle(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        add_channel(s, gid, "ch")
        set_listen(s, "c1", "ch", listening=True)
        assert "ch" in s.graphs[gid].listen_edges["c1"]
        set_listen(s, "c1", "ch", listening=False)
        assert "ch" not in s.graphs[gid].listen_edges["c1"]

    def test_set_send_toggle(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        add_channel(s, gid, "ch")
        set_send(s, "c1", "ch", sending=True)
        assert "ch" in s.graphs[gid].send_edges["c1"]
        set_send(s, "c1", "ch", sending=False)
        assert "ch" not in s.graphs[gid].send_edges["c1"]

    def test_set_listen_unknown_channel(self):
        s = TopologyState()
        add_creature(s, "c1")
        with pytest.raises(KeyError):
            set_listen(s, "c1", "nope", listening=True)

    def test_set_send_unknown_channel(self):
        s = TopologyState()
        add_creature(s, "c1")
        with pytest.raises(KeyError):
            set_send(s, "c1", "nope", sending=True)


# ── connect ──────────────────────────────────────────────────────


class TestConnect:
    def test_merges_graphs(self):
        s = TopologyState()
        add_creature(s, "c1")
        add_creature(s, "c2")
        assert s.graph_count() == 2
        name, delta = connect(s, "c1", "c2", channel="ch")
        assert name == "ch"
        assert delta.kind == "merge"
        assert s.graph_count() == 1

    def test_auto_named_channel(self):
        s = TopologyState()
        add_creature(s, "c1")
        add_creature(s, "c2")
        name, _ = connect(s, "c1", "c2")
        assert name.startswith("c1__c2__")

    def test_unknown_sender(self):
        s = TopologyState()
        add_creature(s, "c2")
        with pytest.raises(KeyError):
            connect(s, "ghost", "c2")

    def test_unknown_receiver(self):
        s = TopologyState()
        add_creature(s, "c1")
        with pytest.raises(KeyError):
            connect(s, "c1", "ghost")

    def test_intra_graph_no_merge(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        add_creature(s, "c2", graph_id=gid)
        name, delta = connect(s, "c1", "c2", channel="ch")
        # Same graph already; no merge.
        assert delta.kind == "nothing"


# ── disconnect ───────────────────────────────────────────────────


class TestDisconnect:
    def test_disconnect_specific_channel(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        add_creature(s, "c2", graph_id=gid)
        add_channel(s, gid, "ch1")
        add_channel(s, gid, "ch2")
        set_send(s, "c1", "ch1", sending=True)
        set_send(s, "c1", "ch2", sending=True)
        set_listen(s, "c2", "ch1", listening=True)
        set_listen(s, "c2", "ch2", listening=True)
        disconnect(s, "c1", "c2", channel="ch1")
        # ch1 edges gone; ch2 edges remain.
        assert "ch1" not in s.graphs[gid].send_edges["c1"]
        assert "ch2" in s.graphs[gid].send_edges["c1"]

    def test_disconnect_all_channels(self):
        s = TopologyState()
        add_creature(s, "c1")
        add_creature(s, "c2")
        connect(s, "c1", "c2", channel="ch")
        delta = disconnect(s, "c1", "c2")
        # Channel-based connection removed → split into 2 graphs.
        assert delta.kind == "split"

    def test_different_graphs_noop(self):
        s = TopologyState()
        add_creature(s, "c1")
        add_creature(s, "c2")
        # They are in different graphs.
        delta = disconnect(s, "c1", "c2")
        assert delta.kind == "nothing"


# ── find_components ──────────────────────────────────────────────


class TestFindComponents:
    def test_empty_graph(self):
        g = GraphTopology(graph_id="g1")
        assert find_components(g) == []

    def test_isolated_creatures(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        add_creature(s, "c2", graph_id=gid)
        comps = find_components(s.graphs[gid])
        # Two isolated creatures = two components.
        assert len(comps) == 2

    def test_connected_via_channel(self):
        s = TopologyState()
        gid = add_creature(s, "c1")
        add_creature(s, "c2", graph_id=gid)
        add_channel(s, gid, "ch")
        set_send(s, "c1", "ch", sending=True)
        set_listen(s, "c2", "ch", listening=True)
        comps = find_components(s.graphs[gid])
        assert len(comps) == 1
        assert comps[0] == {"c1", "c2"}


# ── _merge_graphs collision ───────────────────────────────────────


class TestMergeGraphsCollision:
    def test_channel_collision_raises(self):
        s = TopologyState()
        g1 = add_creature(s, "c1")
        g2 = add_creature(s, "c2")
        add_channel(s, g1, "shared")
        add_channel(s, g2, "shared")
        with pytest.raises(ValueError, match="collide"):
            _merge_graphs(s, g1, g2)


# ── owners, closed channels and the cap ──────────────────────────


def _line():
    """top -> mid -> low in one graph, with a channel ``mid`` made."""
    s = TopologyState()
    gid = add_creature(s, "top")
    for child, parent in (("mid", "top"), ("low", "mid")):
        add_creature(s, child, graph_id=gid)
        link_parent(s, child, parent)
    add_channel(s, gid, "work", creator="mid")
    return s, gid


class TestOwnership:
    def test_a_removed_creature_leaves_its_line_to_its_creator(self):
        s, gid = _line()
        delta = remove_creature(s, "mid")
        assert delta.kind == "nothing"
        assert s.graphs[gid].parent_links == {"low": "top"}
        assert s.graphs[gid].channels["work"].creator == "top"

    def test_without_a_creator_above_everything_is_unowned(self):
        s, gid = _line()
        set_listen(s, "low", "work", listening=True)
        remove_creature(s, "top")
        graph = s.graph_of("mid")
        assert graph.parent_links == {"low": "mid"}
        remove_creature(s, "mid")
        graph = s.graph_of("low")
        assert graph.parent_links == {}
        assert graph.channels["work"].creator is None

    def test_closed_follows_direct_unless_told(self):
        s = TopologyState()
        gid = add_creature(s, "a")
        assert add_channel(s, gid, "open").closed is False
        assert add_channel(s, gid, "inbox", direct=True).closed is True
        assert add_channel(s, gid, "public", direct=True, closed=False).closed is False

    def test_update_changes_only_what_is_given(self):
        s, gid = _line()
        update_channel(s, gid, "work", description="d")
        update_channel(s, gid, "work", closed=True)
        info = s.graphs[gid].channels["work"]
        assert (info.description, info.closed, info.creator) == ("d", True, "mid")
        with pytest.raises(KeyError):
            update_channel(s, gid, "none")
        with pytest.raises(KeyError):
            update_channel(s, "g-none", "work")

    def test_a_split_keeps_the_cap_and_drops_absent_owners(self):
        s = TopologyState()
        gid = add_creature(s, "a")
        add_creature(s, "b", graph_id=gid)
        s.graphs[gid].max_creatures = 6
        add_channel(s, gid, "ab", creator="a")
        add_channel(s, gid, "b_only", creator="b")
        set_send(s, "a", "ab", sending=True)
        set_listen(s, "b", "ab", listening=True)
        set_listen(s, "b", "b_only", listening=True)
        delta = disconnect(s, "a", "b", channel="ab")
        assert delta.kind == "split"
        sides = [s.graph_of("a"), s.graph_of("b")]
        assert [g.max_creatures for g in sides] == [6, 6]
        assert sides[1].channels["b_only"].creator == "b"
        for g in sides:
            for info in g.channels.values():
                assert info.creator is None or info.creator in g.creature_ids

    def test_a_merge_keeps_owners_and_the_larger_cap(self):
        s, gid = _line()
        s.graphs[gid].max_creatures = 4
        other = add_creature(s, "x")
        add_channel(s, other, "theirs", creator="x", closed=True)
        s.graphs[other].max_creatures = 9
        connect(s, "top", "x")
        graph = s.graph_of("x")
        assert graph.max_creatures == 9
        assert graph.channels["theirs"].creator == "x"
        assert graph.channels["theirs"].closed is True
        assert graph.channels["work"].creator == "mid"


class TestGuests:
    """A guest visits: it holds nobody together and never decides where a graph goes."""

    @staticmethod
    def _state(*members, guest="g"):
        state = TopologyState()
        gid = add_creature(state, members[0])
        for member in members[1:]:
            add_creature(state, member, graph_id=gid)
            link_parent(state, member, members[0])
        add_channel(state, gid, "plans")
        add_creature(state, guest, graph_id=gid, guest=True)
        set_listen(state, guest, "plans", listening=True)
        return state, gid

    def test_a_guest_is_a_member_but_no_resident(self):
        state, gid = self._state("a", "b")
        graph = state.graphs[gid]
        assert set(graph.creature_ids) == {"a", "b", "g"}
        assert graph.resident_ids == ["a", "b"]
        # It holds no channel with anybody and still does not come loose.
        assert find_components(graph) == [{"a", "b", "g"}]

    def test_a_channel_shared_with_a_guest_connects_nobody(self):
        state, gid = self._state("a", "b")
        for member in ("a", "b"):
            set_listen(state, member, "plans", listening=True)
        set_send(state, "g", "plans", sending=True)
        remove_creature(state, "a")
        assert state.creature_to_graph["b"] == state.creature_to_graph["g"]
        delta = remove_creature(state, "b")
        assert delta.kind != "split"

    def test_it_stays_with_the_larger_part_of_a_split(self):
        state, gid = self._state("a", "b", "c")
        link_parent(state, "c", "b")
        add_creature(state, "d", graph_id=gid)
        set_listen(state, "d", "plans", listening=True)
        set_send(state, "a", "plans", sending=True)
        delta = remove_channel(state, gid, "plans")
        assert delta.kind == "split"
        assert state.creature_to_graph["g"] == state.creature_to_graph["a"]
        kept = state.graphs[state.creature_to_graph["a"]]
        assert kept.guests == {"g"}
        assert state.graphs[state.creature_to_graph["d"]].guests == set()

    def test_a_merge_keeps_it_a_guest(self):
        state, _ = self._state("a", "b")
        add_creature(state, "z")
        connect(state, "z", "a", channel="bridge")
        assert state.graph_of("z").guests == {"g"}

    def test_removing_it_forgets_it(self):
        state, gid = self._state("a")
        remove_creature(state, "g")
        assert state.graphs[gid].guests == set()


# ── TopologyDelta dataclass ──────────────────────────────────────


class TestTopologyDelta:
    def test_defaults(self):
        d = TopologyDelta(kind="nothing")
        assert d.old_graph_ids == []
        assert d.new_graph_ids == []
        assert d.affected_creatures == set()
