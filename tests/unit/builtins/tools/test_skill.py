"""Unit tests for :class:`SkillTool` browse, search, pagination, and invocation."""

from pathlib import Path
from types import SimpleNamespace

from kohakuterrarium.builtin_skills import get_builtin_tool_doc
from kohakuterrarium.builtins.tools.skill import SkillTool
from kohakuterrarium.llm.tools.schemas import _BUILTIN_SCHEMAS
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.parsing.format import BRACKET_FORMAT, XML_FORMAT
from kohakuterrarium.parsing.patterns import ParserConfig
from kohakuterrarium.parsing.state_machine import StreamParser
from kohakuterrarium.skills.discovery import load_skill_from_path
from kohakuterrarium.skills.registry import Skill, SkillRegistry


def _context(registry: SkillRegistry | None, tmp_path: Path) -> ToolContext:
    agent = SimpleNamespace(skills=registry) if registry is not None else None
    return ToolContext(
        agent_name="tester",
        session=None,
        working_dir=tmp_path,
        agent=agent,
    )


async def test_no_args_browses_and_search_filters_metadata(tmp_path):
    registry = SkillRegistry()
    registry.add(Skill("deploy-core", "Deploy production", "DEPLOY-BODY"))
    registry.add(Skill("review", "Review changes", "REVIEW-BODY"))
    registry.add(
        Skill(
            "hidden",
            "Deploy secrets",
            "HIDDEN-BODY",
            disable_model_invocation=True,
        )
    )
    registry.add(Skill("disabled", "Deploy off", "OFF-BODY", enabled=False))
    context = _context(registry, tmp_path)

    browsed = await SkillTool().execute({}, context)
    assert not browsed.error
    assert "- `deploy-core` — Deploy production" in browsed.output
    assert "hidden" not in browsed.output
    assert "disabled" not in browsed.output
    assert "DEPLOY-BODY" not in browsed.output

    found = await SkillTool().execute({"query": "DEPLOY"}, context)
    assert not found.error
    assert "deploy-core" in found.output
    assert "hidden" not in found.output
    assert "disabled" not in found.output
    assert "DEPLOY-BODY" not in found.output


async def test_tool_paginates_and_clamps_limit(tmp_path):
    registry = SkillRegistry()
    for i in range(60):
        registry.add(Skill(f"bulk-{i:03d}", "bulk", ""))
    context = _context(registry, tmp_path)

    first = await SkillTool().execute({"offset": 0, "limit": 100}, context)
    assert not first.error
    assert "60 total, showing 1-50" in first.output
    assert "Next page: skill(offset=50, limit=50)" in first.output

    second = await SkillTool().execute({"offset": "50", "limit": "5"}, context)
    assert not second.error
    assert "showing 51-55" in second.output
    assert "Next page: skill(offset=55, limit=5)" in second.output

    bad = await SkillTool().execute({"offset": "not-a-number"}, context)
    assert bad.error == "offset must be an integer."


async def test_tool_invokes_known_skill_with_arguments_and_legacy_content(tmp_path):
    registry = SkillRegistry()
    registry.add(Skill("deploy", "Deploy it", "STEP 1"))
    registry.add(
        Skill("hidden", "Hidden", "HIDDEN-BODY", disable_model_invocation=True)
    )
    registry.add(Skill("off", "Off", "OFF-BODY", enabled=False))
    context = _context(registry, tmp_path)

    result = await SkillTool().execute({"name": "deploy", "arguments": "prod"}, context)
    assert not result.error
    assert "STEP 1" in result.output
    assert "Arguments: prod" in result.output

    legacy = await SkillTool().execute({"content": "deploy prod"}, context)
    assert not legacy.error
    assert "STEP 1" in legacy.output
    assert "Arguments: prod" in legacy.output

    for fmt, text in (
        (XML_FORMAT, '<skill arguments="prod">deploy</skill>'),
        (BRACKET_FORMAT, "[/skill]\n@@arguments=prod\ndeploy\n[skill/]"),
    ):
        parser = StreamParser(ParserConfig(known_tools={"skill"}, tool_format=fmt))
        (call,) = [*parser.feed(text), *parser.flush()]
        parsed = await SkillTool().execute(call.args, context)
        assert not parsed.error
        assert parsed.output == result.output

    hidden = await SkillTool().execute({"name": "hidden"}, context)
    assert not hidden.error
    assert "HIDDEN-BODY" in hidden.output

    disabled = await SkillTool().execute({"name": "off"}, context)
    assert disabled.error is not None
    assert "disabled" in disabled.error

    no_registry = await SkillTool().execute({}, _context(None, tmp_path))
    assert no_registry.error == "No procedural skill registry is available."


async def test_conflicting_and_orphan_arguments_are_rejected(tmp_path):
    registry = SkillRegistry()
    registry.add(Skill("deploy", "Deploy it", "STEP 1"))
    context = _context(registry, tmp_path)

    both = await SkillTool().execute({"name": "deploy", "query": "deploy"}, context)
    assert both.error is not None
    assert "name" in both.error and "query" in both.error
    assert "STEP 1" not in (both.output or "")

    orphan = await SkillTool().execute({"arguments": "prod"}, context)
    assert orphan.error is not None
    assert "name" in orphan.error
    assert (orphan.output or "") == ""

    body_query = await SkillTool().execute(
        {"content": "deploy", "query": "deploy"}, context
    )
    assert body_query.error is not None
    assert "query" in body_query.error

    blank_name = await SkillTool().execute(
        {"name": " ", "content": "deploy", "query": "deploy"}, context
    )
    assert blank_name.error and "query" in blank_name.error


async def test_loader_preserves_long_names_for_browse_search_and_invocation(tmp_path):
    long_name = "long-skill-" + "a" * 240
    source = tmp_path / "skills" / "long" / "SKILL.md"
    source.parent.mkdir(parents=True)
    source.write_text(
        f"---\nname: {long_name}\ndescription: {'d' * 300}\n---\nLONG-BODY\n",
        encoding="utf-8",
    )
    skill = load_skill_from_path(source, origin="user")
    assert skill is not None
    assert skill.name == long_name

    registry = SkillRegistry()
    registry.add(skill)
    context = _context(registry, tmp_path)

    browsed = await SkillTool().execute({}, context)
    assert not browsed.error
    assert f"- `{long_name}`" in browsed.output

    found = await SkillTool().execute({"query": "LONG-SKILL"}, context)
    assert not found.error
    assert f"- `{long_name}`" in found.output

    invoked = await SkillTool().execute(
        {"name": long_name, "arguments": "run"}, context
    )
    assert not invoked.error
    assert "LONG-BODY" in invoked.output
    assert "Arguments: run" in invoked.output


def test_native_and_text_schema_expose_discovery_arguments():
    schema = _BUILTIN_SCHEMAS["skill"]
    assert set(schema["properties"]) == {
        "name",
        "arguments",
        "query",
        "offset",
        "limit",
    }
    assert schema["required"] == []
    assert schema["properties"]["offset"]["minimum"] == 0
    assert schema["properties"]["limit"]["maximum"] == 50

    doc = get_builtin_tool_doc("skill")
    for arg in ("name", "arguments", "query", "offset", "limit"):
        assert f"| {arg} |" in doc
