"""Service-level tests for :meth:`TerrariumService.chat_history_page`.

These exercise the same delegation a real HTTP paged request hits: the
``LocalTerrariumService`` reads a bounded physical event / snapshot slice and
wraps it in the contract envelope. The engine is a minimal stand-in backed by
a real :class:`SessionStore` so physical key ordering and history identity are
genuine.
"""

import asyncio
import random
import threading
from types import SimpleNamespace

import pytest

from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.session.history.paging import HistoryPagingError
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.testing.output import OutputRecorder
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.service import history as history_service


@pytest.fixture()
def store(tmp_path):
    s = SessionStore(str(tmp_path / "s.kohakutr"))
    yield s
    s.close()


def _events(store, content):
    for text in content:
        store.append_event("ag", "text", {"content": text})


def _fake_engine(store):
    agent = SimpleNamespace(
        session_store=store,
        conversation_history=[{"role": "user", "content": "snap"}],
        is_processing=True,
        _direct_job_meta={"job-x": 1},
        subagent_manager=SimpleNamespace(get_running_jobs=lambda: []),
        executor=SimpleNamespace(get_running_jobs=lambda: []),
    )
    creature = SimpleNamespace(agent=agent, graph_id="g", name="ag")
    return SimpleNamespace(
        get_creature=lambda cid: creature,
        list_creatures=lambda: [creature],
        _session_stores={"g": store},
    )


async def test_a_page_says_which_job_the_waiting_calls_wait_for(store):
    _events(store, ["c0"])
    engine = _fake_engine(store)
    service = LocalTerrariumService(engine)
    assert "waits" not in await service.chat_history_page("ag", stream="events")
    waits = {"edit_1": {"id": "bash_9", "tool": "bash", "about": "npm run dev"}}
    engine.get_creature("ag").agent.executor.lock_waits = lambda: waits
    page = await service.chat_history_page("ag", stream="events")
    assert page["waits"] == waits


async def test_service_event_page_matches_contract(store):
    _events(store, ["c0", "c1", "c2", "c3", "c4"])
    service = LocalTerrariumService(_fake_engine(store))
    page = await service.chat_history_page("ag", stream="events", limit=2)
    assert [item["content"] for item in page["events"]] == ["c3", "c4"]
    assert page["messages"] == []
    hp = page["history_page"]
    assert hp["version"] == 1
    assert hp["stream"] == "events"
    assert hp["has_older"] is True
    assert hp["has_newer"] is False
    assert hp["reset_required"] is False
    assert page["is_processing"] is True
    assert page["live_job_ids"] == ["job-x"]


async def test_service_snapshot_page_matches_contract(store):
    service = LocalTerrariumService(_fake_engine(store))
    page = await service.chat_history_page("ag", stream="snapshot", limit=1)
    assert [item["content"] for item in page["messages"]] == ["snap"]
    assert page["events"] == []
    assert page["history_page"]["stream"] == "snapshot"


async def test_service_unsupported_stream_is_explicit(store):
    service = LocalTerrariumService(_fake_engine(store))
    with pytest.raises(HistoryPagingError):
        await service.chat_history_page("ag", stream="bogus", limit=2)


async def test_service_nonpositive_limit_rejected(store):
    service = LocalTerrariumService(_fake_engine(store))
    with pytest.raises(HistoryPagingError):
        await service.chat_history_page("ag", stream="events", limit=0)


async def test_service_channel_page_reads_stored_records(store):
    store.save_channel_message("room", {"sender": "a", "content": "hello"})
    service = LocalTerrariumService(_fake_engine(store))
    page = await service.channel_history_page("g", "room", limit=5)
    assert [item["content"] for item in page["messages"]] == ["hello"]
    assert page["history_page"]["stream"] == "channel"


async def test_service_unknown_channel_page_is_an_empty_page(store):
    service = LocalTerrariumService(_fake_engine(store))
    page = await service.channel_history_page("g", "missing", limit=5)
    assert page["messages"] == []
    assert page["history_page"]["has_older"] is False


@pytest.mark.parametrize("target", ["chat", "channel"])
@pytest.mark.parametrize("read_kind", ["page", "detail"])
async def test_live_reads_follow_accepted_writes_off_loop(
    store, tmp_path, monkeypatch, target, read_kind
):
    store.append_event("ag", "text", {"content": "first"})
    store.save_channel_message("room", {"sender": "ag", "content": "first"})
    service = LocalTerrariumService(_fake_engine(store))
    args = ("ag",) if target == "chat" else ("g", "room")
    first = await getattr(service, f"{target}_history_page")(*args, limit=1)
    options = (
        {"limit": 3}
        if read_kind == "page"
        else {
            "stream": first["history_page"]["stream"],
            "history_id": first["history_page"]["history_id"],
            "ref": first["history_page"]["after"],
        }
    )
    release = threading.Event()
    entered = threading.Event()
    threads = []
    original = getattr(history_service, f"history_{read_kind}")

    def observed(*args, **kwargs):
        threads.append(threading.get_ident())
        return original(*args, **kwargs)

    def blocked():
        entered.set()
        assert release.wait(5)

    monkeypatch.setattr(history_service, f"history_{read_kind}", observed)
    store.submit(blocked)
    assert await asyncio.to_thread(entered.wait, 3)
    if target == "chat":
        store.submit(store.append_event, "ag", "text", {"content": "accepted"})
    else:
        store.submit(
            store.save_channel_message, "room", {"sender": "ag", "content": "accepted"}
        )
    reading = asyncio.create_task(
        getattr(service, f"{target}_history_{read_kind}")(*args, **options)
    )
    other = SessionStore(str(tmp_path / "other.kohakutr"))
    try:
        other.append_event("ag", "text", {"content": "independent"})
        await asyncio.sleep(0)
        unrelated = await LocalTerrariumService(_fake_engine(other)).chat_history_page(
            "ag"
        )
        assert unrelated["events"][0]["content"] == "independent"
        assert not reading.done(), "read overtook an accepted persistence operation"
        release.set()
        result = await reading
        assert threading.get_ident() not in threads
        if read_kind == "page":
            records = result["events"] if target == "chat" else result["messages"]
            assert [row["content"] for row in records] == ["first", "accepted"]
        else:
            assert result["record"]["content"] == "first"
    finally:
        release.set()
        await reading
        await asyncio.to_thread(other.close)


async def test_follow_up_event_pages_do_not_copy_the_live_conversation(
    store, monkeypatch
):
    _events(store, ["c0", "c1", "c2", "c3", "c4"])
    service = LocalTerrariumService(_fake_engine(store))
    taken = []
    original = history_service._chat_snapshot

    def counting(agent):
        taken.append(agent)
        return original(agent)

    monkeypatch.setattr(history_service, "_chat_snapshot", counting)
    first = await service.chat_history_page("ag", stream="events", limit=2)
    assert len(taken) == 1
    hp = first["history_page"]
    older = await service.chat_history_page(
        "ag", stream="events", limit=2, before=hp["before"], history_id=hp["history_id"]
    )
    assert [item["content"] for item in older["events"]] == ["c1", "c2"]
    assert len(taken) == 1
    # A snapshot page always reads the live conversation, cursor or not.
    snap = await service.chat_history_page("ag", stream="snapshot", limit=1)
    assert [item["content"] for item in snap["messages"]] == ["snap"]
    assert len(taken) == 2


def _said(records):
    """Text and tool starts of stored records or live frames, in order."""
    said = []
    for record in records:
        if record["type"] in ("text", "text_chunk"):
            said.append(record["content"])
        elif record["type"] == "tool_call":
            said.append(f"<{record['call_id']}>")
        elif record["type"] == "activity":
            said.append(f"<{record['job_id']}>")
    return "".join(said)


async def test_a_head_read_and_the_later_frames_make_one_whole_reply(store):
    engine = _fake_engine(store)
    agent = engine.get_creature("ag").agent
    agent._turn_index, agent._branch_id = 1, 1
    router = OutputRouter(OutputRecorder())
    queue: asyncio.Queue = asyncio.Queue()
    # The viewer is attached before the session output, as after a store swap.
    router.add_secondary(StreamOutput("ag", queue, [], agent=agent))
    agent._session_output = SessionOutput("ag", store, agent)
    router.add_secondary(agent._session_output, first=True)
    service = LocalTerrariumService(engine)
    choose = random.Random(7)

    async def reply():
        for step in range(300):
            if choose.random() < 0.2:
                router.notify_activity(
                    "tool_start", "[read] x", {"job_id": f"j{step}", "args": {}}
                )
            else:
                for output in router._secondary_outputs:
                    await output.write_stream(f"{step} ")
            if choose.random() < 0.3:
                await asyncio.sleep(0.001)

    reads = []
    writing = asyncio.create_task(reply())
    while not writing.done():
        reads.append(await service.chat_history_page("ag", limit=400))
    await writing
    await agent._session_output.flush()
    frames = [queue.get_nowait() for _ in range(queue.qsize())]
    whole = _said(frames)
    assert whole.count("<") > 30
    assert sum(bool(page["live"]["text"]) for page in reads) > 1
    for page in reads:
        later = [f for f in frames if f["log_position"] > page["live"]["position"]]
        assert _said(page["events"]) + page["live"]["text"] + _said(later) == whole


async def test_only_a_head_read_describes_the_live_tail(store):
    _events(store, ["c0", "c1", "c2"])
    engine = _fake_engine(store)
    agent = engine.get_creature("ag").agent
    service = LocalTerrariumService(engine)
    head = await service.chat_history_page("ag", stream="events", limit=1)
    assert "live" not in head, "an agent without a session output has no live tail"
    agent._turn_index, agent._branch_id = 4, 2
    agent._session_output = SessionOutput("ag", store, agent)
    await agent._session_output.write_stream("so far")
    head = await service.chat_history_page("ag", stream="events", limit=1)
    assert head["live"] == {
        "position": agent._session_output.position,
        "text": "so far",
        "turn_index": 4,
        "branch_id": 2,
    }
    hp = head["history_page"]
    cursor = {"stream": "events", "limit": 1, "history_id": hp["history_id"]}
    older = await service.chat_history_page("ag", before=hp["before"], **cursor)
    assert "live" not in older
    newer = await service.chat_history_page("ag", after=hp["after"], **cursor)
    assert newer["live"] == head["live"]
