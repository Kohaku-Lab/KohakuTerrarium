import json
from contextlib import closing
from types import SimpleNamespace

from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.session.plugin_state import copy_plugin_state
from kohakuterrarium.terrarium.session.record_copy import RecordCopy


def test_copy_plugin_state_replaces_only_the_moving_creatures_keys(tmp_path):
    name = 'worker:"甲'
    other = name + "2"
    with (
        closing(SessionStore(tmp_path / "source.kohakutr")) as source,
        closing(SessionStore(tmp_path / "destination.kohakutr")) as destination,
    ):
        source_agent = SimpleNamespace(session_store=source)
        destination_agent = SimpleNamespace(session_store=destination)
        src = PluginContext(agent_name=name, _host_agent=source_agent, _plugin_name="p")
        dst = PluginContext(
            agent_name=name, _host_agent=destination_agent, _plugin_name="p"
        )
        src_other = PluginContext(
            agent_name=other, _host_agent=source_agent, _plugin_name="p"
        )
        dst_other = PluginContext(
            agent_name=other, _host_agent=destination_agent, _plugin_name="p"
        )

        identity = json.dumps([name, "p", "count"], separators=(",", ":"))
        source.state[f"plugin-state:{identity}"] = 7
        src.set_state("muted", None)
        src_other.set_state("count", -1)
        source.state["plugin:p:legacy"] = 99
        dst.set_state("stale", True)
        dst_other.set_state("count", 42)
        destination.state["plugin:p:muted"] = "legacy fallback"

        for _ in range(2):
            copy_plugin_state(source, destination, [name])
            assert dst.get_state("count") == 7
            assert dst.get_state("muted") is None
            assert dst.get_state("stale") is None
            assert dst.get_state("legacy") is None
            assert dst_other.get_state("count") == 42
        assert source.state[f"plugin-state:{identity}"] == 7
        assert source.state["plugin:p:legacy"] == 99


def test_unreadable_plugin_state_is_told_and_that_of_other_creatures_comes(tmp_path):
    with (
        closing(SessionStore(tmp_path / "source.kohakutr")) as source,
        closing(SessionStore(tmp_path / "destination.kohakutr")) as destination,
    ):
        bad_key = 'plugin-state:["alice","p","count"]'
        good_key = 'plugin-state:["bob","p","count"]'
        source.state[bad_key] = {"count": 1}
        source.state.disable_auto_pack()
        source.state[bad_key] = source.state.raw[bad_key][:-1]
        source.state.enable_auto_pack(use_pickle=False)
        source.state[good_key] = 9
        destination.state[bad_key] = 7

        RecordCopy(source, destination).finish(["alice", "bob"], {}, duplicate=False)

        assert destination.state[bad_key] == 7
        assert destination.state[good_key] == 9
        [note] = destination.get_events("alice")
        assert (note["type"], note["file"]) == ("file_note", str(source.path))
