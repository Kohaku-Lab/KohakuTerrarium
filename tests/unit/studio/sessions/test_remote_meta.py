"""Unit tests for :mod:`kohakuterrarium.studio.sessions.remote_meta`."""

from kohakuterrarium.studio.sessions.remote_meta import (
    copy_capabilities_meta,
    copy_usage_meta,
    own_name,
    take_status,
)
from kohakuterrarium.terrarium.service.dto import CreatureInfo


def _info(**overrides) -> CreatureInfo:
    fields = dict(
        creature_id="w1",
        name="worker",
        graph_id="g1",
        is_running=True,
        is_privileged=False,
        parent_creature_id=None,
        listen_channels=(),
        send_channels=(),
        model="m",
        llm_name="p/m",
        token_usage={"prompt": 800, "completion": 80, "cached": 8, "total": 880},
        context_tokens=300,
    )
    fields.update(overrides)
    return CreatureInfo(**fields)


def _bare_info(**overrides) -> object:
    """A worker payload without ``capabilities`` (an older worker)."""

    class _Older:
        pass

    older = _Older()
    for key, value in overrides.items():
        setattr(older, key, value)
    return older


class TestCopyUsageMeta:
    def test_copies_running_usage(self):
        meta: dict = {}
        copy_usage_meta(meta, _info())
        assert meta["token_usage"]["total"] == 880
        assert meta["context_tokens"] == 300

    def test_empty_usage_keeps_cached_values(self):
        meta = {"token_usage": {"total": 5}, "context_tokens": 5}
        copy_usage_meta(meta, _info(token_usage={}, context_tokens=0))
        assert meta == {"token_usage": {"total": 5}, "context_tokens": 5}


class TestCopyCapabilitiesMeta:
    def test_copies_declared_capabilities(self):
        meta: dict = {}
        copy_capabilities_meta(meta, _info(capabilities={"history_edit": False}))
        assert meta["capabilities"] == {"history_edit": False}

    def test_missing_field_keeps_cached_state(self):
        meta = {"capabilities": {"history_edit": False}}
        copy_capabilities_meta(meta, _bare_info())
        assert meta == {"capabilities": {"history_edit": False}}


class TestOwnName:
    def test_the_session_name_never_becomes_the_creature_name(self):
        meta = {"name": "Meeting notes", "model": "chosen"}
        take_status(meta, _info(model=""))
        assert (meta["name"], own_name(meta)) == ("Meeting notes", "worker")
        assert (meta["model"], meta["llm_name"]) == ("chosen", "p/m")
        assert meta["context_tokens"] == 300

    def test_a_record_without_it_falls_back_to_the_session_name(self):
        assert own_name({"name": "worker"}) == "worker"
        assert own_name({}) == ""
