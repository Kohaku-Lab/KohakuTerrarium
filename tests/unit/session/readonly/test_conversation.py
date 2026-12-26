"""What a session says of its conversation while its worker still writes into it."""

from contextlib import closing

from tests.helpers.sessions.older_conversations import save_checkpoint
from kohakuterrarium.session.machines.holder import given_to
from kohakuterrarium.session.readonly.conversation import said_with
from kohakuterrarium.session.store import SessionStore
from tests.unit.session.store.joined.conftest import add_turn


def _save(store, *texts):
    """Checkpoint the conversation of these turns, as one that has seen every event."""
    messages = [
        {"role": role, "content": content}
        for text in texts
        for role, content in (("user", text), ("assistant", f"re {text}"))
    ]
    [end] = store.event_ends().values()
    save_checkpoint(store, "own", messages, branch=None, watermark=end)


def test_a_conversation_saved_while_it_is_read_is_not_told_as_the_older_one(tmp_path):
    """The list of sessions would show one that ends turns before its last."""
    path = tmp_path / "own.kohakutr"
    with closing(SessionStore(path)) as store:
        store.init_meta("own", "agent", "", str(tmp_path), ["own"])
        add_turn(store, "own", 1, "at home")
        _save(store, "at home")
        store.meta.update(given_to(store.load_meta(), "w1", store.event_ends()))
        add_turn(store, "own", 2, "on the worker")

        with closing(SessionStore.open_readonly(path)) as reader:
            load = reader.load_conversation

            def loaded(agent):
                found = load(agent)
                _save(store, "at home", "on the worker")
                return found

            reader.load_conversation = loaded
            told = said_with(reader, "own")
    assert [one["content"] for one in told if one["role"] == "user"] == [
        "at home",
        "on the worker",
    ]
