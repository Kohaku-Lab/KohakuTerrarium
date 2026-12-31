"""A guest takes a seat like a creature and leaves like a user."""

import asyncio
import base64
import time

import pytest

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.llm.message import FilePart
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.graph.manifest import load_manifest
from kohakuterrarium.terrarium.guest import seat as seat_mod
from kohakuterrarium.terrarium.guest.requests import handle
from kohakuterrarium.terrarium.guest.seat import (
    guest_name,
    leave,
    record_of,
    seat_of,
    seats,
    take_seat,
)
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits

from tests.unit.terrarium.guest.conftest import creature_config, until


async def seat(engine, ada, guest_id="guest_1", name="claude", **kwargs):
    return await take_seat(engine, ada.graph_id, guest_id=guest_id, name=name, **kwargs)


class TestTakeSeat:
    async def test_guest_is_a_running_member_on_every_channel(self, graph):
        engine, ada, _bob = graph
        guest = await seat(engine, ada)

        assert guest.is_running
        assert guest.graph_id == ada.graph_id
        assert guest.listen_channels == ["plans"]
        assert guest.send_channels == ["plans"]
        assert is_guest(guest) and not is_guest(ada)
        assert guest.get_status()["guest"]["waiting"] is False
        assert "guest" not in ada.get_status()
        assert seat_of(engine, "guest_1") is guest
        assert seat_of(engine, ada.creature_id) is None
        assert [s["name"] for s in seats(engine)] == ["claude"]

    async def test_rights_follow_the_kind(self, graph):
        engine, ada, bob = graph
        normal = await seat(engine, ada)
        lead = await seat(engine, ada, "guest_2", "codex", privileged=True)

        async def remove_bob(guest):
            body = {"tool": "group_remove_node", "args": {"creature_id": "bob"}}
            return await handle(engine, guest, "call", body)

        refused = await remove_bob(normal)
        assert "not in your team" in refused["text"]
        assert bob.creature_id in engine._creatures
        await remove_bob(lead)
        assert bob.creature_id not in engine._creatures

    async def test_limits_of_the_session_hold_for_the_guest(self, graph):
        engine, ada, _bob = graph
        assert (await seat(engine, ada)).agent.limits is None
        limits = Limits(FolderScope)
        # A host shared by accounts has no limits of its own; its creatures do.
        ada.agent.limits = limits
        assert (await seat(engine, ada, "guest_2")).agent.limits is limits
        engine.set_limits(whole := Limits(FolderScope))
        assert (await seat(engine, ada, "guest_3")).agent.limits is whole

    async def test_it_fetches_no_file_that_its_account_may_not_open(
        self, graph, tmp_path
    ):
        engine, ada, _bob = graph
        folder = tmp_path / "open"
        folder.mkdir()
        ada.agent.limits = Limits(lambda: FolderScope(readable=[folder]))
        guest = await seat(engine, ada)
        for place, is_open in ((folder, True), (tmp_path, False)):
            (place / "a.txt").write_text("birds")
            named = FilePart(path=str(place / "a.txt"), name="a.txt")
            pasted = FilePart(name="b.txt", content="kites")
            await guest.agent.inject_input([named, pasted])
            [message] = await record_of(guest).history(last=1)
            first, second = [{"file": file["id"], "at": 2} for file in message["files"]]
            # What the session keeps itself is always the guest's.
            kept = await handle(engine, guest, "file", second)
            assert base64.b64decode(kept["data"]) == b"tes"
            if is_open:
                assert (await handle(engine, guest, "file", first))["size"] == 5
                continue
            with pytest.raises(InvalidRequestError, match="closed"):
                await handle(engine, guest, "file", first)

    async def test_second_request_for_the_same_guest_keeps_its_seat(self, graph):
        engine, ada, _bob = graph
        first, second = await asyncio.gather(seat(engine, ada), seat(engine, ada))
        assert first is second
        assert len(seats(engine)) == 1

    async def test_names_are_free_across_the_engine_and_never_the_user(self, graph):
        engine, ada, _bob = graph
        assert guest_name(engine, "ada", []) == "ada_2"
        assert guest_name(engine, "user", []) == "user_2"
        assert guest_name(engine, "claude", ["claude"]) == "claude_2"
        assert guest_name(engine, " my agent #1 ", []) == "my-agent--1"
        assert guest_name(engine, "  ", []) == "guest"


class TestNotSaved:
    async def test_saved_graph_has_no_guest(self, graph):
        engine, ada, bob = graph
        guest = await seat(engine, ada)
        await engine.checkpoint_graph(ada.graph_id)
        store = engine._session_stores[ada.graph_id]

        manifest = load_manifest(store)
        assert {c.name for c in manifest.creatures} == {"ada", "bob"}
        ids = {ada.creature_id, bob.creature_id}
        assert {cid for cid, _ in manifest.listen + manifest.send} <= ids
        topology = store.meta["runtime_topology"]
        assert guest.creature_id not in topology["listen_edges"]
        assert guest.creature_id not in topology["send_edges"]
        assert "claude" not in store.meta["agents"]

    async def test_a_channel_it_made_is_saved_without_its_maker(self, graph):
        engine, ada, _bob = graph
        guest = await seat(engine, ada)
        body = {
            "tool": "group_channel",
            "args": {"action": "create", "channel": "reviews"},
        }
        await handle(engine, guest, "call", body)
        channels = engine.get_graph(ada.graph_id).channels
        assert channels["reviews"].creator == guest.creature_id
        await engine.checkpoint_graph(ada.graph_id)
        store = engine._session_stores[ada.graph_id]
        saved = {c.name: c.creator for c in load_manifest(store).channels}
        assert saved["reviews"] is None
        [topology] = [
            c
            for c in store.meta["runtime_topology"]["channels"]
            if c["name"] == "reviews"
        ]
        assert "creator" not in topology

    async def test_joining_opens_no_session_of_its_own(self, graph_without_session):
        engine, ada, _bob = graph_without_session
        engine._session_dir = "unused"
        await seat(engine, ada)
        assert engine._session_stores == {}


class TestLeave:
    async def test_leaving_never_splits_the_graph(self, graph):
        engine, ada, bob = graph
        guest = await seat(engine, ada)
        await leave(engine, guest)

        assert engine.get_graph(ada.graph_id).creature_ids == {
            ada.creature_id,
            bob.creature_id,
        }
        assert engine._dismissed_guests == set()
        assert not guest.is_running

    @pytest.mark.parametrize("by_itself", [True, False])
    async def test_its_children_stay_with_the_graph(self, graph, tmp_path, by_itself):
        engine, ada, _bob = graph
        guest = await seat(engine, ada)
        kid = await engine.add_creature(
            creature_config("kid", tmp_path),
            pwd=str(tmp_path),
            graph=ada.graph_id,
            parent_creature_id=guest.creature_id,
        )
        await (leave(engine, guest) if by_itself else engine.remove_creature(guest))
        # A later change of the graph looks for loose members again.
        await engine.add_channel(ada.graph_id, "spare")
        await engine.remove_channel(ada.graph_id, "spare")
        assert kid.graph_id == ada.graph_id
        assert kid.creature_id in engine.get_graph(ada.graph_id).creature_ids

    async def test_a_removed_guest_is_remembered_as_sent_away(self, graph):
        engine, ada, _bob = graph
        guest = await seat(engine, ada)
        await engine.remove_creature(guest)
        assert engine._dismissed_guests == {"guest_1"}

    async def test_silence_frees_the_seat_and_waiting_keeps_it(
        self, graph, monkeypatch
    ):
        engine, ada, _bob = graph
        monkeypatch.setattr(seat_mod, "_LOOKS_EVERY", 0.01)
        monkeypatch.setattr(seat_mod, "LEAVES_AFTER", 0.05)
        guest = await seat(engine, ada)
        with guest.agent.hearing.listening():
            await asyncio.sleep(0.15)
            assert seat_of(engine, "guest_1") is guest
            await guest.agent.inject_input("still there?", source="web")
            await until(lambda: guest.agent.presence()["unheard"])
        # Words of the user that it has not read keep its chat open.
        await asyncio.sleep(0.15)
        assert seat_of(engine, "guest_1") is guest
        guest.agent.has_read(time.time())
        await until(lambda: seat_of(engine, "guest_1") is None)
        assert engine._dismissed_guests == set()

    async def test_guest_goes_when_the_last_creature_goes(self, graph):
        engine, ada, bob = graph
        await seat(engine, ada)
        await engine.remove_creature(bob)
        assert seat_of(engine, "guest_1") is not None
        await engine.remove_creature(ada)
        assert engine.list_graphs() == []


class TestReturn:
    async def test_a_returning_guest_continues_its_chat(self, graph):
        engine, ada, _bob = graph
        guest = await seat(engine, ada)
        await guest.inject_input("hello from the user")
        await handle(engine, guest, "send", {"to": "@user", "text": "first visit"})
        turn = guest.agent._turn_index
        await leave(engine, guest)

        back = await seat(engine, ada)
        await back.inject_input("hello again")
        await handle(engine, back, "send", {"to": "@user", "text": "second visit"})
        store: SessionStore = engine._session_stores[ada.graph_id]
        store.flush()
        said = [
            (e["turn_index"], e["content"])
            for e in store.get_events("claude")
            if e.get("type") == "text_chunk"
        ]
        assert said == [(turn, "first visit"), (turn + 1, "second visit")]

    async def test_a_stopped_guest_runs_again_when_it_asks(self, graph):
        engine, ada, _bob = graph
        guest = await seat(engine, ada)
        await engine.stop(guest)
        await handle(engine, guest, "who", {})
        assert guest.is_running


async def test_unknown_graph_is_an_error(graph):
    engine, _ada, _bob = graph
    with pytest.raises(KeyError):
        await take_seat(engine, "nowhere", guest_id="g", name="x")
