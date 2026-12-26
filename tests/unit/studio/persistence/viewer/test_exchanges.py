"""The last questions and answers of a session, as History quotes them."""

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.viewer.exchanges import (
    EXCHANGE_TEXT_LIMIT,
    build_exchanges_payload,
)


def _user(said, **metadata):
    return {"role": "user", "content": said, "metadata": metadata}


@pytest.fixture
def store(tmp_path):
    store = SessionStore(str(tmp_path / "s.kohakutr"))
    store.init_meta("s", "terrarium", "", str(tmp_path), ["root", "worker"])
    store.save_conversation("root", [_user(f"prompt {n}") for n in range(1, 6)])
    store.save_conversation("worker", [_user("w" * (EXCHANGE_TEXT_LIMIT + 50))])
    yield store
    store.close(update_status=False)


@pytest.mark.parametrize(
    "asked, turns",
    [({}, [3, 4, 5]), ({"limit": 0}, [5]), ({"limit": 999}, [1, 2, 3, 4, 5])],
)
def test_as_many_as_were_asked_for(store, asked, turns):
    told = build_exchanges_payload(store, "s", **asked)
    shown = [one["turn"] for one in told["exchanges"]]
    assert shown == turns
    assert (told["agent"], told["turn_count"]) == ("root", 5)
    assert told["exchanges"][-1]["user"] == "prompt 5"


def test_whose_they_are(store):
    (long,) = build_exchanges_payload(store, "s", agent="worker")["exchanges"]
    assert len(long["user"]) == EXCHANGE_TEXT_LIMIT
    with pytest.raises(NotFoundError):
        build_exchanges_payload(store, "s", agent="ghost")
    store.meta["agents"] = []
    assert build_exchanges_payload(store, "s")["exchanges"] == []


def test_turns_go_on_over_what_a_compaction_took_out(store):
    before = {"role": "assistant", "content": "What was said before."}
    store.save_conversation("root", [before, _user("a", turn_index=41), _user("b")])
    told = build_exchanges_payload(store, "s")
    assert [one["turn"] for one in told["exchanges"]] == [41, 42]
    assert told["turn_count"] == 42
