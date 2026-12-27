"""Options of a tool the provider runs: set for a session, saved with it, read again."""

import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.agent.tools.native_tools import (
    NATIVE_TOOL_OPTIONS_KEY,
    NativeToolOptions,
)

SAVED = "alice:native_tool_options"


class _ImageGen:
    """A provider-native tool with two options."""

    is_provider_native = True

    def __init__(self):
        self.config = SimpleNamespace(extra={})
        self.used = {}

    @staticmethod
    def provider_native_option_schema():
        return {
            "temperature": {"type": "float", "min": 0, "max": 1},
            "size": {"type": "string"},
        }

    def refresh_native_options(self):
        self.used = dict(self.config.extra)


def _options(*, state=None, scratchpad=None):
    """The options of an agent that has the tool, and the tool."""
    tool = _ImageGen()
    agent = SimpleNamespace(
        config=SimpleNamespace(name="alice"),
        registry=SimpleNamespace(get_tool={"image_gen": tool}.get),
        session=SimpleNamespace(scratchpad=scratchpad, extra={}),
        session_store=None if state is None else SimpleNamespace(state=state),
    )
    return NativeToolOptions(agent), tool


def test_a_change_keeps_the_other_options_and_an_empty_one_resets():
    options, tool = _options()
    options.set("image_gen", {"temperature": 0.5, "size": "1024x1024"})
    both = {"temperature": 0.5, "size": "512x512"}
    assert options.set("image_gen", {"size": "512x512"}) == both == tool.used
    with pytest.raises(ValueError):
        options.set("image_gen", {"temperature": 99.0})
    assert options.get("image_gen") == both == tool.used
    left = {"temperature": 0.5}
    assert options.set("image_gen", {"size": None}) == left == tool.used
    assert options.set("image_gen", {}) == {} == tool.used
    assert options.list() == {}


def test_what_is_set_is_saved_and_used_by_the_next_agent():
    state = {}
    _options(state=state)[0].set("image_gen", {"temperature": 0.5})
    assert state == {SAVED: {"image_gen": {"temperature": 0.5}}}
    options, tool = _options(state=state)
    options.apply()
    assert options.get("image_gen") == {"temperature": 0.5} == tool.used


def test_a_saved_value_that_is_refused_now_is_not_used_and_stays_saved():
    state = {SAVED: {"image_gen": {"temperature": 99.0}}}
    options, tool = _options(state=state)
    options.apply()
    assert options.list() == {} == tool.used
    assert state == {SAVED: {"image_gen": {"temperature": 99.0}}}


def test_options_of_an_older_session_move_out_of_its_scratchpad():
    saved = {NATIVE_TOOL_OPTIONS_KEY: json.dumps({"image_gen": {"temperature": 0.5}})}
    scratchpad = SimpleNamespace(
        get=saved.get, delete=lambda key: saved.pop(key, None), set=saved.__setitem__
    )
    options, tool = _options(scratchpad=scratchpad)
    options.apply()
    assert options.get("image_gen") == {"temperature": 0.5} == tool.used
    assert saved == {}
