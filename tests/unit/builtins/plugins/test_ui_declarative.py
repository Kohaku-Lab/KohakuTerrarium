"""Unit tests for the ``ui.declarative`` plugin (inline UI).

Covers :mod:`kohakuterrarium.builtins.plugins.ui_declarative.plugin` and
``reference``: the renderer-gated prompt section, the component reference
generated from the component table, and the note about what was lost.
"""

import asyncio
from contextlib import closing
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.kt_ui.components import COMPONENTS
from kohakuterrarium.builtins.kt_ui.markup import read_block, split_message
from kohakuterrarium.builtins.kt_ui.spec import validate_spec
from kohakuterrarium.builtins.plugin_catalog import lookup_plugin
from kohakuterrarium.builtins.plugins.ui_declarative.plugin import (
    UiDeclarativePlugin,
    block_losses,
    loss_note,
)
from kohakuterrarium.builtins.plugins.ui_declarative.reference import (
    EXAMPLES,
    ON_DEMAND,
    component_doc,
    inline_ui_section,
)
from kohakuterrarium.builtins.tools.info import InfoTool
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.session.store import SessionStore
from tests.unit.test_tool_doc_shape import DISCOURAGING

GOOD = '<ui><state n={1}/><stat label="N">{n}</stat></ui>'
BAD = '<ui><tree/><stat label="N" value="1"/></ui>'


class _Router:
    def __init__(self, renderers):
        self.renderers = renderers

    def ui_renderers(self):
        return dict(self.renderers)


def _context(renderers, *, info=False, tool_format="native"):
    registry = Registry()
    if info:
        registry.register_tool(InfoTool())
    agent = SimpleNamespace(
        output_router=_Router(renderers),
        registry=registry,
        config=SimpleNamespace(tool_format=tool_format),
        _visible_catalog=lambda: None,
    )
    return PluginContext(_host_agent=agent)


def _drawn(source):
    """The root of a block written as the documentation says: nothing of it is lost."""
    reading = read_block(source)
    assert reading.lost == []
    return validate_spec(reading.spec).spec["root"]


def _run(coro):
    return asyncio.run(coro)


class TestSection:
    def test_present_only_with_the_kt_ui_renderer(self):
        plugin = UiDeclarativePlugin()
        assert plugin.presentation_contribution(_context({})) is None
        assert plugin.presentation_contribution(_context({"kt.app": 1})) is None
        part = plugin.presentation_contribution(_context({"kt.ui": 1}))
        assert part == inline_ui_section(on_demand=False, html=False)
        assert part.startswith("### Inline components")
        assert "canvas" not in part, "the full-page pointer belongs to ui.apps"
        assert plugin.presentation_contribution(PluginContext()) is None
        assert plugin.get_prompt_content(_context({"kt.ui": 1})) is None

    def test_on_demand_components_are_named_when_info_is_callable(self):
        plugin = UiDeclarativePlugin()
        for context in (
            _context({"kt.ui": 1, "kt.app": 1}, info=True),
            _context({"kt.ui": 1, "kt.app": 1}, tool_format="bracket"),
        ):
            part = plugin.presentation_contribution(context)
            assert part == inline_ui_section()
            more = next(line for line in part.splitlines() if "- More" in line)
            for name in ON_DEMAND:
                assert f"- `{name}`:" not in part, name
                assert f"`{name}`" in more, name
            assert "call `info` with `ui:<name>`" in more
            for name in set(COMPONENTS) - set(ON_DEMAND):
                assert f"- `{name}`" in part, name
        assert len(inline_ui_section()) < len(inline_ui_section(on_demand=False))

    def test_html_is_taught_only_with_a_client_that_runs_app_frames(self):
        plugin = UiDeclarativePlugin()
        without = plugin.presentation_contribution(_context({"kt.ui": 1}, info=True))
        assert "`html`" not in without and "→ `html`" not in without
        assert "`math` and `copy` take raw text" in without
        both = plugin.presentation_contribution(
            _context({"kt.ui": 1, "kt.app": 1}, info=True)
        )
        assert both == inline_ui_section()
        assert "→ `html` (a sandboxed frame" in both and "`html`, `math`" in both
        assert plugin.presentation_contribution(_context({"kt.app": 1})) is None

    def test_without_info_every_component_is_inline(self):
        part = UiDeclarativePlugin().presentation_contribution(_context({"kt.ui": 1}))
        assert "ui:<name>" not in part and "- More" not in part
        assert "- `quiz`: question*" in part

    def test_every_on_demand_component_has_a_valid_example(self):
        assert set(ON_DEMAND) <= set(EXAMPLES) <= set(COMPONENTS)
        for name in EXAMPLES:
            doc = component_doc(name)
            assert doc.startswith(f"# ui:{name}") and f"- `{name}`" in doc
            source = doc.split("Example:\n", 1)[1]
            types = _types(_drawn(source))
            assert name in types, (name, types)

    def test_doc_topics_cover_every_component(self):
        plugin = UiDeclarativePlugin()
        assert plugin.doc_prefix == "ui"
        assert plugin.doc_topics(None) == list(COMPONENTS)
        assert plugin.doc_topic("table", None) == component_doc("table")
        assert "Example:" not in plugin.doc_topic("stat", None)
        assert plugin.doc_topic("nope", None) is None

    def test_lists_every_component_and_leads_with_when_to_use(self):
        section = inline_ui_section(on_demand=False)
        for name in COMPONENTS:
            assert f"- `{name}`" in section, name
        intro = section.split("### Writing a block", 1)[0]
        for trigger in ("`table`", "`chart`", "`diagram`", "`tabs`", "send="):
            assert trigger in intro
        assert "in place of ASCII art" in intro
        lowered = section.lower()
        for phrase in DISCOURAGING:
            assert phrase not in lowered, phrase

    def test_send_is_documented_instead_of_internal_props(self):
        section = inline_ui_section()
        button = next(line for line in section.splitlines() if "- `button`" in line)
        assert "send: text sent as the user's message" in button
        assert "message:" not in button and "data:" not in button

    def test_the_example_is_a_valid_block(self):
        blocks = [s for s in split_message(inline_ui_section()) if s["kind"] == "ui"]
        assert len(blocks) == 1 and blocks[0]["closed"]
        assert len(_types(_drawn(blocks[0]["source"]))) > 5

    def test_catalog_entry_and_renderer_dependency(self):
        assert lookup_plugin("ui.declarative") is not None
        plugin = UiDeclarativePlugin(default_surface="canvas")
        assert plugin.prompt_renderers == frozenset({"kt.ui", "kt.app"})
        assert plugin.contribute_tools() == []


def _types(node):
    found = [node.get("type")]
    for child in node.get("children", []) or []:
        found += _types(child)
    return found


class TestLossNote:
    @pytest.mark.parametrize(
        ("text", "blocks", "says"),
        [
            (f"a\n{GOOD}\nb\n{BAD}\n{GOOD}", [2], "says nothing that can be drawn"),
            ("<ui>\n<card><text>a</text></card>\n\nWords.", [1], "no </ui>"),
            ("<ui><state a={1}/><text>{b}</text></ui>", [1], "unknown name 'b'"),
            ('<ui><quiz options={["a"]} answer="b">Q</quiz></ui>', [1], "options"),
            ("no blocks", [], ""),
            # repaired without a loss
            ('<ui><table columns="a, b" rows=\'[["1", "2"],]\'/></ui>', [], ""),
            ('<ui><p class="x">a</p><blink>b</blink><card><text>c</ui>', [], ""),
        ],
    )
    def test_only_what_the_user_did_not_get_is_told(self, text, blocks, says):
        losses = block_losses(text)
        assert [number for number, _ in losses] == blocks
        assert all(says in reason for _, reason in losses)

    def test_the_note_teaches_the_components_it_names(self):
        note = loss_note(block_losses(BAD))
        assert "\n- `tree`: " in note and "e.g. <tree " in note
        assert "- `stat`" not in note, "only the component that was lost"
        many = loss_note([(1, f"<{n}>: x") for n in ("tree", "table", "steps", "quiz")])
        assert many.count("\n- `") == 3
        assert "How to write them" not in loss_note([(1, "it has no </ui>")])

    def test_one_reply_costs_a_bounded_note(self):
        """A reply of nothing but mistakes must not fill the next request."""
        source = "".join(f"<tree {'x' * 350}{i}='a'/>" for i in range(40))
        note = loss_note(block_losses(f"<ui>{source}</ui>"))
        assert len(note) < 2500

    def test_note_is_added_to_the_last_message_once(self):
        plugin = UiDeclarativePlugin()
        messages = [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": f"see\n{BAD}"},
            {"role": "user", "content": "and?"},
        ]
        out = _run(plugin.pre_llm_call(messages))
        assert out[-1]["content"].startswith("and?\n\n[inline UI]")
        assert "- block 1:" in out[-1]["content"]
        assert messages[-1]["content"] == "and?", "the input is not mutated"
        assert _run(plugin.pre_llm_call(messages)) is None

    def test_a_noted_reply_stays_noted_after_resume(self, tmp_path):
        messages = [
            {"role": "assistant", "content": BAD},
            {"role": "user", "content": "next"},
        ]
        path = tmp_path / "s.kohakutr"

        def loaded_plugin(store):
            plugin = UiDeclarativePlugin()
            host = SimpleNamespace(session_store=store)
            ctx = PluginContext(
                agent_name="a", _host_agent=host, _plugin_name="ui.declarative"
            )
            _run(plugin.on_load(ctx))
            return plugin

        with closing(SessionStore(path)) as store:
            assert _run(loaded_plugin(store).pre_llm_call(messages)) is not None
        with closing(SessionStore(path)) as resumed:
            assert _run(loaded_plugin(resumed).pre_llm_call(messages)) is None

    def test_note_on_list_content_and_tool_results(self):
        plugin = UiDeclarativePlugin()
        messages = [
            {"role": "assistant", "content": [{"type": "text", "text": BAD}]},
            {"role": "tool", "content": [{"type": "text", "text": "done"}]},
        ]
        out = _run(plugin.pre_llm_call(messages))
        assert out[-1]["content"][-1]["text"] == loss_note(block_losses(BAD))
        empty = [{"role": "assistant", "content": BAD}, {"role": "user"}]
        assert _run(UiDeclarativePlugin().pre_llm_call(empty))[-1][
            "content"
        ].startswith("[inline UI]")

    def test_a_checked_reply_is_not_validated_again(self, monkeypatch):
        plugin = UiDeclarativePlugin()
        calls = []
        real = block_losses

        def counting(text):
            calls.append(text)
            return real(text)

        monkeypatch.setattr(
            "kohakuterrarium.builtins.plugins.ui_declarative.plugin.block_losses",
            counting,
        )
        messages = [{"role": "assistant", "content": GOOD}, {"role": "user"}]
        assert _run(plugin.pre_llm_call(messages)) is None
        assert _run(plugin.pre_llm_call(messages)) is None
        assert len(calls) == 1

    def test_no_note_when_nothing_failed_or_nothing_follows(self):
        plugin = UiDeclarativePlugin()
        cases = [
            [{"role": "user", "content": "hi"}],
            [{"role": "assistant", "content": BAD}],
            [
                {"role": "assistant", "content": "plain"},
                {"role": "user", "content": "x"},
            ],
            [{"role": "assistant", "content": GOOD}, {"role": "user", "content": "x"}],
            [
                {
                    "role": "assistant",
                    "content": (
                        '<ui><accordion title="One"><text>First</text></accordion>'
                        '<accordion title="Two"><text>Second</text></accordion></ui>'
                    ),
                },
                {"role": "user", "content": "x"},
            ],
            [{"role": "assistant", "content": None}, {"role": "user", "content": "x"}],
        ]
        for messages in cases:
            assert _run(plugin.pre_llm_call(messages)) is None, messages

    def test_remembered_replies_are_bounded(self, monkeypatch):
        monkeypatch.setattr(
            "kohakuterrarium.builtins.plugins.ui_declarative.plugin.MAX_NOTED", 2
        )
        plugin = UiDeclarativePlugin()
        for i in range(3):
            reply = f"{i}\n{BAD}"
            msgs = [{"role": "assistant", "content": reply}, {"role": "user"}]
            assert _run(plugin.pre_llm_call(msgs)) is not None
        assert len(plugin._noted) == 2
        first = [{"role": "assistant", "content": f"0\n{BAD}"}, {"role": "user"}]
        assert _run(plugin.pre_llm_call(first)) is not None, "evicted, noted again"
