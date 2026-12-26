"""What the first page of a saved session's history reads."""

from contextlib import closing

import pytest
from kohakuvault import KVault

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.io import key_text
from kohakuterrarium.studio.persistence.history import (
    history_index_from_store,
    history_page_from_store,
)


def test_the_index_of_a_long_session_reads_the_beginning_of_one_conversation(
    tmp_path, monkeypatch
):
    with closing(SessionStore(str(tmp_path / "s.kohakutr"))) as store:
        channels = [{"name": "ops"}]
        store.init_meta(
            "s", "terrarium", "/p", "/w", ["alice", "bob"], terrarium_channels=channels
        )
        attached = "alice:attached:review:0"
        for name in ("alice", "bob", "worker", attached):
            store.append_event(name, "user_input", {"content": name})
            for _ in range(100):
                store.append_event(name, "text_chunk", {"content": "later"})
        store.save_channel_message("ops", {"sender": "alice", "content": "hello"})
        store.flush()

        reads, get_many = [], KVault.get_many
        get, get_item = KVault.get, KVault.__getitem__

        def seen(vault, keys):
            if vault is store.events.raw.raw:
                reads.extend(map(key_text, keys))

        def watch(real):
            def read(vault, key, *args, **kwargs):
                seen(vault, [key])
                return real(vault, key, *args, **kwargs)

            return read

        def many(vault, keys, *args, **kwargs):
            seen(vault, keys)
            return get_many(vault, keys, *args, **kwargs)

        monkeypatch.setattr(KVault, "get", watch(get))
        monkeypatch.setattr(KVault, "__getitem__", watch(get_item))
        monkeypatch.setattr(KVault, "get_many", many)
        index = history_index_from_store(store, "s")
        # A session without a name is called by what was said first.
        assert index["preview"] == "alice"
        assert 0 < len(reads) < 50 and all(key.startswith("alice:e") for key in reads)
        assert index["viewer_agents"] == ["alice", "bob", "worker", attached]
        assert index["targets"] == ["alice", "bob", "worker", "ch:ops"]

        def page(target):
            return history_page_from_store(
                store, session_id="s", session_name="s", target=target
            )

        assert [one["content"] for one in page("ch:ops")["messages"]] == ["hello"]
        for unknown in (attached, "missing", "ch:missing"):
            with pytest.raises(NotFoundError):
                page(unknown)
