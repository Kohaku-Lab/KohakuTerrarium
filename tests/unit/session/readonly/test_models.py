"""The models a session file names, as its next worker needs them."""

from kohakuterrarium.session.readonly.ends import has_more_than, saved_event_ends
from kohakuterrarium.session.readonly.models import saved_models
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY


def test_every_creature_of_the_session_counts_once(tmp_path):
    path = tmp_path / "s.kohakutr"
    store = SessionStore(path)
    store.init_meta("s", "agent", "", "/w", ["a"], config_snapshot={"model": "old/m"})
    store.close()
    assert saved_models(path) == ["old/m"]

    store = SessionStore(path)
    configs = (
        {"llm_profile": "openai/m@reasoning=high"},
        {"provider": "anthropic", "model": "m"},
        {"llm_profile": "openai/m@reasoning=high"},
        {},
    )
    store.meta[MANIFEST_KEY] = {"creatures": [{"config_snapshot": c} for c in configs]}
    store.close()
    assert saved_models(path) == ["openai/m@reasoning=high", "anthropic/"]


def test_a_session_went_on_when_it_recorded_more_than_timings(tmp_path):
    path = tmp_path / "s.kohakutr"
    store = SessionStore(path)
    store.append_event("a", "text", {"content": "one"})
    store.close()
    known = saved_event_ends(path)
    assert known == {"a": 1}

    store = SessionStore(path)
    store.append_event("a", "plugin_hook_timing", {"hook": "on_agent_stop"})
    store.close()
    assert not has_more_than(path, known)
    assert has_more_than(path, {})

    store = SessionStore(path)
    store.append_event("b", "text", {"content": "of another creature"})
    store.close()
    assert has_more_than(path, known)


def test_of_a_file_that_is_no_session_nothing_is_known(tmp_path):
    path = tmp_path / "s.kohakutr"
    path.write_bytes(b"data")
    assert saved_event_ends(path) is None
    assert saved_models(path) == []


def test_a_model_chosen_while_the_session_ran_comes_first(tmp_path):
    path = tmp_path / "chosen.kohakutr"
    store = SessionStore(path)
    store.meta["agents"] = ["worker"]
    store.meta["config_snapshot"] = {"name": "worker", "llm_profile": "old/m"}
    store.state["worker:model_selection"] = "new/m"
    store.close()

    assert saved_models(path) == ["new/m", "old/m"]
