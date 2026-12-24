"""What the inline UI teaches a model, and what it says when a block failed."""

import re
from contextlib import closing
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.kt_ui.components import COMPONENTS
from kohakuterrarium.builtins.kt_ui.markup import check_block, split_message
from kohakuterrarium.builtins.plugins.ui_declarative import plugin as plugin_module
from kohakuterrarium.builtins.plugins.ui_declarative.plugin import (
    UiDeclarativePlugin,
    block_failures,
    failure_note,
)
from kohakuterrarium.builtins.plugins.ui_declarative.reference import (
    EXAMPLES,
    ON_DEMAND,
    inline_ui_section,
)
from kohakuterrarium.builtins.tools.info import InfoTool
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.session.store import SessionStore
from tests.unit.test_tool_doc_shape import DISCOURAGING

GOOD = '<ui><state n={1}/><stat label="N">{n}</stat></ui>'
BAD = '<ui><stat label="N"/></ui>'
LONG_LIST = ", ".join(f'{{title: "{n}", detail: "{"x" * 200}"}}' for n in range(12))


def _taught(renderers, *, info=False, tool_format="native"):
    """The part of the prompt with these clients attached, and its components."""
    registry = Registry()
    if info:
        registry.register_tool(InfoTool())
    agent = SimpleNamespace(
        output_router=SimpleNamespace(ui_renderers=lambda: dict(renderers)),
        registry=registry,
        config=SimpleNamespace(tool_format=tool_format),
        _visible_catalog=lambda: None,
    )
    context = PluginContext(_host_agent=agent)
    part = UiDeclarativePlugin().presentation_contribution(context)
    return part, _described(part or "") & set(COMPONENTS)


def _described(text):
    return set(re.findall(r"^- `(\w+)`", text, re.M))


def _types(node):
    found = {node.get("type")}
    for child in node.get("children") or []:
        found |= _types(child)
    return found


def test_it_teaches_what_the_attached_client_can_draw():
    both = {"kt.ui": 1, "kt.app": 1}
    assert _taught({})[0] is None and _taught({"kt.app": 1})[0] is None
    assert UiDeclarativePlugin().presentation_contribution(PluginContext()) is None

    part, described = _taught(both)
    assert described == set(COMPONENTS) and "ui:<name>" not in part
    # Who can ask `info` is told the names of the rest.
    for given in ({"info": True}, {"tool_format": "bracket"}):
        part, described = _taught(both, **given)
        more = next(line for line in part.splitlines() if "- More" in line)
        assert described == set(COMPONENTS) - set(ON_DEMAND)
        assert "`info` with `ui:<name>`" in more
        assert all(f"`{name}`" in more for name in ON_DEMAND)
    # Free HTML runs in the frame of an app.
    without, _ = _taught({"kt.ui": 1}, info=True)
    assert "`html`" in part and "`html`" not in without


def test_the_section_leads_with_its_uses_and_shows_a_block_that_works():
    section = inline_ui_section(on_demand=False)
    intro = section.split("### Writing a block", 1)[0]
    for trigger in ("`table`", "`chart`", "`diagram`", "`tabs`", "send="):
        assert trigger in intro
    assert not [phrase for phrase in DISCOURAGING if phrase in section.lower()]
    button = next(line for line in section.splitlines() if "- `button`" in line)
    assert "send:" in button and "message:" not in button and "data:" not in button
    (block,) = [s for s in split_message(section) if s["kind"] == "ui"]
    assert block["closed"] and check_block(block["source"])


def test_every_component_has_its_page_and_every_example_works():
    plugin = UiDeclarativePlugin()
    assert set(plugin.doc_topics(None)) == set(COMPONENTS)
    assert set(ON_DEMAND) <= set(EXAMPLES)
    for name in COMPONENTS:
        doc, _, example = plugin.doc_topic(name, None).partition("Example:\n")
        assert name in _described(doc)
        assert bool(example) is (name in EXAMPLES)
        assert not example or name in _types(check_block(example).spec["root"])
    assert plugin.doc_topic("nope", None) is None


@pytest.mark.parametrize(
    ("source", "reason", "taught"),
    [
        (
            '<ui><compare><item title="A"/></compare></ui>',
            "<compare> takes no children; set items={[…]} as attributes",
            {"compare"},
        ),
        (
            '<ui title="E"><accordion items={[{title:"One",content:"1"}]}/></ui>',
            "root.items: unknown prop for accordion",
            {"accordion"},
        ),
        ("<ui><accordion/></ui>", "root.title: is required", {"accordion"}),
        (
            '<ui><card title="S"><text>U</text><accordion><text>D</text></accordion>'
            "</card></ui>",
            "root.children[1].title: is required",
            {"accordion"},
        ),
        (
            "<ui><each items={[1]}><accordion><text>{item}</text></accordion></each>"
            "</ui>",
            "root.child.title: is required",
            {"accordion"},
        ),
        # Tags in text and in data are none.
        (
            "<ui><code><chart>no component</chart></code><accordion/></ui>",
            "root.children[1].title",
            {"accordion"},
        ),
        (
            '<ui><table columns={[{key: "n", format: "<chart>", type: "accordion"}]} '
            "rows={[]}/></ui>",
            "root.columns",
            {"table"},
        ),
        ('<ui layout="<accordion>"><text>Valid</text></ui>', "layout: must be", set()),
        # The one that sets the rule is explained, not the one that breaks it.
        ("<ui><each items={[1]}/></ui>", "root.child: is required", {"each"}),
        (
            '<ui><tabs><accordion title="F"><text>F</text></accordion></tabs></ui>',
            "root.children[0]: tabs may only contain 'tab' nodes",
            {"tabs"},
        ),
        (
            '<ui root={{type:"card", "children[0].title":"x", '
            'children:[{type:"text",value:"valid"}]}}/>',
            "root.children[0].title: unknown prop for card",
            {"card"},
        ),
        *[
            (
                f"<ui><card><text type={{{value}}}/></card></ui>",
                "root.children[0].type: unknown component",
                set(),
            )
            for value in ("[]", "{name: 'accordion'}", "'<accordion>'")
        ],
        # At most three, each once.
        (
            "<ui><accordion/><accordion/><steps/><tree/><quiz/></ui>",
            "",
            {"accordion", "steps", "tree"},
        ),
        # A long reason is cut and keeps its cause.
        (f'<ui><accordion {"x" * 350}="bad"/></ui>', "…", {"accordion"}),
        (
            f"<ui><timeline items={{[{LONG_LIST}]}}/></ui>",
            "in <timeline items>: expression longer than 2048 chars",
            {"timeline"},
        ),
    ],
)
def test_the_note_on_a_failed_block(source, reason, taught):
    ((number, said),) = block_failures(source)
    assert number == 1 and reason in said and len(said) <= 300
    note = failure_note([(number, said)])
    assert _described(note) == taught
    assert ("How to write them" in note) is bool(taught)
    # The example it gives works.
    for example in re.findall(r"  e\.g\. (.*)", note):
        assert check_block(f"<ui>{example}</ui>")


def test_blocks_are_numbered_over_the_whole_reply():
    text = f"a\n{GOOD}\nb\n{BAD}\n{GOOD}"
    assert [number for number, _ in block_failures(text)] == [2]


def _reply(content, *after):
    return [{"role": "assistant", "content": content}, *after]


NEXT = {"role": "user", "content": "and?"}


@pytest.mark.parametrize(
    "messages",
    [
        [NEXT],
        _reply(BAD),
        _reply("plain", NEXT),
        _reply(GOOD, NEXT),
        _reply(None, NEXT),
    ],
)
async def test_nothing_is_said_without_a_failure_or_a_next_message(messages):
    assert await UiDeclarativePlugin().pre_llm_call(messages) is None


@pytest.mark.parametrize(
    ("said", "last"),
    [
        (BAD, NEXT),
        ([{"type": "text", "text": BAD}], NEXT),
        (BAD, {"role": "tool", "content": [{"type": "text", "text": "done"}]}),
        (BAD, {"role": "user"}),
    ],
)
async def test_the_next_request_says_once_what_failed(said, last):
    plugin, before = UiDeclarativePlugin(), dict(last)
    out = await plugin.pre_llm_call(_reply(said, last))
    content = out[-1]["content"]
    if isinstance(content, list):
        assert content[0]["text"] == "done"
        content = content[-1]["text"]
    assert content.endswith(failure_note(block_failures(BAD)))
    assert last == before, "the conversation itself stays as it was"
    assert await plugin.pre_llm_call(_reply(said, last)) is None


async def test_what_was_said_is_known_after_a_resume_and_does_not_grow(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(plugin_module, "MAX_NOTED", 2)

    async def says(store, number):
        plugin = UiDeclarativePlugin()
        host = SimpleNamespace(session_store=store)
        await plugin.on_load(
            PluginContext(
                agent_name="a", _host_agent=host, _plugin_name="ui.declarative"
            )
        )
        messages = _reply(f"{number}\n{BAD}", NEXT)
        return await plugin.pre_llm_call(messages) is not None

    path = tmp_path / "s.kohakutr"
    with closing(SessionStore(path)) as store:
        assert await says(store, 0) and await says(store, 1)
    with closing(SessionStore(path)) as resumed:
        assert not await says(resumed, 0) and not await says(resumed, 1)
        assert await says(resumed, 2)
        assert await says(resumed, 0), "the oldest was forgotten"
