"""The channel of a team on two machines, as the user follows it, also while one is away."""

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions import rooms
from tests.helpers.machines.two_workers import read_by, team_of_two, two_workers
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


async def test_a_channel_goes_on_while_the_machine_that_names_the_team_is_away(
    tmp_path,
):
    """Fault: the history of the channel and what was sent to it depended on the machine
    whose part gives the team its id."""
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        await service.connect(a.creature_id, b.creature_id, channel="news")
        stores = []
        for name, one in (("w1", a), ("w2", b)):
            store = SessionStore(str(tmp_path / f"{name}.kohakutr"))
            store.init_meta(name, "terrarium", "/c", "/w", [one.name])
            await engines[name].attach_session(one.graph_id, store)
            stores.append(store)
        team = a.graph_id

        def recorded(store):
            return [row["content"] for row in store.get_channel_messages("news")]

        async def said():
            page = await service.channel_history(team, "news", recorded=True)
            return [message["content"] for message in page]

        async def found(words):
            rows = await rooms.find_in(service, team, "news", words)
            return [row["text"] for row in rows["messages"]]

        sent = await service.send_channel_message(team, "news", "before")
        await wait_until(lambda: all(recorded(store) for store in stores), timeout=15)
        assert await said() == await found("before") == ["before"]
        await rooms.decide(service, team, "news", sent.message_id, True)
        [session] = (await rooms.rooms_of(service)).values()
        assert session["news"]["last"]["text"] == "before"

        await service.leave()
        assert [c.name for c in await service.list_channels(team)] == ["news"]
        [kept] = await rooms.decisions_in(service, team, "news")
        assert kept["message_id"] == sent.message_id
        await service.send_channel_message(team, "news", "meanwhile")
        await wait_until(lambda: "meanwhile" in recorded(stores[1]), timeout=15)
        assert await said() == ["before", "meanwhile"]
        [session] = (await rooms.rooms_of(service)).values()
        assert list(session["news"]["waits_for"].values()) == [["w1"]]
        assert await service.get_graph(team) is not None
        await service.add_channel(team, "plans")
        await service.update_channel(team, "plans", description="what comes next")
        listed = {c.name: c.description for c in await service.list_channels(team)}
        assert listed == {"news": "", "plans": "what comes next"}
        await service.remove_channel(team, "plans")
        # Renamed and back again: the machine has nothing to do for it later.
        await service.rename_channel(team, "news", "old news")
        assert [c.name for c in await service.list_channels(team)] == ["old news"]
        await service.rename_channel(team, "old news", "news")
        assert not service._record.renamed_channels
        assert [c.name for c in await service.list_channels(team)] == ["news"]

        [_before, meanwhile] = await service.channel_history(
            team, "news", recorded=True
        )
        await rooms.decide(service, team, "news", sent.message_id, False)
        await rooms.decide(service, team, "news", meanwhile["message_id"], True)

        await service.come_back()
        await wait_until(lambda: "meanwhile" in read_by(a), timeout=15)
        assert await said() == ["before", "meanwhile"]
        [session] = (await rooms.rooms_of(service)).values()
        assert not session["news"].get("waits_for")
        # What the user decided meanwhile is on the machine that was away too.
        for store in stores:
            await wait_until(
                lambda: [m["text"] for m in store.room_decisions("news")]
                == ["meanwhile"],
                timeout=15,
            )
        for store in stores:
            store.close()
