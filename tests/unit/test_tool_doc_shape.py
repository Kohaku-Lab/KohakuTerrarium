"""Structural gate over ``builtin_skills/`` — the tool documentation contract.

Three tiers of progressive disclosure, enforced so they cannot decay back:

- **Tier 1** — frontmatter ``description``. Always loaded, so it is capped.
  It leads with a positive trigger ("Use it when …"); a "Not for X - use Y"
  clause may follow it, and must wherever a confusable sibling exists.
- **Tier 2** — the body above ``## Reference``. Inlined only under
  ``doc_mode: full``, so it is capped and its section vocabulary is closed.
- **Tier 3** — from ``## Reference`` on. Reachable only through ``info``.

The assertions that review alone cannot make are the drift checks: a class
description that no longer matches its file, an argument table that no longer
matches the schema, and a doc file with no tool (or a tool with no doc file).
"""

import re
from pathlib import Path

import pytest

from kohakuterrarium.builtin_skills import (
    BUILTIN_SKILLS_DIR,
    list_builtin_subagent_docs,
    list_builtin_tool_docs,
    split_doc_tiers,
)
from kohakuterrarium.builtins.subagent_catalog import (
    get_builtin_subagent_config,
    list_builtin_subagents,
)
from kohakuterrarium.builtins.tool_catalog import get_builtin_tool, list_builtin_tools
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.schemas import build_tool_schemas
from kohakuterrarium.llm.tools.schemas import _BUILTIN_SCHEMAS
from kohakuterrarium.modules.trigger.universal import list_universal_trigger_classes
from kohakuterrarium.skill_docs import load_skill_doc
from kohakuterrarium.terrarium.drive.tools.registration import DRIVE_TOOLS

MAX_DESCRIPTION = 160
MAX_USAGE = 1400
MAX_REFERENCE = 4000

ALLOWED_TOOL_SECTIONS = {"Arguments", "Behavior", "Limits", "Output"}
ALLOWED_SUBAGENT_SECTIONS = {"Task shape", "Returns", "Limits"}

# Tools whose names invite the wrong pick without an explicit exclusion.
CONFUSABLE = {
    "read",
    "write",
    "multi_edit",
    "edit",
    "glob",
    "grep",
    "tree",
    "bash",
    "python",
    "ask",
    "search_history",
    "web_fetch",
    "web_search",
    "info",
    "canvas",
    "skill",
}

TRIGGER = re.compile(r"\b(Use it|Use to|Use when|Use for|Dispatch it)\b")
NOT_FOR = re.compile(r"Not for [^.]+? - (use|dispatch) \S")
DISCOURAGING = (
    "only when",
    "only if",
    "sparingly",
    "rarely",
    "avoid using",
    "do not use",
    "keep it small",
)

TOOL_DOCS = sorted(list_builtin_tool_docs())
SUBAGENT_DOCS = sorted(list_builtin_subagent_docs())


def _doc(kind, name):
    return load_skill_doc(BUILTIN_SKILLS_DIR / kind / f"{name}.md")


def _sections(body):
    return [line[3:].strip() for line in body.splitlines() if line.startswith("## ")]


@pytest.mark.parametrize("name", TOOL_DOCS + SUBAGENT_DOCS)
def test_frontmatter_present_and_named_after_the_file(name):
    kind = "tools" if name in TOOL_DOCS else "subagents"
    doc = _doc(kind, name)
    assert doc is not None, f"{kind}/{name}.md failed to parse"
    assert doc.name == name
    assert doc.description.strip()


@pytest.mark.parametrize("name", TOOL_DOCS + SUBAGENT_DOCS)
def test_description_is_capped(name):
    kind = "tools" if name in TOOL_DOCS else "subagents"
    desc = _doc(kind, name).description
    assert len(desc) <= MAX_DESCRIPTION, f"{name}: {len(desc)} chars"


@pytest.mark.parametrize("name", TOOL_DOCS + SUBAGENT_DOCS)
def test_description_carries_no_mode_instructions(name):
    # "Use info(x) first" describes a doc mode, not the tool. It used to be
    # baked into edit / multi_edit / notebook_edit descriptions.
    kind = "tools" if name in TOOL_DOCS else "subagents"
    desc = _doc(kind, name).description
    for banned in ("info(", "##info##", "tool_format", "run_in_background"):
        assert banned not in desc, f"{name} description mentions {banned!r}"


def _introductions():
    """Every description and guidance block the model reads, by owner."""
    get_builtin_tool("group_status")
    for name in sorted(list_builtin_tools()):
        tool = get_builtin_tool(name)
        if tool is None:
            continue
        yield name, "description", tool.description
        guidance = tool.prompt_contribution()
        if guidance:
            yield name, "guidance", guidance
    for name in list_builtin_subagents():
        yield name, "description", get_builtin_subagent_config(name).description
    for kind, names in (("tools", TOOL_DOCS), ("subagents", SUBAGENT_DOCS)):
        for name in names:
            yield name, f"{kind} doc", _doc(kind, name).description


def _params(rows):
    return [pytest.param(n, w, t, id=f"{n}-{w}") for n, w, t in rows]


def _descriptions():
    return _params(row for row in _introductions() if row[1] != "guidance")


@pytest.mark.parametrize(("name", "where", "text"), _descriptions())
def test_description_leads_with_a_trigger(name, where, text):
    # A tool introduced only by limits teaches the model never to call it.
    trigger = TRIGGER.search(text)
    assert trigger, f"{name} {where} has no 'Use it …' trigger: {text!r}"
    if "Not for" in text:
        assert text.index("Not for") > trigger.start(), f"{name}: Not for leads"
        assert NOT_FOR.search(text), f"{name}: Not for names no tool: {text!r}"


@pytest.mark.parametrize("name", sorted(CONFUSABLE))
def test_confusable_tools_name_their_sibling(name):
    desc = _doc("tools", name).description
    assert NOT_FOR.search(desc), f"{name} needs 'Not for X - use <sibling>'"


@pytest.mark.parametrize(("name", "where", "text"), _params(_introductions()))
def test_no_discouraging_wording(name, where, text):
    lowered = text.lower()
    for phrase in DISCOURAGING:
        assert phrase not in lowered, f"{name} {where} says {phrase!r}"


@pytest.mark.parametrize("name", TOOL_DOCS + SUBAGENT_DOCS)
def test_body_carries_no_fictional_call_syntax(name):
    # 19 of these files documented `tool call: name(...)`, which matches no
    # real format, and 8 printed `@@arg` as an argument *type*.
    kind = "tools" if name in TOOL_DOCS else "subagents"
    body = _doc(kind, name).content
    assert "tool call:" not in body, f"{name} carries the fictional call syntax"
    for line in body.splitlines():
        if line.startswith("|"):
            assert "@@" not in line, f"{name} leaks a parser token as a type"


@pytest.mark.parametrize("name", TOOL_DOCS + SUBAGENT_DOCS)
def test_tiers_are_within_budget(name):
    kind = "tools" if name in TOOL_DOCS else "subagents"
    usage, reference = split_doc_tiers(_doc(kind, name).content)
    assert len(usage) <= MAX_USAGE, f"{name} usage tier is {len(usage)} chars"
    assert len(reference) <= MAX_REFERENCE, f"{name} reference is {len(reference)}"


@pytest.mark.parametrize("name", TOOL_DOCS)
def test_tool_usage_sections_are_from_the_closed_vocabulary(name):
    usage, _ = split_doc_tiers(_doc("tools", name).content)
    unknown = set(_sections(usage)) - ALLOWED_TOOL_SECTIONS
    assert not unknown, f"{name} has non-contract sections: {sorted(unknown)}"


@pytest.mark.parametrize("name", SUBAGENT_DOCS)
def test_subagent_usage_sections_are_from_the_closed_vocabulary(name):
    usage, _ = split_doc_tiers(_doc("subagents", name).content)
    unknown = set(_sections(usage)) - ALLOWED_SUBAGENT_SECTIONS
    assert not unknown, f"{name} has non-contract sections: {sorted(unknown)}"


@pytest.mark.parametrize("name", TOOL_DOCS)
def test_class_description_matches_the_doc_file(name):
    # The drift review cannot catch: the model reads the class description in
    # the schema and the file body through ``info``; they must agree.
    tool = get_builtin_tool(name)
    if tool is None:
        pytest.skip(f"{name} is not a registerable builtin")
    assert tool.description == _doc("tools", name).description


def test_every_schema_has_a_doc_and_every_doc_has_a_tool():
    documented = set(TOOL_DOCS)
    # The catalog fills lazily via deferred loaders, so force the terrarium
    # tools in before listing or the answer depends on test order.
    get_builtin_tool("group_status")
    registered = set(list_builtin_tools())
    schema_backed = set(_BUILTIN_SCHEMAS) & registered

    missing_docs = sorted(schema_backed - documented)
    assert not missing_docs, f"registered tools with no doc file: {missing_docs}"

    orphan_docs = sorted(documented - registered)
    assert not orphan_docs, f"doc files with no registered tool: {orphan_docs}"


# Arguments a tool offers only with one of its own options switched on.
OPTION_GATED_ARGS = {
    "image_gen": {"gif"},
    "web_search": {"need_content", "ori_question"},
}


def _argument_table(name):
    """``{argument: (type, required)}`` from the doc's ``## Arguments`` table."""
    section = re.search(
        r"^## Arguments\n(.*?)(?=^## |\Z)", _doc("tools", name).content, re.S | re.M
    )
    rows = [
        [cell.strip().strip("`") for cell in re.split(r"(?<!\\)\|", line)[1:-1]]
        for line in (section[1] if section else "").splitlines()
        if line.startswith("|")
    ]
    if not rows:
        return {}
    assert rows[0] == ["Arg", "Type", "Req", "Description"]
    return {arg: (kind, req == "yes") for arg, kind, req, _ in rows[2:]}


def _schema_arguments(name):
    """``{argument: (type, required)}`` from the schema the model receives."""
    registry = Registry()
    registry.register_tool(get_builtin_tool(name) or DRIVE_TOOLS[name])
    schemas = build_tool_schemas(registry)
    if not schemas:
        return None
    parameters = schemas[0].parameters
    required = parameters.get("required", ())
    return {
        arg: (spec["type"], arg in required)
        for arg, spec in parameters["properties"].items()
    }


@pytest.mark.parametrize("name", TOOL_DOCS)
def test_argument_table_matches_the_schema(name):
    # A model that follows a wrong table gets its call rejected.
    if get_builtin_tool(name) is None:
        pytest.skip(f"{name} is not a registerable builtin")
    schema = _schema_arguments(name)
    if schema is None:
        pytest.skip(f"{name} is translated by the provider")
    table = _argument_table(name)
    for arg in OPTION_GATED_ARGS.get(name, ()):
        assert arg not in schema
        assert table.pop(arg)[1] is False
    assert table == schema


DOCS = Path(__file__).resolve().parents[2] / "docs"
_REFERENCE_ENTRY = re.compile(
    r"^[ -]*\*\*`(\w+)`\*\*(.*?)(?=^[ -]*\*\*`|^\*\*|^#|\Z)", re.S | re.M
)
_REFERENCE_ARGS = re.compile(
    r"(?:Args|參數|参数)\s*[:：](.*?)(?=\n\s*\n|\n- |\Z)", re.S
)


@pytest.mark.parametrize("language", ["en", "zh-TW", "zh-CN"])
def test_public_reference_names_real_arguments(language):
    # Names in parentheses are values or details, not arguments.
    get_builtin_tool("group_status")
    triggers = {cls.setup_tool_name for cls in list_universal_trigger_classes()}
    page = (DOCS / language / "reference" / "builtins.md").read_text("utf-8")
    checked, wrong = 0, {}
    for name, body in _REFERENCE_ENTRY.findall(page):
        listed = _REFERENCE_ARGS.search(body)
        if listed is None or name in triggers:
            continue
        if get_builtin_tool(name) is None and name not in DRIVE_TOOLS:
            wrong[name] = "no such tool"
            continue
        plain = re.sub(r"[(（][^()（）]*[)）]", "", listed[1])
        named = set(re.findall(r"`(\w+)`", plain)) - OPTION_GATED_ARGS.get(name, set())
        schema = _schema_arguments(name)
        needed = {arg for arg, (_, required) in schema.items() if required}
        if not needed <= named <= set(schema):
            wrong[name] = sorted((named - set(schema)) | (needed - named))
        checked += 1
    assert not wrong
    assert checked >= 25
