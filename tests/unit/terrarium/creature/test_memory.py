"""Unit tests for :mod:`kohakuterrarium.terrarium.creature.memory`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.memory.model import CREATURE, USER
from kohakuterrarium.core.scratchpad import Scratchpad
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.creature import memory


class TestScratchpad:
    def test_scratchpad_reads(self):
        ag = SimpleNamespace(scratchpad=Scratchpad())
        ag.scratchpad.set("k", "v")
        assert memory.agent_scratchpad(ag) == {"k": "v"}

    def test_patch_set_and_delete(self):
        ag = SimpleNamespace(scratchpad=Scratchpad())
        ag.scratchpad.set("old", "x")
        out = memory.agent_patch_scratchpad(ag, {"new": "v", "old": None})
        assert out == {"new": "v"}
        assert ag.scratchpad.notes.get("new").by == USER

    def test_patch_reserved_key_raises(self):
        ag = SimpleNamespace(scratchpad=Scratchpad())
        with pytest.raises(ValueError, match="Reserved"):
            memory.agent_patch_scratchpad(ag, {"__reserved__": "x"})

    def test_patch_persists_snapshot_to_session_store(self, tmp_path):
        """A patch is in the file at once: no turn may follow that saves it."""
        store = SessionStore(str(tmp_path / "g.kohakutr"))
        store.init_meta(
            session_id="g",
            config_type="agent",
            config_path="",
            pwd="",
            agents=["padkeeper"],
        )
        ag = SimpleNamespace(
            scratchpad=Scratchpad(),
            session_store=store,
            config=SimpleNamespace(name="padkeeper"),
        )
        out = memory.agent_patch_scratchpad(ag, {"recall": "kept"})
        assert out == {"recall": "kept"}
        # In-process the same store sees it immediately.
        assert store.load_scratchpad("padkeeper") == {"recall": "kept"}
        # A SEPARATE connection sees it WITHOUT the first store being
        # closed — this is the resume path against a still-open worker
        # store. This is the assertion that fails if the checkpoint is
        # dropped.
        fresh = SessionStore(str(tmp_path / "g.kohakutr"))
        try:
            assert fresh.load_scratchpad("padkeeper") == {"recall": "kept"}
        finally:
            fresh.close()
        store.close()

    def test_patch_without_session_store_is_noop_persist(self):
        """No attached store → patch still mutates in-memory, never raises."""
        ag = SimpleNamespace(scratchpad=Scratchpad(), session_store=None)
        out = memory.agent_patch_scratchpad(ag, {"k": "v"})
        assert out == {"k": "v"}


@pytest.fixture
def agent():
    return SimpleNamespace(scratchpad=Scratchpad(), session_store=None)


class TestMemory:
    def test_the_newest_note_is_first(self, agent):
        for name in ("a", "b", "a"):
            memory.agent_change_memory(agent, name, name * 2)
        notes = memory.agent_memory(agent)["notes"]
        assert [(n["name"], n["text"], n["by"]) for n in notes] == [
            ("a", "aa", USER),
            ("b", "bb", USER),
        ]

    def test_a_note_changed_meanwhile_is_kept_and_returned(self, agent):
        notes = agent.scratchpad.notes
        old = notes.write("plan", "one", CREATURE)
        new = notes.write("plan", "two", CREATURE)
        for text in ("mine", None):
            answer = memory.agent_change_memory(agent, "plan", text, old.id)
            assert answer["conflict"]["text"] == "two"
            assert answer["notes"][0]["text"] == "two"
        taken = memory.agent_change_memory(agent, "plan", "new?", "")
        assert taken["conflict"]["change_id"] == new.id

        saved = memory.agent_change_memory(agent, "plan", "mine", new.id)
        assert (saved["conflict"], saved["notes"][0]["text"]) == (None, "mine")
        base = saved["notes"][0]["change_id"]
        assert memory.agent_change_memory(agent, "plan", None, base)["notes"] == []

    def test_a_key_the_user_writes_is_kept_and_marked(self, agent):
        key = "sk-" + "a1B2" * 12
        note = memory.agent_change_memory(agent, "login", key)["notes"][0]
        assert note["text"] == key and note["secret"]

    @pytest.mark.parametrize("name", ["", "__x__", "n" * 300])
    def test_a_name_that_cannot_be_kept_is_an_error(self, agent, name):
        with pytest.raises(ValueError):
            memory.agent_change_memory(agent, name, "x")

    def test_the_data_of_a_plugin_is_not_a_note(self, agent):
        agent.scratchpad.set("cursor", "5")
        assert memory.agent_memory(agent) == {"notes": []}
        with pytest.raises(ValueError, match="plugin"):
            memory.agent_change_memory(agent, "cursor", "6")
